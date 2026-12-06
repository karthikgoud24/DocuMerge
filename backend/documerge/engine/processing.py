import io
import re
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageOps
from pypdf import PdfReader, PdfWriter

MAGIC = {
    ".pdf": b"%PDF-",
    ".png": b"\x89PNG\r\n\x1a\n",
    ".jpg": b"\xff\xd8\xff",
    ".jpeg": b"\xff\xd8\xff",
    ".docx": b"PK\x03\x04",
}
def safe_name(name: str) -> str:
    base = Path(name).name
    base = re.sub(r"[^A-Za-z0-9._ -]", "_", base).strip(" .")
    return base[:120] or "document"

def validate(data: bytes, name: str, max_bytes: int) -> str:
    ext = Path(name).suffix.lower()
    if ext not in MAGIC: raise ValueError(f"Unsupported file type: {ext or 'unknown'}")
    if not data: raise ValueError("Empty file")
    if len(data) > max_bytes: raise ValueError("File exceeds the per-file size limit")
    if not data.startswith(MAGIC[ext]): raise ValueError("File signature does not match its extension")
    if ext == ".pdf":
        try:
            reader = PdfReader(io.BytesIO(data), strict=True)
            if reader.is_encrypted: raise ValueError("Encrypted PDFs are not supported")
            if len(reader.pages) == 0: raise ValueError("PDF has no pages")
        except ValueError: raise
        except Exception as exc: raise ValueError("Corrupted PDF") from exc
    elif ext in {".png", ".jpg", ".jpeg"}:
        try:
            with Image.open(io.BytesIO(data)) as im: im.verify()
        except Exception as exc: raise ValueError("Corrupted image") from exc
    else:
        try:
            from zipfile import ZipFile
            with ZipFile(io.BytesIO(data)) as z:
                if "word/document.xml" not in z.namelist(): raise ValueError("Invalid DOCX package")
        except ValueError: raise
        except Exception as exc: raise ValueError("Corrupted DOCX") from exc
    return ext

def to_pdf(data: bytes, ext: str, workdir: Path) -> bytes:
    if ext == ".pdf": return data
    if ext in {".png", ".jpg", ".jpeg"}:
        with Image.open(io.BytesIO(data)) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
            out = io.BytesIO()
            image.save(out, "PDF", resolution=150)
            return out.getvalue()
    if ext == ".docx":
        with tempfile.TemporaryDirectory(dir=workdir) as td:
            src = Path(td) / "input.docx"
            src.write_bytes(data)
            profile = Path(td) / "lo-profile"
            cmd = ["libreoffice", f"-env:UserInstallation=file://{profile}", "--headless",
                   "--convert-to", "pdf", "--outdir", td, str(src)]
            try:
                subprocess.run(cmd, check=True, capture_output=True, timeout=45)
            except FileNotFoundError as exc:
                raise ValueError("DOCX conversion requires LibreOffice") from exc
            except subprocess.TimeoutExpired as exc:
                raise ValueError("DOCX conversion timed out") from exc
            except subprocess.CalledProcessError as exc:
                raise ValueError("DOCX conversion failed") from exc
            output = Path(td) / "input.pdf"
            if not output.exists(): raise ValueError("DOCX conversion produced no PDF")
            return output.read_bytes()
    raise ValueError("Unsupported conversion")

def merge_pdf(parts: list[bytes], output: Path, max_pages: int) -> int:
    writer, expected = PdfWriter(), 0
    for raw in parts:
        reader = PdfReader(io.BytesIO(raw), strict=True)
        if reader.is_encrypted: raise ValueError("Encrypted PDFs are not supported")
        expected += len(reader.pages)
        if expected > max_pages: raise ValueError("Job exceeds maximum page count")
        for page in reader.pages: writer.add_page(page)
    with output.open("wb") as f: writer.write(f)
    check = PdfReader(str(output), strict=True)
    if len(check.pages) != expected: raise ValueError("Output page-count validation failed")
    return expected
