import json
import os
import sys

from googleapiclient.http import MediaFileUpload

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

from scripts.subir_longos_drive import ensure_folder, get_drive_service

CONFIG_PATH = os.path.join(BASE_DIR, "config_automacao.json")
FILA_PATH = os.path.join(BASE_DIR, "fila_publicacao.json")


def upload_ig_variant(service, local_path: str, folder_id: str, replace: bool = False) -> str:
    """Upload _ig.mp4 to folder_id, optionally replacing existing file in-place."""
    fname = os.path.basename(local_path)
    q = f"name = '{fname}' and '{folder_id}' in parents and trashed = false"
    res = service.files().list(q=q, fields="files(id, name, size)", pageSize=5).execute()
    files = res.get("files", [])
    media = MediaFileUpload(local_path, mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    if files:
        existing_id = files[0]["id"]
        if replace:
            updated = service.files().update(fileId=existing_id, media_body=media, fields="id, name").execute()
            print(f"  [UPD] Substituido no Drive: {fname} (ID {updated['id']})")
            return updated["id"]
        if int(files[0].get("size", 0)) > 1_000_000:
            print(f"  [SKIP] Ja existe no Drive: {fname} (ID {existing_id})")
            return existing_id

    meta = {"name": fname, "parents": [folder_id]}
    uploaded = service.files().create(body=meta, media_body=media, fields="id, name").execute()
    print(f"  [UP] Enviado: {fname} -> ID {uploaded['id']}")
    return uploaded["id"]


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Subir variantes _ig.mp4 para pasta 04 - Instagram Reels V2 no Drive.")
    parser.add_argument("--replace", nargs="+", default=[], help="Slugs de episodios para substituir mesmo ja existindo no Drive")
    args = parser.parse_args()
    replace_set = set(args.replace)

    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        config = json.load(f)
    raiz_id = config["google_drive"]["pasta_raiz_id"]

    with open(FILA_PATH, "r", encoding="utf-8") as f:
        fila = json.load(f)

    service = get_drive_service()
    folder_id, folder_url = ensure_folder(service, "04 - Instagram Reels V2", raiz_id)
    print(f"Pasta Drive: 04 - Instagram Reels V2 -> {folder_url}")

    updated = 0
    for ep in fila.get("episodios", []):
        slug = ep["episodio"]
        if ep.get("status") == "publicado" and ep.get("publicado_em", {}).get("instagram"):
            continue
        ig_path = os.path.join(BASE_DIR, "episodios", slug, f"{slug}_ig.mp4")
        if not os.path.exists(ig_path) or os.path.getsize(ig_path) < 1_000_000:
            continue
        # Skip if Drive raw polish is still pending/running for this episode
        raw_path = os.path.join(BASE_DIR, "episodios", slug, f"{slug}_drive_raw.mp4")
        if os.path.exists(raw_path):
            print(f"  [SKIP] {slug} ainda em polimento local, pulando por enquanto.")
            continue
        v2_path = os.path.join(BASE_DIR, "episodios", slug, f"{slug}_v2_oficial.mp4")
        if not os.path.exists(v2_path):
            continue
        print(f"Processando {slug}...")
        file_id = upload_ig_variant(service, ig_path, folder_id, replace=(slug in replace_set))
        if ep.get("ig_drive_file_id") != file_id:
            ep["ig_drive_file_id"] = file_id
            updated += 1

    with open(FILA_PATH, "w", encoding="utf-8") as f:
        json.dump(fila, f, ensure_ascii=False, indent=2)
    print(f"Concluido! {updated} episodios atualizados em fila_publicacao.json.")


if __name__ == "__main__":
    main()
