import io
import re
from urllib.parse import urlparse

from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaIoBaseDownload

_ID = re.compile(r"^[A-Za-z0-9_-]{10,200}$")
_GOOGLE_WORKSPACE_TYPES = {
    "application/vnd.google-apps.document",
    "application/vnd.google-apps.spreadsheet",
    "application/vnd.google-apps.presentation",
    "application/vnd.google-apps.drawing",
}


def extract_drive_id(url: str) -> str:
    parsed = urlparse(url.strip())
    if parsed.scheme != "https" or parsed.hostname not in {"drive.google.com", "docs.google.com"}:
        raise ValueError("Only HTTPS drive.google.com and docs.google.com links are accepted")
    parts = [p for p in parsed.path.split("/") if p]
    candidate = None
    if (
        "file" in parts
        and "d" in parts
        or parts
        and parts[0] in {"document", "spreadsheets", "presentation", "drawings"}
        and "d" in parts
    ):
        i = parts.index("d")
        if i + 1 < len(parts):
            candidate = parts[i + 1]
    elif parts and parts[0] == "open":
        from urllib.parse import parse_qs

        candidate = parse_qs(parsed.query).get("id", [None])[0]
    if not candidate or not _ID.fullmatch(candidate):
        raise ValueError("Could not extract a valid Google Drive file ID")
    return candidate


def download_public_drive_file(url: str, api_key: str, max_bytes: int) -> tuple[str, bytes]:
    file_id = extract_drive_id(url)
    if not api_key:
        raise RuntimeError("Google Drive link import is not configured. Set GOOGLE_API_KEY.")

    service = build("drive", "v3", developerKey=api_key, cache_discovery=False)
    try:
        metadata = (
            service.files()
            .get(fileId=file_id, fields="id,name,mimeType,size", supportsAllDrives=True)
            .execute()
        )
        name = metadata.get("name", "drive-file")
        mime_type = metadata.get("mimeType", "")
        declared_size = int(metadata.get("size", 0) or 0)
        if declared_size > max_bytes:
            raise ValueError("Google Drive file exceeds the per-file size limit")

        if mime_type in _GOOGLE_WORKSPACE_TYPES:
            request = service.files().export_media(fileId=file_id, mimeType="application/pdf")
            if not name.lower().endswith(".pdf"):
                name = f"{name}.pdf"
        else:
            request = service.files().get_media(fileId=file_id, supportsAllDrives=True)

        output = io.BytesIO()
        downloader = MediaIoBaseDownload(output, request, chunksize=1024 * 1024)
        done = False
        while not done:
            _, done = downloader.next_chunk()
            if output.tell() > max_bytes:
                raise ValueError("Google Drive file exceeds the per-file size limit")
        return name, output.getvalue()
    except HttpError as exc:
        status = getattr(exc.resp, "status", None)
        if status in {401, 403, 404}:
            raise ValueError(
                "Google Drive file is not publicly accessible. Set its sharing to "
                "'Anyone with the link' and verify the link."
            ) from exc
        raise RuntimeError("Google Drive could not provide this file. Please try again.") from exc
