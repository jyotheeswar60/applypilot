"""Resume file validation and text extraction for PDF (PyMuPDF) and DOCX (python-docx)."""

from __future__ import annotations

import io
from pathlib import Path

from app.core.config import get_settings

ALLOWED_EXTENSIONS = {".pdf", ".docx"}
ALLOWED_CONTENT_TYPES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/octet-stream",  # Some browsers send generic type; verified by magic bytes below
}


class DocumentValidationError(ValueError):
    """Raised when an uploaded resume fails format, magic-byte, or size validation."""


def validate_resume_upload(filename: str, content_type: str, data: bytes) -> str:
    """Validate uploaded resume file extension, size, and magic bytes. Returns normalized extension."""
    settings = get_settings()
    if not filename:
        raise DocumentValidationError("Filename is required.")

    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise DocumentValidationError(
            f"Unsupported file format '{ext or 'unknown'}'. Only PDF and DOCX resumes are allowed."
        )

    if content_type and content_type.lower() not in ALLOWED_CONTENT_TYPES:
        raise DocumentValidationError(
            f"Unsupported MIME type '{content_type}'. Upload a valid PDF or DOCX file."
        )

    if not data:
        raise DocumentValidationError("Uploaded file is empty.")

    if len(data) > settings.max_resume_size_bytes:
        raise DocumentValidationError(
            f"File exceeds maximum allowed size of {settings.max_resume_size_mb} MB."
        )

    # Verify magic bytes to prevent spoofed extensions
    if ext == ".pdf" and not data.startswith(b"%PDF"):
        raise DocumentValidationError("File does not appear to be a valid PDF document.")
    if ext == ".docx" and not data.startswith(b"PK\x03\x04"):
        raise DocumentValidationError("File does not appear to be a valid DOCX archive.")

    return ext


def extract_text_from_pdf(data: bytes) -> str:
    """Extract text from a PDF byte buffer using PyMuPDF (fitz)."""
    try:
        import fitz  # PyMuPDF
    except ImportError as exc:
        raise RuntimeError("PyMuPDF (fitz) is required for PDF extraction.") from exc

    text_parts: list[str] = []
    try:
        with fitz.open(stream=data, filetype="pdf") as doc:
            for page in doc:
                page_text = page.get_text("text")
                if page_text:
                    text_parts.append(page_text.strip())
    except Exception as exc:
        raise DocumentValidationError("Failed to read PDF content. The file may be corrupted or encrypted.") from exc

    extracted = "\n\n".join(text_parts).strip()
    if not extracted:
        raise DocumentValidationError(
            "No readable text was found in this PDF. Please upload a text-based PDF (not a scanned image)."
        )
    return extracted


def extract_text_from_docx(data: bytes) -> str:
    """Extract text from a DOCX byte buffer using python-docx (paragraphs and tables)."""
    try:
        from docx import Document
    except ImportError as exc:
        raise RuntimeError("python-docx is required for DOCX extraction.") from exc

    parts: list[str] = []
    try:
        doc = Document(io.BytesIO(data))
        for para in doc.paragraphs:
            if para.text.strip():
                parts.append(para.text.strip())
        for table in doc.tables:
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
                if row_text:
                    parts.append(row_text)
    except Exception as exc:
        raise DocumentValidationError("Failed to read DOCX content. The file may be corrupted.") from exc

    extracted = "\n".join(parts).strip()
    if not extracted:
        raise DocumentValidationError("No readable text was found in this DOCX document.")
    return extracted


def extract_resume_text(filename: str, content_type: str, data: bytes) -> tuple[str, str]:
    """Validate and extract plain text from a PDF or DOCX resume. Returns (extension, text)."""
    ext = validate_resume_upload(filename, content_type, data)
    if ext == ".pdf":
        return ext, extract_text_from_pdf(data)
    return ext, extract_text_from_docx(data)
