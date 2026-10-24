import os

from renderer import BASE, FONT_PATH, render_event

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import tempfile
import unicodedata

from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload

from google_api import services
from drive_photos import resolve_photo, PhotoSelectionRequired
from renderer import BASE, render_event


CONFIG_PATH = BASE / "config/google.json"
TAB = "Akce"


def load_config():
    spreadsheet_id = os.environ.get(
        "GOOGLE_SPREADSHEET_ID", ""
    ).strip()

    output_folder_id = os.environ.get(
        "GOOGLE_OUTPUT_FOLDER_ID", ""
    ).strip()

    # Render - údaje z environment variables
    if spreadsheet_id and output_folder_id:
        return {
            "spreadsheet_id": spreadsheet_id,
            "output_folder_id": output_folder_id,
        }

    # Lokální prostředí - původní google.json
    if (
        CONFIG_PATH.exists()
        and not spreadsheet_id
        and not output_folder_id
    ):
        return json.loads(
            CONFIG_PATH.read_text(encoding="utf-8")
        )

    raise RuntimeError(
        "Chybí konfigurace Google Sheets/Drive."
    )



# Nový sloupec přidáváme na konec kvůli kompatibilitě.
HEADERS = [
    "status",
    "date_text",
    "event_type",
    "title_1",
    "title_2",
    "photo_url",
    "focus_x",
    "focus_y",
    "zoom",
    "output_slug",
    "fb_url",
    "ig_url",
    "error",
    "processed_at",
    "event_folder_url",
]

OLD_HEADERS = HEADERS[:-1]

IMAGE_MIMES = {
    "image/jpeg",
    "image/png",
    "image/webp",
}


# --------------------------------------------------
# GOOGLE SHEETS - POMOCNÉ FUNKCE
# --------------------------------------------------

def sheet_range(address):
    return f"'{TAB}'!{address}"


def get_tab_info(sheets, spreadsheet_id):
    data = sheets.spreadsheets().get(
        spreadsheetId=spreadsheet_id,
        fields=(
            "sheets(properties("
            "sheetId,title,gridProperties(columnCount)"
            "))"
        ),
    ).execute()

    for item in data.get("sheets", []):
        props = item["properties"]

        if props["title"] == TAB:
            return props

    raise ValueError(f"V tabulce chybí list '{TAB}'.")


def read_headers(sheets, spreadsheet_id, columns=15):
    last_col = chr(ord("A") + columns - 1)

    result = sheets.spreadsheets().values().get(
        spreadsheetId=spreadsheet_id,
        range=sheet_range(f"A1:{last_col}1"),
    ).execute()

    return result.get("values", [[]])[0]


def validate_headers(sheets, spreadsheet_id):
    columns = get_tab_info(
        sheets, spreadsheet_id
    )["gridProperties"]["columnCount"]

    headers = read_headers(
        sheets,
        spreadsheet_id,
        min(columns, len(HEADERS)),
    )

    if headers == OLD_HEADERS:
        raise ValueError(
            "Tabulka má starou strukturu. "
            "Spusť: python google_sync.py --migrate"
        )

    if headers != HEADERS:
        raise ValueError(
            "Nesouhlasí hlavička A1:O1. "
            "Zkontroluj názvy a pořadí sloupců."
        )


def update_row(sheets, spreadsheet_id, row_number, changes):
    data = []

    for field, value in changes.items():
        column = chr(ord("A") + HEADERS.index(field))

        data.append({
            "range": sheet_range(f"{column}{row_number}"),
            "values": [[value]],
        })

    sheets.spreadsheets().values().batchUpdate(
        spreadsheetId=spreadsheet_id,
        body={
            "valueInputOption": "RAW",
            "data": data,
        },
    ).execute()



def make_file_chip(sheet_id, row_number, column_index, url):
    return {
        "updateCells": {
            "range": {
                "sheetId": sheet_id,
                "startRowIndex": row_number - 1,
                "endRowIndex": row_number,
                "startColumnIndex": column_index,
                "endColumnIndex": column_index + 1,
            },
            "rows": [{
                "values": [{
                    "userEnteredValue": {
                        "stringValue": "@"
                    },
                    "chipRuns": [{
                        "startIndex": 0,
                        "chip": {
                            "richLinkProperties": {
                                "uri": url
                            }
                        }
                    }]
                }]
            }],
            "fields": "userEnteredValue,chipRuns",
        }
    }


