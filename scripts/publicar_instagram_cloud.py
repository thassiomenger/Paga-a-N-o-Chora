import argparse
import datetime
import io
import json
import os
import sys
import time
from zoneinfo import ZoneInfo

import requests
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

from scripts.postar_instagram import (
    load_instagram_config,
    parse_instagram_caption,
    publish_reel,
)

FILA_PATH = os.path.join(BASE_DIR, "fila_publicacao.json")
GDRIVE_TOKEN_PATH = os.path.join(BASE_DIR, "token_gdrive.json")


def load_ig_cfg() -> dict:
    """Load Instagram credentials from env INSTAGRAM_TOKEN_JSON or local token_instagram.json."""
    raw = os.environ.get("INSTAGRAM_TOKEN_JSON", "").strip()
    if raw:
        return json.loads(raw)
    return load_instagram_config()


def get_drive_service():
    """Build Google Drive service from env GDRIVE_TOKEN_JSON or local token_gdrive.json."""
    raw = os.environ.get("GDRIVE_TOKEN_JSON", "").strip()
    if raw:
        info = json.loads(raw)
    elif os.path.exists(GDRIVE_TOKEN_PATH):
        with open(GDRIVE_TOKEN_PATH, "r", encoding="utf-8") as f:
            info = json.load(f)
    else:
        raise FileNotFoundError("GDRIVE_TOKEN_JSON nao encontrado no ambiente nem em token_gdrive.json")

    creds = Credentials.from_authorized_user_info(info)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        if not raw and os.path.exists(GDRIVE_TOKEN_PATH):
            with open(GDRIVE_TOKEN_PATH, "w", encoding="utf-8") as wf:
                wf.write(creds.to_json())
    return build("drive", "v3", credentials=creds)


def download_drive_file(file_id: str, dest_path: str) -> None:
    """Download video file from Google Drive by ID into dest_path."""
    service = get_drive_service()
    request = service.files().get_media(fileId=file_id)
    with io.FileIO(dest_path, "wb") as fh:
        downloader = MediaIoBaseDownload(fh, request, chunksize=8 * 1024 * 1024)
        done = False
        while not done:
            status, done = downloader.next_chunk()
            if status:
                print(f"  Download Drive: {int(status.progress() * 100)}%")


def select_episode(fila: dict, target_slug: str | None, target_date: str, force: bool = False) -> dict | None:
    """Pick episode by explicit slug or first pending non-paused match for data_publicacao == target_date."""
    for ep in fila.get("episodios", []):
        if target_slug:
            if ep["episodio"] == target_slug:
                return ep
        elif ep.get("data_publicacao") == target_date:
            status = str(ep.get("status", ""))
            if not force and status.startswith("pausado"):
                print(f"Pulando {ep['episodio']}: status={status}")
                continue
            if force or ep.get("publicado_em", {}).get("instagram") is not True:
                return ep
    return None


def wait_until_brt(hhmm: str, tz: ZoneInfo) -> None:
    """Sleep until HH:MM today in America/Sao_Paulo (capped at 90 minutes for safety)."""
    parts = hhmm.strip().split(":")
    if len(parts) != 2:
        raise ValueError(f"Formato invalido para --wait-until (esperado HH:MM): {hhmm!r}")
    hour, minute = int(parts[0]), int(parts[1])
    now = datetime.datetime.now(tz)
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    remaining = (target - now).total_seconds()
    if remaining <= 0:
        print(f"Horario alvo {hhmm} ({tz.key}) ja alcancado; publicando imediatamente.")
        return
    if remaining > 5400:
        print(f"AVISO: espera ate {hhmm} excede 90 min ({remaining:.0f}s); publicando sem esperar.")
        return
    print(f"Aguardando ate {hhmm} {tz.key} ({remaining:.0f} segundos)...", flush=True)
    while True:
        left = (target - datetime.datetime.now(tz)).total_seconds()
        if left <= 0:
            break
        time.sleep(min(left, 30.0))


