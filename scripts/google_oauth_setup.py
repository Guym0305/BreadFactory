#!/usr/bin/env python3
"""One-time OAuth sign-in. Prints a refresh token for Cloud Run (personal Gmail Drive).

1. APIs & Services → Credentials → OAuth client ID (Desktop app). Download JSON.
2. Set GOOGLE_OAUTH_CLIENT_SECRETS to that file path, or save as client_secret.json here.
3. Run: python scripts/google_oauth_setup.py
4. Sign in as the bakery Google account. Copy the three values into Cloud Run secrets/env.
"""

import os
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = [
    "https://www.googleapis.com/auth/documents",
    "https://www.googleapis.com/auth/drive",
]

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    secrets = os.environ.get("GOOGLE_OAUTH_CLIENT_SECRETS", str(ROOT / "client_secret.json"))
    flow = InstalledAppFlow.from_client_secrets_file(secrets, SCOPES)
    creds = flow.run_local_server(port=0)
    print("Add these to Cloud Run (Secret Manager recommended):")
    print("GOOGLE_DOCS_BACKUP=true")
    print(f"GOOGLE_OAUTH_CLIENT_ID={creds.client_id}")
    print(f"GOOGLE_OAUTH_CLIENT_SECRET={creds.client_secret}")
    print(f"GOOGLE_OAUTH_REFRESH_TOKEN={creds.refresh_token}")
    print("Optional: GOOGLE_DRIVE_FOLDER_ID=<folder in your Drive for delivery docs>")


if __name__ == "__main__":
    main()