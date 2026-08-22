"""
Upload file processing.

Handles the three "push" source types (PDF, Markdown, plain text) which
arrive via direct user upload rather than a polled OAuth connector. This is
intentionally NOT a BaseConnector subclass — there's nothing to poll — it's
called synchronously from the upload endpoint's background task.
"""
from app.utils.pdf_extract import extract_text_from_pdf_bytes

SUPPORTED_UPLOAD_TYPES = {
    "application/pdf": "pdf",
    "text/markdown": "markdown",
    "text/plain": "text",
    "text/x-markdown": "markdown",
}


class UnsupportedFileTypeError(Exception):
    pass


def extract_text(file_bytes: bytes, mime_type: str) -> str:
    if mime_type not in SUPPORTED_UPLOAD_TYPES:
        raise UnsupportedFileTypeError(f"Unsupported file type: {mime_type}")

    kind = SUPPORTED_UPLOAD_TYPES[mime_type]
    if kind == "pdf":
        return extract_text_from_pdf_bytes(file_bytes)

    # markdown and plain text: decode directly, stripping markdown syntax
    # noise is intentionally NOT done here — headings/lists carry retrieval
    # signal and the chunker handles paragraph structure fine as-is.
    return file_bytes.decode("utf-8", errors="replace")
