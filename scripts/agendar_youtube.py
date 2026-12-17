import argparse
import json
import os
import re
import sys

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOKEN_PATH = os.path.join(BASE_DIR, "token_youtube.json")


def get_youtube_service():
    """Load and refresh OAuth credentials from token_youtube.json and build YouTube Data API v3 client."""
    if not os.path.exists(TOKEN_PATH):
        raise FileNotFoundError(
            f"Token nao encontrado em {TOKEN_PATH}. Rode primeiro: .venv/bin/python scripts/gerar_token_youtube.py"
        )
    with open(TOKEN_PATH, "r", encoding="utf-8") as f:
        info = json.load(f)
    creds = Credentials.from_authorized_user_info(info)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        with open(TOKEN_PATH, "w", encoding="utf-8") as wf:
            wf.write(creds.to_json())
    return build("youtube", "v3", credentials=creds)


def parse_youtube_metadata(ep_dir: str, slug: str) -> tuple[str, str, list[str]]:
    """Extract YouTube Shorts title, description, and tags from .txt and roteiro.json."""
    roteiro_path = os.path.join(ep_dir, "roteiro.json")
    txt_path = os.path.join(ep_dir, f"{slug}.txt")

    roteiro = {}
    if os.path.exists(roteiro_path):
        with open(roteiro_path, "r", encoding="utf-8") as f:
            roteiro = json.load(f)

    title = roteiro.get("titulo", slug)
    description = roteiro.get("descricao", "")

    if os.path.exists(txt_path):
        with open(txt_path, "r", encoding="utf-8") as f:
            raw = f.read()
        m = re.search(r"YOUTUBE SHORTS:\n(.*?)(?:\nINSTAGRAM REELS:|\nFONTE LEGAL:|\Z)", raw, re.S)
        if m:
            block = m.group(1).strip()
            lines = block.splitlines()
            if lines:
                title = lines[0].strip()
                description = "\n".join(lines[1:]).strip()

    tags = []
    for t in roteiro.get("palavras_busca_tiktok", []) + ["Reforma Tributária 2027", "Impostos", "Paga e Não Chora", "Shorts"]:
        if t and t not in tags:
            tags.append(t)

    return title[:100], description, tags[:15]


def resolve_video_path(ep_dir: str, slug: str) -> str:
    """Prefer _yt.mp4 variant, falling back to _v2_oficial.mp4."""
    yt_mp4 = os.path.join(ep_dir, f"{slug}_yt.mp4")
    if os.path.exists(yt_mp4):
        return yt_mp4
    v2_mp4 = os.path.join(ep_dir, f"{slug}_v2_oficial.mp4")
    if os.path.exists(v2_mp4):
        return v2_mp4
    raise FileNotFoundError(f"Nenhum video encontrado em {ep_dir} ({slug}_yt.mp4 ou {slug}_v2_oficial.mp4)")


def main():
    parser = argparse.ArgumentParser(description="Agendar video no YouTube via YouTube Data API v3.")
    parser.add_argument("episodio", nargs="?", help="Pasta do episodio (ex: episodios/ep20_ifood_restaurante_2027)")
    parser.add_argument("publish_at", nargs="?", help="Data/hora ISO 8601 (ex: 2026-12-17T19:30:00-03:00)")
    parser.add_argument("--check", action="store_true", help="Apenas testa token_youtube.json e mostra o canal conectado")
    args = parser.parse_args()

    youtube = get_youtube_service()

    if args.check:
        res = youtube.channels().list(part="snippet,status", mine=True).execute()
        items = res.get("items", [])
        if not items:
            print("Nenhum canal encontrado para esta conta Google.")
            sys.exit(1)
        ch = items[0]
        print(f"Canal autenticado: {ch['snippet']['title']} (ID: {ch['id']})")
        return

    if not args.episodio or not args.publish_at:
        parser.error("Informe episodio e publish_at, ou use --check.")

    ep_dir = os.path.abspath(args.episodio)
    slug = os.path.basename(ep_dir.rstrip("/"))
    video_path = resolve_video_path(ep_dir, slug)
    title, description, tags = parse_youtube_metadata(ep_dir, slug)

    body = {
        "snippet": {
            "title": title,
            "description": description,
            "tags": tags,
            "categoryId": "27",
            "defaultLanguage": "pt-BR",
        },
        "status": {
            "privacyStatus": "private",
            "publishAt": args.publish_at,
            "selfDeclaredMadeForKids": False,
        },
    }

    print(f"Enviando: {video_path}")
    print(f"Titulo ({len(title)} chars): {title}")
    print(f"Agendado para: {args.publish_at}")

    media = MediaFileUpload(video_path, mimetype="video/mp4", chunksize=4 * 1024 * 1024, resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            print(f"  Upload: {int(status.progress() * 100)}%")

    vid = response["id"]
    print(f"SUCESSO! Video ID: {vid}")
    print(f"YouTube Studio: https://studio.youtube.com/video/{vid}/edit")
    print(f"PublishAt: {response.get('status', {}).get('publishAt', args.publish_at)}")


if __name__ == "__main__":
    main()
