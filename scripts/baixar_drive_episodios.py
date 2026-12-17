import io
import json
import os
import sys
from googleapiclient.http import MediaIoBaseDownload

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

from scripts.subir_longos_drive import get_drive_service

FILA_PATH = os.path.join(BASE_DIR, "fila_publicacao.json")
DEFAULT_SLUGS = [
    "ep11_remedios_imposto_zero",
    "ep12_compras_internacionais_cbs",
    "ep13_saude_desconto_60",
    "ep14_profissionais_liberais_30",
    "ep15_escola_mensalidade_2027",
    "ep24_gasolina_combustivel_2027",
]


def download_file(service, file_id: str, dest_path: str) -> None:
    """Download a Google Drive file by ID to dest_path."""
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)
    request = service.files().get_media(fileId=file_id)
    with io.FileIO(dest_path, "wb") as fh:
        downloader = MediaIoBaseDownload(fh, request, chunksize=4 * 1024 * 1024)
        done = False
        while not done:
            status, done = downloader.next_chunk()
            if status:
                print(f"    {int(status.progress() * 100)}%")


def main():
    slugs = sys.argv[1:] or DEFAULT_SLUGS
    with open(FILA_PATH, "r", encoding="utf-8") as f:
        fila = json.load(f)
    by_slug = {ep["episodio"]: ep for ep in fila.get("episodios", [])}

    service = get_drive_service()
    for slug in slugs:
        ep = by_slug.get(slug)
        if not ep or not ep.get("drive_file_id"):
            print(f"[SKIP] {slug}: drive_file_id nao encontrado em fila_publicacao.json")
            continue
        dest = os.path.join(BASE_DIR, "episodios", slug, f"{slug}_drive_raw.mp4")
        if os.path.exists(dest) and os.path.getsize(dest) > 100_000:
            print(f"[OK] {slug}: ja baixado ({os.path.getsize(dest)} bytes)")
            continue
        print(f"[DOWN] Baixando {slug} (ID {ep['drive_file_id']}) -> {dest}")
        download_file(service, ep["drive_file_id"], dest)
        print(f"[OK] Salvo {dest} ({os.path.getsize(dest)} bytes)")


if __name__ == "__main__":
    main()
