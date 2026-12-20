import json
import os
import sys
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_PATH = os.path.join(BASE_DIR, "config_automacao.json")
TOKEN_PATH = os.path.join(BASE_DIR, "token_gdrive.json")
CAL_PATH = os.path.join(BASE_DIR, "videos_longos", "calendario_longos.json")

EPISODES = [
    "sem01_top5_sustos_2027",
    "sem02_top5_sustos_2027",
    "esp01_mei_simples_2027",
    "sem03_top5_sustos_2027",
    "esp02_virada_1_janeiro_2027",
    "esp03_adiamento_marco_2027",
]


def get_drive_service():
    if not os.path.exists(TOKEN_PATH):
        raise FileNotFoundError(f"Missing {TOKEN_PATH}")
    with open(TOKEN_PATH, "r", encoding="utf-8") as f:
        token_info = json.load(f)
    creds = Credentials.from_authorized_user_info(token_info)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        with open(TOKEN_PATH, "w", encoding="utf-8") as wf:
            wf.write(creds.to_json())
    return build("drive", "v3", credentials=creds)


def ensure_folder(service, name: str, parent_id: str) -> tuple[str, str]:
    q = (
        f"name = '{name}' and '{parent_id}' in parents "
        "and mimeType = 'application/vnd.google-apps.folder' and trashed = false"
    )
    res = service.files().list(q=q, fields="files(id, name, webViewLink)", pageSize=5).execute()
    files = res.get("files", [])
    if files:
        f = files[0]
        url = f.get("webViewLink") or f"https://drive.google.com/drive/folders/{f['id']}"
        return f["id"], url

    meta = {
        "name": name,
        "mimeType": "application/vnd.google-apps.folder",
        "parents": [parent_id],
    }
    created = service.files().create(body=meta, fields="id, name, webViewLink").execute()
    url = created.get("webViewLink") or f"https://drive.google.com/drive/folders/{created['id']}"
    return created["id"], url


def upload_if_missing(service, local_path: str, mime_type: str, folder_id: str) -> str:
    fname = os.path.basename(local_path)
    q = f"name = '{fname}' and '{folder_id}' in parents and trashed = false"
    res = service.files().list(q=q, fields="files(id, name)", pageSize=5).execute()
    files = res.get("files", [])
    if files:
        print(f"  [SKIP] Already on Drive: {fname} (ID {files[0]['id']})")
        return files[0]["id"]

    meta = {"name": fname, "parents": [folder_id]}
    media = MediaFileUpload(local_path, mimetype=mime_type, resumable=True)
    uploaded = service.files().create(body=meta, media_body=media, fields="id, name").execute()
    print(f"  [UP] Uploaded: {fname} -> ID {uploaded['id']}")
    return uploaded["id"]


def main():
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        config = json.load(f)
    raiz_id = config["google_drive"]["pasta_raiz_id"]

    service = get_drive_service()
    longos_folder_id, longos_folder_url = ensure_folder(service, "01 - Em Revisao - Longos", raiz_id)
    print(f"Drive folder ready: 01 - Em Revisao - Longos -> {longos_folder_url}")

    summary = {"folder_id": longos_folder_id, "folder_url": longos_folder_url, "episodes": {}}

    for ep in EPISODES:
        ep_dir = os.path.join(BASE_DIR, "videos_longos", ep)
        if not os.path.isdir(ep_dir):
            print(f"WARNING: Missing directory {ep_dir}")
            continue
        sub_id, sub_url = ensure_folder(service, ep, longos_folder_id)
        print(f"Episode folder {ep} -> {sub_url}")

        targets = [
            (os.path.join(ep_dir, f"{ep}_16x9.mp4"), "video/mp4"),
            (os.path.join(ep_dir, "thumbnail_16x9.jpg"), "image/jpeg"),
            (os.path.join(ep_dir, "metadados_youtube_longo.txt"), "text/plain"),
        ]
        uploaded_ids = {}
        for path, mime in targets:
            if os.path.isfile(path):
                uploaded_ids[os.path.basename(path)] = upload_if_missing(service, path, mime, sub_id)
            else:
                print(f"  [WARN] Missing local file: {path}")

        summary["episodes"][ep] = {"folder_id": sub_id, "folder_url": sub_url, "files": uploaded_ids}

    out_json = os.path.join(BASE_DIR, "videos_longos", "drive_upload_longos.json")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    print(f"Saved Drive summary -> {out_json}")


if __name__ == "__main__":
    main()
