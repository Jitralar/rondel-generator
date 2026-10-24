
"""OAuth pro lokální běh i Render Cron Job."""

import os
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from renderer import BASE


SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive.file",
    "https://www.googleapis.com/auth/drive.readonly",
]

CLIENT_FILE = BASE / ".secrets/credentials.json"
LOCAL_TOKEN_FILE = BASE / ".secrets/token.json"

TOKEN_FILE = Path(
    os.environ.get("GOOGLE_TOKEN_PATH")
    or LOCAL_TOKEN_FILE
)


def authorize(interactive=False):
    credentials = None

    if TOKEN_FILE.is_file():
        credentials = Credentials.from_authorized_user_file(
            str(TOKEN_FILE),
            scopes=SCOPES,
        )

    if credentials and credentials.valid:
        return credentials

    if credentials and credentials.refresh_token:
        credentials.refresh(Request())

    elif interactive:
        if not CLIENT_FILE.is_file():
            raise FileNotFoundError(
                f"Chybí OAuth klient: {CLIENT_FILE}"
            )

        flow = InstalledAppFlow.from_client_secrets_file(
            str(CLIENT_FILE),
            SCOPES,
        )

        credentials = flow.run_local_server(
            port=0,
            access_type="offline",
            prompt="consent",
        )

    else:
        raise RuntimeError(
            f"Chybí platný OAuth token: {TOKEN_FILE}. "
            "Autorizaci proveď lokálně pomocí --auth."
        )

    # Lokální token ukládáme.
    # Render používá zabezpečený soubor z /etc/secrets.
    # Obnovený access token mu stačí v paměti.
    if not os.environ.get("GOOGLE_TOKEN_PATH"):
        TOKEN_FILE.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        TOKEN_FILE.write_text(
            credentials.to_json(),
            encoding="utf-8",
        )

        TOKEN_FILE.chmod(0o600)

    return credentials


def services(interactive=False):
    credentials = authorize(interactive)

    sheets = build(
        "sheets",
        "v4",
        credentials=credentials,
        cache_discovery=False,
    )

    drive = build(
        "drive",
        "v3",
        credentials=credentials,
        cache_discovery=False,
    )

    return sheets, drive