def publish_reel_via_drive_url(cfg: dict, drive_file_id: str, caption: str) -> tuple[str, str]:
    """Fallback publisher: temporarily share the Drive file publicly and let Meta fetch video_url."""
    drive = get_drive_service()
    perm = drive.permissions().create(
        fileId=drive_file_id,
        body={"type": "anyone", "role": "reader"},
        fields="id",
    ).execute()
    perm_id = perm["id"]
    print(f"Fallback Drive URL: permissao temporaria criada ({perm_id}) em {drive_file_id}.")

    try:
        base = cfg.get("api_base", "https://graph.instagram.com").rstrip("/")
        ver = cfg.get("api_version", "v22.0")
        ig_id = cfg["ig_user_id"]
        token = cfg["access_token"]
        video_url = f"https://drive.google.com/uc?export=download&id={drive_file_id}"

        print("1/3 [fallback video_url] Criando container Reels na Meta...")
        init_res = requests.post(
            f"{base}/{ver}/{ig_id}/media",
            data={
                "media_type": "REELS",
                "video_url": video_url,
                "caption": caption,
                "share_to_feed": "true",
                "thumb_offset": "0",
                "access_token": token,
            },
            timeout=60,
        )
        if not init_res.ok:
            raise RuntimeError(f"Fallback 1/3 init falhou: HTTP {init_res.status_code} - {init_res.text[:2000]}")
        container_id = init_res.json()["id"]

        print(f"2/3 [fallback video_url] Aguardando Meta processar container {container_id}...")
        deadline = time.time() + 180
        while True:
            st_res = requests.get(
                f"{base}/{ver}/{container_id}",
                params={"fields": "status_code,status", "access_token": token},
                timeout=30,
            )
            if not st_res.ok:
                raise RuntimeError(f"Fallback 2/3 status falhou: HTTP {st_res.status_code} - {st_res.text[:2000]}")
            st_data = st_res.json()
            code = st_data.get("status_code", "")
            if code == "FINISHED":
                break
            if code in ("ERROR", "EXPIRED"):
                raise RuntimeError(f"Fallback processamento falhou na Meta: {st_data}")
            if time.time() > deadline:
                raise TimeoutError(f"Fallback timeout aguardando container {container_id}: {st_data}")
            time.sleep(5)

        print("3/3 [fallback video_url] Publicando Reel no Instagram...")
        pub_res = requests.post(
            f"{base}/{ver}/{ig_id}/media_publish",
            data={"creation_id": container_id, "access_token": token},
            timeout=30,
        )
        if not pub_res.ok:
            raise RuntimeError(f"Fallback 3/3 publish falhou: HTTP {pub_res.status_code} - {pub_res.text[:2000]}")
        media_id = pub_res.json()["id"]

        link_res = requests.get(
            f"{base}/{ver}/{media_id}",
            params={"fields": "permalink", "access_token": token},
            timeout=30,
        )
        permalink = link_res.json().get("permalink", "") if link_res.ok else ""
        print(f"SUCESSO (fallback video_url)! Reel publicado! Media ID: {media_id}")
        if permalink:
            print(f"Link: {permalink}")
        return str(media_id), str(permalink)
    finally:
        try:
            drive.permissions().delete(fileId=drive_file_id, permissionId=perm_id).execute()
            print(f"Fallback Drive URL: permissao temporaria removida ({perm_id}).")
        except Exception as cleanup_exc:
            print(f"AVISO: falha ao remover permissao temporaria ({perm_id}): {cleanup_exc}")


def main():
    parser = argparse.ArgumentParser(description="Publicar Reel do dia no Instagram a partir do GitHub Actions.")
    parser.add_argument("--episodio", help="Slug especifico do episodio (opcional)")
    parser.add_argument("--date", help="Data alvo YYYY-MM-DD em America/Sao_Paulo (padrao: hoje)")
    parser.add_argument("--wait-until", default="", help="Aguardar ate HH:MM (America/Sao_Paulo) apos baixar o video")
    parser.add_argument("--force", action="store_true", help="Publicar mesmo se ja marcado como publicado no IG")
    parser.add_argument("--dry-run", action="store_true", help="Simular sem baixar nem postar")
    args = parser.parse_args()

    tz = ZoneInfo("America/Sao_Paulo")
    target_date = args.date or datetime.datetime.now(tz).date().isoformat()

    with open(FILA_PATH, "r", encoding="utf-8") as f:
        fila = json.load(f)

    ep = select_episode(fila, args.episodio, target_date, force=args.force)
    if not ep:
        print(f"Nenhum episodio pendente para {args.episodio or target_date}. Encerrando.")
        return

    slug = ep["episodio"]
    if ep.get("publicado_em", {}).get("instagram") is True and not args.force:
        print(f"{slug}: ja publicado no Instagram, pulando.")
        return

    ep_dir = os.path.join(BASE_DIR, "episodios", slug)
    caption = parse_instagram_caption(ep_dir, slug)
    if "O que você acha dessa virada de 2027?" in caption and not args.force:
        raise ValueError(
            f"{slug}: legenda generica de fallback detectada — adicione cta_comentario antes de publicar!"
        )
    local_ig = os.path.join(ep_dir, f"{slug}_ig.mp4")
    ig_drive_id = ep.get("ig_drive_file_id") or ep.get("drive_file_id")

    if args.dry_run:
        print(f"[DRY-RUN] Data: {ep.get('data_publicacao')} | Episodio: {slug}")
        print(f"[DRY-RUN] Local _ig.mp4 existe: {os.path.exists(local_ig)} | ig_drive_file_id: {ep.get('ig_drive_file_id')}")
        print(f"[DRY-RUN] wait_until: {args.wait_until or '(imediato)'}")
        print(f"[DRY-RUN] Legenda ({len(caption)} chars):\n{caption}")
        return

    cfg = load_ig_cfg()

    tmp_path = None
    if os.path.exists(local_ig):
        video_path = local_ig
    elif ig_drive_id:
        tmp_path = f"/tmp/{slug}_ig.mp4"
        print(f"Baixando {slug} do Google Drive (ID {ig_drive_id})...")
        download_drive_file(ig_drive_id, tmp_path)
        video_path = tmp_path
    else:
        raise FileNotFoundError(f"Sem arquivo local nem drive_file_id para {slug}")

    if args.wait_until:
        wait_until_brt(args.wait_until, tz)

    try:
        try:
            media_id, permalink = publish_reel(cfg, video_path, caption)
        except Exception as exc:
            if not ig_drive_id:
                raise
            print(f"AVISO: upload resumable falhou ({exc}). Acionando fallback via video_url do Google Drive...")
            media_id, permalink = publish_reel_via_drive_url(cfg, ig_drive_id, caption)
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)

    ep.setdefault("publicado_em", {})["instagram"] = True
    ep["instagram_media_id"] = media_id
    if permalink:
        ep["instagram_permalink"] = permalink

    with open(FILA_PATH, "w", encoding="utf-8") as f:
        json.dump(fila, f, ensure_ascii=False, indent=2)
    print(f"fila_publicacao.json atualizado para {slug}!")


if __name__ == "__main__":
    main()
