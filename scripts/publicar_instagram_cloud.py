import argparse
import datetime
import io
import json
import os
import sys
from zoneinfo import ZoneInfo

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


def select_episode(fila: dict, target_slug: str | None, target_date: str) -> dict | None:
    """Pick episode by explicit slug or matching data_publicacao == target_date."""
    for ep in fila.get("episodios", []):
        if target_slug:
            if ep["episodio"] == target_slug:
                return ep
        elif ep.get("data_publicacao") == target_date:
            return ep
    return None


def main():
    parser = argparse.ArgumentParser(description="Publicar Reel do dia no Instagram a partir do GitHub Actions.")
    parser.add_argument("--episodio", help="Slug especifico do episodio (opcional)")
    parser.add_argument("--date", help="Data alvo YYYY-MM-DD em America/Sao_Paulo (padrao: hoje)")
    parser.add_argument("--force", action="store_true", help="Publicar mesmo se ja marcado como publicado no IG")
    parser.add_argument("--dry-run", action="store_true", help="Simular sem baixar nem postar")
    args = parser.parse_args()

    tz = ZoneInfo("America/Sao_Paulo")
    target_date = args.date or datetime.datetime.now(tz).date().isoformat()

    with open(FILA_PATH, "r", encoding="utf-8") as f:
        fila = json.load(f)

    ep = select_episode(fila, args.episodio, target_date)
    if not ep:
        print(f"Nenhum episodio agendado para {args.episodio or target_date}. Encerrando.")
        return

    slug = ep["episodio"]
    if ep.get("publicado_em", {}).get("instagram") is True and not args.force:
        print(f"{slug}: ja publicado no Instagram, pulando.")
        return

    ep_dir = os.path.join(BASE_DIR, "episodios", slug)
    caption = parse_instagram_caption(ep_dir, slug)
    local_ig = os.path.join(ep_dir, f"{slug}_ig.mp4")
    ig_drive_id = ep.get("ig_drive_file_id") or ep.get("drive_file_id")

    if args.dry_run:
        print(f"[DRY-RUN] Data: {ep.get('data_publicacao')} | Episodio: {slug}")
        print(f"[DRY-RUN] Local _ig.mp4 existe: {os.path.exists(local_ig)} | ig_drive_file_id: {ep.get('ig_drive_file_id')}")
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

    try:
        media_id, permalink = publish_reel(cfg, video_path, caption)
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
