
import re
from collections import deque
from urllib.parse import urlparse, parse_qs


FOLDER_MIME = "application/vnd.google-apps.folder"

SUPPORTED_IMAGES = {
    "image/jpeg",
    "image/png",
    "image/webp",
}


class PhotoSelectionRequired(Exception):
    pass


def get_drive_id(value, is_folder=False):
    value = str(value or "").strip()

    # Povolit i samotné ID
    if re.fullmatch(r"[A-Za-z0-9_-]{15,}", value):
        return value

    url = urlparse(value)

    if (
        url.scheme != "https"
        or url.hostname not in {
            "drive.google.com",
            "www.drive.google.com",
        }
    ):
        raise ValueError("Neplatný Google Drive odkaz.")

    pattern = (
        r"/folders/([A-Za-z0-9_-]+)"
        if is_folder
        else r"/file/d/([A-Za-z0-9_-]+)"
    )

    match = re.search(pattern, url.path)

    file_id = (
        match.group(1)
        if match
        else parse_qs(url.query).get("id", [""])[0]
    )

    if not re.fullmatch(r"[A-Za-z0-9_-]{15,}", file_id):
        raise ValueError("Nelze získat ID z odkazu.")

    return file_id


def list_event_photos(drive, folder_url, max_items=10000):
    folder_id = get_drive_id(folder_url, is_folder=True)

    folder = drive.files().get(
        fileId=folder_id,
        fields="id,mimeType",
        supportsAllDrives=True,
    ).execute()

    if folder["mimeType"] != FOLDER_MIME:
        raise ValueError("Odkaz nevede na složku.")

    queue = deque([(folder_id, "")])
    visited = set()
    photos = []
    scanned = 0

    while queue:
        current_id, current_path = queue.popleft()

        if current_id in visited:
            continue

        visited.add(current_id)
        page_token = None

        while True:
            response = drive.files().list(
                q=(
                    f"'{current_id}' in parents "
                    "and trashed = false"
                ),
                fields=(
                    "nextPageToken,"
                    "files(id,name,mimeType)"
                ),
                pageSize=1000,
                pageToken=page_token,
                supportsAllDrives=True,
                includeItemsFromAllDrives=True,
            ).execute()

            for item in response.get("files", []):
                scanned += 1

                if scanned > max_items:
                    raise ValueError(
                        "Složka obsahuje příliš mnoho "
                        "položek pro jeden průchod."
                    )

                name = item["name"]
                mime = item["mimeType"]

                if mime == FOLDER_MIME:
                    queue.append((
                        item["id"],
                        f"{current_path}/{name}",
                    ))

                elif mime in SUPPORTED_IMAGES:
                    photos.append({
                        "id": item["id"],
                        "name": name,
                        "path": f"{current_path}/{name}",
                    })

            page_token = response.get("nextPageToken")

            if not page_token:
                break

    return sorted(photos, key=lambda p: p["path"])


def resolve_photo(drive, folder_url, photo_url):
    # Ručně zvolená fotografie má přednost
    if photo_url:
        return get_drive_id(photo_url)

    if not folder_url:
        raise ValueError(
            "Chybí photo_url i event_folder_url."
        )

    photos = list_event_photos(drive, folder_url)

    if not photos:
        raise ValueError(
            "Ve složce nejsou žádné podporované fotografie."
        )

    if len(photos) > 1:
        raise PhotoSelectionRequired(
            f"Nalezeno {len(photos)} fotografií. "
            "Vyber jednu pomocí photo_url."
        )

    return photos[0]["id"]
