import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.asyncio


async def test_upload_rejects_unsupported_mime_type(client: AsyncClient, auth_headers: dict):
    files = {"file": ("image.png", b"fake-bytes", "image/png")}
    resp = await client.post("/api/v1/documents/upload", headers=auth_headers, files=files)
    assert resp.status_code == 415


async def test_upload_text_file_creates_document(client: AsyncClient, auth_headers: dict):
    content = b"This is a test note about project planning and deadlines."
    files = {"file": ("note.txt", content, "text/plain")}
    resp = await client.post("/api/v1/documents/upload", headers=auth_headers, files=files)
    assert resp.status_code == 202
    body = resp.json()
    assert body["title"] == "note.txt"
    assert body["mime_type"] == "text/plain"


async def test_list_documents_requires_auth(client: AsyncClient):
    resp = await client.get("/api/v1/documents")
    assert resp.status_code in (401, 403)


async def test_list_documents_returns_uploaded_files(client: AsyncClient, auth_headers: dict):
    files = {"file": ("note2.txt", b"Another note.", "text/plain")}
    await client.post("/api/v1/documents/upload", headers=auth_headers, files=files)

    resp = await client.get("/api/v1/documents", headers=auth_headers)
    assert resp.status_code == 200
    titles = [d["title"] for d in resp.json()]
    assert "note2.txt" in titles


async def test_get_nonexistent_document_returns_404(client: AsyncClient, auth_headers: dict):
    import uuid

    resp = await client.get(f"/api/v1/documents/{uuid.uuid4()}", headers=auth_headers)
    assert resp.status_code == 404
