
"""Přihlášení a vytvoření klientů Google Sheets a Drive."""

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from renderer import BASE


SECRETS = BASE / ".secrets"
CLIENT_FILE = SECRETS / "credentials.json"
TOKEN_FILE = SECRETS / "token.json"

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]


def authorize(interactive=False):
    credentials = None

    if TOKEN_FILE.exists():
        credentials = Credentials.from_authorized_user_file(
            str(TOKEN_FILE), SCOPES
        )

    if not credentials or not credentials.valid:
        if (
            credentials
            and credentials.expired
            and credentials.refresh_token
        ):
            credentials.refresh(Request())

        elif interactive:
            if not CLIENT_FILE.exists():
                raise FileNotFoundError(
                    f"Chybí OAuth soubor: {CLIENT_FILE}"
                )

            flow = InstalledAppFlow.from_client_secrets_file(
                str(CLIENT_FILE), SCOPES
            )

            credentials = flow.run_local_server(
                port=0,
                access_type="offline",
                prompt="consent",
            )

        else:
            raise RuntimeError(
                "Chybí přihlášení. Na PC spusť: "
                "python google_sync.py --auth"
            )

        SECRETS.mkdir(exist_ok=True)

        TOKEN_FILE.write_text(
            credentials.to_json(),
            encoding="utf-8",
        )

        try:
            TOKEN_FILE.chmod(0o600)
        except OSError:
            pass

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