def write_file_chips(
    sheets, spreadsheet_id, row_number, fb_url, ig_url
):
    sheet_id = get_tab_info(
        sheets, spreadsheet_id
    )["sheetId"]

    requests = [
        make_file_chip(sheet_id, row_number, 10, fb_url),
        make_file_chip(sheet_id, row_number, 11, ig_url),
    ]

    sheets.spreadsheets().batchUpdate(
        spreadsheetId=spreadsheet_id,
        body={"requests": requests},
    ).execute()


# --------------------------------------------------
# FORMÁTOVÁNÍ TABULKY
# --------------------------------------------------

def configure_sheet(sheets, spreadsheet_id):
    props = get_tab_info(sheets, spreadsheet_id)
    tab_id = props["sheetId"]

    requests = [
        {
            "setDataValidation": {
                "range": {
                    "sheetId": tab_id,
                    "startRowIndex": 1,
                    "startColumnIndex": 0,
                    "endColumnIndex": 1,
                },
                "rule": {
                    "condition": {
                        "type": "ONE_OF_LIST",
                        "values": [
                            {"userEnteredValue": value}
                            for value in (
                                "DRAFT",
                                "READY",
                                "PROCESSING",
                                "REVIEW",
                                "DONE",
                                "ERROR",
                            )
                        ],
                    },
                    "strict": True,
                    "showCustomUi": True,
                },
            }
        },
        {
            "repeatCell": {
                "range": {
                    "sheetId": tab_id,
                    "startRowIndex": 1,
                    "startColumnIndex": 1,
                    "endColumnIndex": 2,
                },
                "cell": {
                    "userEnteredFormat": {
                        "numberFormat": {
                            "type": "TEXT"
                        }
                    }
                },
                "fields": "userEnteredFormat.numberFormat",
            }
        },
    ]

    sheets.spreadsheets().batchUpdate(
        spreadsheetId=spreadsheet_id,
        body={"requests": requests},
    ).execute()


# --------------------------------------------------
# MIGRACE EXISTUJÍCÍ TABULKY
# --------------------------------------------------

def migrate(sheets, spreadsheet_id):
    props = get_tab_info(sheets, spreadsheet_id)

    columns = props["gridProperties"]["columnCount"]

    headers = read_headers(
        sheets,
        spreadsheet_id,
        min(columns, len(HEADERS)),
    )

    if headers == HEADERS:
        configure_sheet(sheets, spreadsheet_id)
        print("Tabulka už má aktuální strukturu.")
        return

    if headers != OLD_HEADERS:
        raise ValueError(
            "Tabulka nemá očekávané původní hlavičky A1:N1. "
            "Nic neměním."
        )

    # Zvětšíme počet sloupců, pokud je potřeba.
    if columns < len(HEADERS):
        sheets.spreadsheets().batchUpdate(
            spreadsheetId=spreadsheet_id,
            body={
                "requests": [{
                    "updateSheetProperties": {
                        "properties": {
                            "sheetId": props["sheetId"],
                            "gridProperties": {
                                "columnCount": len(HEADERS)
                            },
                        },
                        "fields": "gridProperties.columnCount",
                    }
                }]
            },
        ).execute()

    # Původní sloupce zůstanou na svých místech.
    sheets.spreadsheets().values().update(
        spreadsheetId=spreadsheet_id,
        range=sheet_range("O1"),
        valueInputOption="RAW",
        body={
            "values": [["event_folder_url"]]
        },
    ).execute()

    configure_sheet(sheets, spreadsheet_id)

    print("Migrace dokončena.")
    print("Přidán sloupec O: event_folder_url")


# --------------------------------------------------
# GOOGLE DRIVE - VÝSTUPNÍ SLOŽKY
# --------------------------------------------------

def find_or_create_folder(drive, name, parent="root"):
    escaped = (
        name.replace("\\", "\\\\")
        .replace("'", "\\'")
    )

    result = drive.files().list(
        q=(
            f"name = '{escaped}' "
            f"and '{parent}' in parents "
            "and mimeType = "
            "'application/vnd.google-apps.folder' "
            "and trashed = false"
        ),
        fields="nextPageToken,files(id)",
        pageSize=100,
        supportsAllDrives=True,
        includeItemsFromAllDrives=True,
    ).execute()

    if result.get("files"):
        return result["files"][0]["id"]

    created = drive.files().create(
        body={
            "name": name,
            "parents": [parent],
            "mimeType": "application/vnd.google-apps.folder",
        },
        fields="id",
        supportsAllDrives=True,
    ).execute()

    return created["id"]


