"""PDF text extraction. Kept as a standalone util since both the manual upload
endpoint and the Google Drive connector need to pull text out of PDF bytes."""
import io

from pypdf import PdfReader


def extract_text_from_pdf_bytes(pdf_bytes: bytes) -> str:
    """
    Extracts text page-by-page. Returns "" (not an exception) for
    encrypted/corrupt PDFs so a bad file doesn't crash an entire ingestion job —
    the caller logs it and the ingestion job's `documents_failed` counter increments.
    """
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
        if reader.is_encrypted:
            try:
                reader.decrypt("")  # try empty password before giving up
            except Exception:
                return ""
        pages_text = []
        for page in reader.pages:
            text = page.extract_text() or ""
            if text.strip():
                pages_text.append(text)
        return "\n\n".join(pages_text)
    except Exception:
        return ""
