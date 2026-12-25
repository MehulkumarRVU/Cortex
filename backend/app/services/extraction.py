import csv
import io
import re
import zipfile
from collections.abc import Iterable
from pathlib import PurePath

from docx import Document as WordDocument
from openpyxl import load_workbook
from pypdf import PdfReader

from app.core.config import get_settings

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".xlsx", ".csv", ".txt", ".md"}
MAX_CHUNK_CHARS = 1100
CHUNK_OVERLAP = 140
MAX_ARCHIVE_ENTRIES = 5000
MAX_ARCHIVE_UNCOMPRESSED_BYTES = 100 * 1024 * 1024
MAX_COMPRESSION_RATIO = 100


def validate_upload(filename: str, content: bytes) -> None:
    extension = PurePath(filename).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError("Unsupported file type. Use PDF, DOCX, XLSX, CSV, TXT, or Markdown.")
    if extension == ".pdf":
        if not content.startswith(b"%PDF-"):
            raise ValueError("The uploaded file does not have a valid PDF signature.")
    elif extension in {".docx", ".xlsx"}:
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                files = archive.infolist()
                if len(files) > MAX_ARCHIVE_ENTRIES:
                    raise ValueError("The Office document contains too many archive entries.")
                expanded_size = sum(entry.file_size for entry in files)
                if expanded_size > MAX_ARCHIVE_UNCOMPRESSED_BYTES:
                    raise ValueError("The Office document expands beyond the 100 MB safety limit.")
                if any(
                    entry.file_size > 1024 * 1024
                    and entry.file_size / max(entry.compress_size, 1) > MAX_COMPRESSION_RATIO
                    for entry in files
                ):
                    raise ValueError("The Office document has an unsafe compression ratio.")
                required = "word/document.xml" if extension == ".docx" else "xl/workbook.xml"
                if required not in archive.namelist():
                    raise ValueError("The uploaded Office document is incomplete or invalid.")
        except zipfile.BadZipFile as error:
            raise ValueError("The uploaded Office document is not a valid ZIP package.") from error
    elif extension in {".txt", ".md", ".csv"}:
        try:
            content.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise ValueError("Text, Markdown, and CSV documents must use UTF-8 encoding.") from error


def extract_sections(filename: str, content: bytes) -> list[tuple[str, str]]:
    extension = PurePath(filename).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError("Unsupported file type. Use PDF, DOCX, XLSX, CSV, TXT, or Markdown.")
    if extension == ".pdf":
        sections = [
            (f"Page {page_number}", page.extract_text() or "")
            for page_number, page in enumerate(PdfReader(io.BytesIO(content)).pages, start=1)
        ]
        if get_settings().ocr_enabled:
            missing_pages = [
                page_number
                for page_number, (_, text) in enumerate(sections, start=1)
                if not text.strip()
            ]
            if missing_pages:
                try:
                    import fitz
                    import pytesseract
                    from PIL import Image

                    settings = get_settings()
                    if settings.tesseract_cmd:
                        pytesseract.pytesseract.tesseract_cmd = settings.tesseract_cmd
                    with fitz.open(stream=content, filetype="pdf") as pdf:
                        for page_number in missing_pages:
                            pixmap = pdf[page_number - 1].get_pixmap(dpi=200, alpha=False)
                            image = Image.open(io.BytesIO(pixmap.tobytes("png")))
                            text = pytesseract.image_to_string(image)
                            if text.strip():
                                sections[page_number - 1] = (f"Page {page_number}", text)
                except (ImportError, OSError, RuntimeError) as error:
                    raise ValueError(
                        "OCR is enabled but its image-processing or Tesseract runtime is unavailable."
                    ) from error
    elif extension == ".docx":
        document = WordDocument(io.BytesIO(content))
        sections = [
            (f"Paragraph {index}", paragraph.text)
            for index, paragraph in enumerate(document.paragraphs, start=1)
            if paragraph.text.strip()
        ]
        for table_index, table in enumerate(document.tables, start=1):
            for row_index, row in enumerate(table.rows, start=1):
                cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if cells:
                    sections.append((f"Table {table_index}, row {row_index}", " | ".join(cells)))
    elif extension == ".xlsx":
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        sections = []
        for sheet in workbook.worksheets:
            for row_index, row in enumerate(sheet.iter_rows(values_only=True), start=1):
                values = [str(value).strip() for value in row if value is not None and str(value).strip()]
                if values:
                    sections.append((f"{sheet.title}, row {row_index}", " | ".join(values)))
        workbook.close()
    elif extension == ".csv":
        rows = csv.reader(io.StringIO(content.decode("utf-8-sig"), newline=""))
        sections = [
            (f"Row {row_index}", " | ".join(value.strip() for value in row if value.strip()))
            for row_index, row in enumerate(rows, start=1)
            if any(value.strip() for value in row)
        ]
    else:
        sections = [("Text", content.decode("utf-8-sig"))]
    return [(locator, text.strip()) for locator, text in sections if text.strip()]


def make_chunks(sections: Iterable[tuple[str, str]]) -> list[tuple[str, str]]:
    chunks: list[tuple[str, str]] = []
    for locator, section in sections:
        text = re.sub(r"\s+", " ", section).strip()
        if not text:
            continue
        start = 0
        while start < len(text):
            end = min(start + MAX_CHUNK_CHARS, len(text))
            if end < len(text):
                boundary = text.rfind(" ", start + MAX_CHUNK_CHARS // 2, end)
                if boundary > start:
                    end = boundary
            chunk = text[start:end].strip()
            if chunk:
                chunks.append((locator, chunk))
            if end >= len(text):
                break
            start = max(start + 1, end - CHUNK_OVERLAP)
    return chunks
