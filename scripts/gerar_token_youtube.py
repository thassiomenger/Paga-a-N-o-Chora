import os
import sys
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_SECRET = os.path.join(BASE_DIR, "client_secret.json")
TOKEN_PATH = os.path.join(BASE_DIR, "token_youtube.json")

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
    "https://www.googleapis.com/auth/youtube.force-ssl",
]


def main():
    secret_path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_SECRET
    if not os.path.exists(secret_path):
        raise FileNotFoundError(f"Arquivo client_secret nao encontrado: {secret_path}")

    flow = InstalledAppFlow.from_client_secrets_file(secret_path, SCOPES)
    creds = flow.run_local_server(port=0, prompt="select_account consent")

    with open(TOKEN_PATH, "w", encoding="utf-8") as f:
        f.write(creds.to_json())
    print(f"Token salvo com sucesso em: {TOKEN_PATH}")

    youtube = build("youtube", "v3", credentials=creds)
    res = youtube.channels().list(part="snippet", mine=True).execute()
    items = res.get("items", [])
    if items:
        ch = items[0]
        print(f"Canal conectado: {ch['snippet']['title']} (ID: {ch['id']})")
    else:
        print(
            "AVISO: Nenhum canal do YouTube encontrado nessa conta/perfil! "
            "Rode novamente e selecione pagaenaochoraoficial@gmail.com e o canal 'Paga e Não Chora'."
        )


if __name__ == "__main__":
    main()
