import argparse
import datetime
import getpass
import json
import os
import sys

import requests

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOKEN_PATH = os.path.join(BASE_DIR, "token_instagram.json")
API_VERSION = "v22.0"


def detect_instagram_account(token: str, app_secret: str | None = None) -> dict:
    """Detect whether token is Instagram Login (IG...) or Facebook Page Graph API (EAA...) and fetch IG ID."""
    token = token.strip()
    if not token:
        raise ValueError("Token vazio.")

    if token.startswith("IG"):
        if app_secret:
            ex = requests.get(
                "https://graph.instagram.com/access_token",
                params={
                    "grant_type": "ig_exchange_token",
                    "client_secret": app_secret.strip(),
                    "access_token": token,
                },
                timeout=30,
            )
            ex.raise_for_status()
            token = ex.json().get("access_token", token)

        me = requests.get(
            f"https://graph.instagram.com/{API_VERSION}/me",
            params={"fields": "user_id,id,username", "access_token": token},
            timeout=30,
        )
        me.raise_for_status()
        data = me.json()
        ig_user_id = str(data.get("user_id") or data.get("id") or "")
        username = data.get("username", "")
        if not ig_user_id:
            raise RuntimeError(f"Nao foi possivel obter ig_user_id: {data}")
        return {
            "api_base": "https://graph.instagram.com",
            "api_version": API_VERSION,
            "ig_user_id": ig_user_id,
            "username": username,
            "access_token": token,
            "updated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        }

    # Facebook Login / Meta Unified Login SUAT token (EAA...)
    accs = requests.get(
        f"https://graph.facebook.com/{API_VERSION}/me/accounts",
        params={
            "fields": "id,name,instagram_business_account{id,username}",
            "access_token": token,
        },
        timeout=30,
    )
    if accs.ok:
        pages = accs.json().get("data", [])
        for page in pages:
            ig = page.get("instagram_business_account")
            if ig and ig.get("id"):
                return {
                    "api_base": "https://graph.facebook.com",
                    "api_version": API_VERSION,
                    "ig_user_id": str(ig["id"]),
                    "username": ig.get("username", ""),
                    "page_id": str(page.get("id", "")),
                    "page_name": page.get("name", ""),
                    "access_token": token,
                    "updated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                }

    # Meta Unified Login (System User Access Token) -> assigned_instagram_accounts
    assigned = requests.get(
        f"https://graph.facebook.com/{API_VERSION}/me/assigned_instagram_accounts",
        params={"fields": "id,username", "access_token": token},
        timeout=30,
    )
    assigned.raise_for_status()
    ig_list = assigned.json().get("data", [])
    if ig_list:
        ig = ig_list[0]
        return {
            "api_base": "https://graph.facebook.com",
            "api_version": API_VERSION,
            "ig_user_id": str(ig["id"]),
            "username": ig.get("username", ""),
            "access_token": token,
            "updated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        }

    raise RuntimeError(
        "Nenhuma conta do Instagram vinculada foi encontrada neste token. "
        "Verifique se o Instagram @pagaenaochoraoficial e profissional e esta conectado."
    )


def main():
    parser = argparse.ArgumentParser(description="Configurar acesso oficial da API do Instagram.")
    parser.add_argument("token", nargs="?", help="Token gerado no Meta for Developers (opcional via prompt)")
    parser.add_argument("--app-secret", help="App Secret do Instagram para converter em token de 60 dias")
    args = parser.parse_args()

    token = args.token or getpass.getpass("Cole o Token do Instagram e aperte Enter: ").strip()
    if not token:
        print("Nenhum token informado.", file=sys.stderr)
        sys.exit(1)

    config = detect_instagram_account(token, args.app_secret)
    with open(TOKEN_PATH, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)

    handle = f"@{config['username']}" if config.get("username") else "(sem username)"
    print(f"Instagram conectado: {handle} (ID: {config['ig_user_id']})")
    print(f"Configuracao salva em: {TOKEN_PATH}")


if __name__ == "__main__":
    main()