# --------------------------------------------------
# PRVNÍ VYTVOŘENÍ TABULKY
# --------------------------------------------------

def setup(sheets, drive):
    if CONFIG_PATH.exists():
        raise FileExistsError(
            f"{CONFIG_PATH} již existuje. "
            "Pro existující tabulku použij --migrate."
        )

    root_id = find_or_create_folder(
        drive, "PS Rondel - Generator"
    )

    output_id = find_or_create_folder(
        drive, "Vystupy", root_id
    )

    spreadsheet = sheets.spreadsheets().create(
        body={
            "properties": {
                "title": "PS Rondel - Akce"
            },
            "sheets": [{
                "properties": {
                    "title": TAB,
                    "gridProperties": {
                        "frozenRowCount": 1,
                        "columnCount": len(HEADERS),
                    },
                }
            }],
        },
        fields="spreadsheetId,spreadsheetUrl",
    ).execute()

    spreadsheet_id = spreadsheet["spreadsheetId"]

    sheets.spreadsheets().values().update(
        spreadsheetId=spreadsheet_id,
        range=sheet_range("A1:O2"),
        valueInputOption="RAW",
        body={
            "values": [
                HEADERS,
                [
                    "DRAFT",
                    "12. 10. 2026",
                    "Schůzka",
                    "VÝPRAVA",
                    "DO HASIČÁRNY",
                    "",
                    0.5,
                    0.35,
                    1.0,
                    "vyprava-do-hasicarny",
                    "",
                    "",
                    "",
                    "",
                    "",
                ],
            ]
        },
    ).execute()

    configure_sheet(sheets, spreadsheet_id)

    CONFIG_PATH.parent.mkdir(
        parents=True, exist_ok=True
    )

    CONFIG_PATH.write_text(
        json.dumps(
            {
                "spreadsheet_id": spreadsheet_id,
                "output_folder_id": output_id,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    print("Tabulka:", spreadsheet["spreadsheetUrl"])
    print(
        "Výstupy:",
        "https://drive.google.com/drive/folders/" + output_id,
    )


# --------------------------------------------------
# ZPRACOVÁNÍ ÚDAJŮ O AKCI
# --------------------------------------------------

def number(value, default, minimum, maximum, label):
    if value is None or str(value).strip() == "":
        return default

    try:
        parsed = float(str(value).replace(",", "."))
    except ValueError as error:
        raise ValueError(
            f"{label}: neplatné číslo."
        ) from error

    if not minimum <= parsed <= maximum:
        raise ValueError(
            f"{label} musí být od {minimum} do {maximum}."
        )

    return parsed


def slugify(value):
    normalized = unicodedata.normalize(
        "NFKD", str(value)
    )

    plain = "".join(
        char for char in normalized
        if not unicodedata.combining(char)
    )

    return (
        re.sub(
            r"[^a-z0-9]+", "-", plain.lower()
        ).strip("-")[:60]
        or "akce"
    )


def parse_event(raw_row, row_number):
    values = (
        raw_row + [""] * len(HEADERS)
    )[:len(HEADERS)]

    row = dict(zip(HEADERS, values))

    for required in (
        "date_text",
        "event_type",
        "title_1",
    ):
        if not str(row[required]).strip():
            raise ValueError(
                f"Řádek {row_number}: chybí {required}."
            )

    if (
        not str(row["photo_url"]).strip()
        and not str(row["event_folder_url"]).strip()
    ):
        raise ValueError(
            f"Řádek {row_number}: vyplň photo_url "
            "nebo event_folder_url."
        )

    custom_slug = str(row["output_slug"]).strip()

    if custom_slug:
        slug = slugify(custom_slug)
    else:
        slug = slugify(
            row["title_1"] + "-" + str(row["title_2"])
        ) + f"-r{row_number}"

    return {
        "date_text": str(row["date_text"]).strip(),
        "event_type": str(row["event_type"]).strip(),
        "title_1": str(row["title_1"]).strip(),
        "title_2": str(row["title_2"]).strip(),

        "photo_url": str(row["photo_url"]).strip(),
        "event_folder_url": str(
            row["event_folder_url"]
        ).strip(),

        "focus_x": number(
            row["focus_x"], 0.5, 0, 1, "focus_x"
        ),
        "focus_y": number(
            row["focus_y"], 0.35, 0, 1, "focus_y"
        ),
        "zoom": number(
            row["zoom"], 1.0, 1, 4, "zoom"
        ),

        "output_slug": slug,
    }


# --------------------------------------------------
# STAŽENÍ FOTOGRAFIE
# --------------------------------------------------

def download_photo(drive, file_id, destination):
    metadata = drive.files().get(
        fileId=file_id,
        fields="mimeType,size",
        supportsAllDrives=True,
    ).execute()

    if metadata.get("mimeType") not in IMAGE_MIMES:
        raise ValueError(
            "Fotografie musí být JPG, PNG nebo WebP."
        )

    if int(metadata.get("size", 0)) > 80 * 1024 * 1024:
        raise ValueError(
            "Fotografie je větší než 80 MB."
        )

    request = drive.files().get_media(
        fileId=file_id,
        supportsAllDrives=True,
    )

    with Path(destination).open("wb") as handle:
        downloader = MediaIoBaseDownload(
            handle, request
        )

        done = False

        while not done:
            _, done = downloader.next_chunk()


# --------------------------------------------------
# NAHRÁNÍ VÝSLEDKU NA DRIVE
# --------------------------------------------------

def upload_png(drive, folder_id, path):
    path = Path(path)

    escaped = (
        path.name.replace("\\", "\\\\")
        .replace("'", "\\'")
    )

    existing = drive.files().list(
        q=(
            f"name = '{escaped}' "
            f"and '{folder_id}' in parents "
            "and trashed = false"
        ),
        fields="files(id)",
        pageSize=2,
        supportsAllDrives=True,
        includeItemsFromAllDrives=True,
    ).execute().get("files", [])

    media = MediaFileUpload(
        str(path),
        mimetype="image/png",
        resumable=True,
    )

    if existing:
        result = drive.files().update(
            fileId=existing[0]["id"],
            media_body=media,
            fields="id,webViewLink",
            supportsAllDrives=True,
        ).execute()

    else:
        result = drive.files().create(
            body={
                "name": path.name,
                "parents": [folder_id],
                "mimeType": "image/png",
            },
            media_body=media,
            fields="id,webViewLink",
            supportsAllDrives=True,
        ).execute()

    return (
        result.get("webViewLink")
        or "https://drive.google.com/file/d/"
           f"{result['id']}/view"
    )


# --------------------------------------------------
# ZPRACOVÁNÍ ŘÁDKŮ READY
# --------------------------------------------------

def run_ready(sheets, drive, config, limit=0):
    spreadsheet_id = config["spreadsheet_id"]

    validate_headers(sheets, spreadsheet_id)

    response = sheets.spreadsheets().values().get(
        spreadsheetId=spreadsheet_id,
        range=sheet_range("A2:O"),
        valueRenderOption="FORMATTED_VALUE",
    ).execute()

    values = response.get("values", [])
    count = 0

    for row_number, row_values in enumerate(
        values, start=2
    ):
        if not row_values:
            continue

        if str(row_values[0]).strip().upper() != "READY":
            continue

        if limit and count >= limit:
            break

        count += 1

        update_row(
            sheets,
            spreadsheet_id,
            row_number,
            {
                "status": "PROCESSING",
                "error": "",
            },
        )

        try:
            event = parse_event(
                row_values, row_number
            )

            # 1. Vybereme fotografii.
            # photo_url má přednost před složkou.
            file_id = resolve_photo(
                drive,
                event.pop("event_folder_url"),
                event.pop("photo_url"),
            )

            # 2. Stáhneme fotografii a vygenerujeme PNG.
            with tempfile.TemporaryDirectory(
                prefix="rondel_"
            ) as temporary:

                workdir = Path(temporary)
                image_path = workdir / "photo.jpg"

                download_photo(
                    drive,
                    file_id,
                    image_path,
                )

                event["image_path"] = str(image_path)

                ensure_font(drive)

                images = render_event(
                    event,
                    workdir / "output",
                )

                # 3. Nahrajeme PNG na Drive.
                fb_url = upload_png(
                    drive,
                    config["output_folder_id"],
                    images["facebook"],
                )

                ig_url = upload_png(
                    drive,
                    config["output_folder_id"],
                    images["instagram"],
                )

                write_file_chips(
                    sheets,
                    spreadsheet_id,
                    row_number,
                    fb_url,
                    ig_url,
                )

                # Aktualizujeme stav a čas.
                update_row(
                    sheets,
                    spreadsheet_id,
                    row_number,
                    {
                        "status": "DONE",
                        "error": "",
                        "processed_at": datetime.now(
                            timezone.utc
                        ).isoformat(timespec="seconds"),
                    },
                )

            print(f"Řádek {row_number}: DONE")

        except PhotoSelectionRequired as error:
            # Více fotek, ale žádná není vybraná.
            update_row(
                sheets,
                spreadsheet_id,
                row_number,
                {
                    "status": "REVIEW",
                    "error": str(error)[:400],
                },
            )

            print(
                f"Řádek {row_number}: REVIEW - {error}"
            )

        except Exception as error:
            message = (
                f"{type(error).__name__}: {error}"
            ).replace("\n", " ")[:400]

            update_row(
                sheets,
                spreadsheet_id,
                row_number,
                {
                    "status": "ERROR",
                    "error": message,
                },
            )

            print(
                f"Řádek {row_number}: ERROR - {message}"
            )

    print(f"Zpracované řádky READY: {count}")



def convert_existing_links_to_chips(sheets, spreadsheet_id):
    sheet_id = get_tab_info(
        sheets, spreadsheet_id
    )["sheetId"]

    response = sheets.spreadsheets().values().get(
        spreadsheetId=spreadsheet_id,
        range=sheet_range("K2:L"),
    ).execute()

    rows = response.get("values", [])
    requests = []

    for row_number, row in enumerate(rows, start=2):
        for index, url in enumerate(row[:2]):
            if not str(url).startswith(
                "https://drive.google.com/"
            ):
                continue

            requests.append(
                make_file_chip(
                    sheet_id,
                    row_number,
                    10 + index,
                    url,
                )
            )

    for start in range(0, len(requests), 100):
        sheets.spreadsheets().batchUpdate(
            spreadsheetId=spreadsheet_id,
            body={
                "requests": requests[start:start + 100]
            },
        ).execute()

    print(f"Převedeno {len(requests)} odkazů na čipy.")


def ensure_font(drive):
    # Na počítači už font existuje.
    if FONT_PATH.is_file():
        return

    file_id = os.environ.get(
        "GOOGLE_FONT_FILE_ID", ""
    ).strip()

    if not file_id:
        raise FileNotFoundError(
            "Chybí font a GOOGLE_FONT_FILE_ID."
        )

    metadata = drive.files().get(
        fileId=file_id,
        fields="size",
        supportsAllDrives=True,
    ).execute()

    if int(metadata.get("size", 0)) > 2 * 1024 * 1024:
        raise ValueError(
            "Soubor fontu je větší než 2 MB."
        )

    FONT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    temporary_path = FONT_PATH.with_suffix(".partial")

    try:
        request = drive.files().get_media(
            fileId=file_id,
            supportsAllDrives=True,
        )

        with temporary_path.open("wb") as file:
            downloader = MediaIoBaseDownload(
                file,
                request,
            )

            done = False

            while not done:
                _, done = downloader.next_chunk()

        # Ověříme, že jde o čitelný font.
        from PIL import ImageFont

        ImageFont.truetype(
            str(temporary_path),
            size=12,
        )

        temporary_path.replace(FONT_PATH)

    finally:
        temporary_path.unlink(missing_ok=True)


# --------------------------------------------------
# MAIN
# --------------------------------------------------

def main():
    parser = argparse.ArgumentParser()

    operation = parser.add_mutually_exclusive_group(
        required=True
    )

    operation.add_argument(
        "--auth", action="store_true"
    )

    operation.add_argument(
        "--setup", action="store_true"
    )

    operation.add_argument(
        "--migrate", action="store_true"
    )

    operation.add_argument(
        "--run", action="store_true"
    )

    operation.add_argument(
        "--chips", action="store_true"
    )

    parser.add_argument(
        "--limit",
        type=int,
        default=0,
    )

    args = parser.parse_args()

    sheets, drive = services(
        interactive=args.auth or args.setup
    )

    if args.auth:
        print("Google přihlášení hotovo.")
        return

    if args.setup:
        setup(sheets, drive)
        return

    config = load_config()

    if args.migrate:
        migrate(
            sheets,
            config["spreadsheet_id"],
        )
    
    elif args.chips:
        convert_existing_links_to_chips(
            sheets,
            config["spreadsheet_id"],
        )

    else:
        run_ready(
            sheets,
            drive,
            config,
            max(0, args.limit),
        )


if __name__ == "__main__":
    main()
