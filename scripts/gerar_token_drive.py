import sys
from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = [
    "https://www.googleapis.com/auth/drive.file",
    "https://www.googleapis.com/auth/drive",
    "https://www.googleapis.com/auth/spreadsheets",
]


def main():
    secret_path = sys.argv[1] if len(sys.argv) > 1 else "client_secret.json"
    flow = InstalledAppFlow.from_client_secrets_file(secret_path, SCOPES)
    creds = flow.run_local_server(port=0)
    print("\n=== COPIE O JSON ABAIXO PARA O SECRET GDRIVE_TOKEN_JSON NO GITHUB ===\n")
    print(creds.to_json())


if __name__ == "__main__":
    main()
