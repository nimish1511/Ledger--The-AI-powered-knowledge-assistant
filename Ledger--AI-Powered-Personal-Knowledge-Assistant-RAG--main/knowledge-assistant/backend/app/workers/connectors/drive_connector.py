"""
Google Drive connector.

Uses the Drive API's `files.list` with a `changes` feed for incremental sync
(Drive's `changes.list` API is the equivalent of Gmail's historyId mechanism).
For simplicity we only extract text from Google Docs (via export) and plain
text files; binary formats (images, unsupported types) are skipped, and PDFs
in Drive are handled the same way as uploaded PDFs via the shared PDF
extraction utility.
"""
import httpx

from app.utils.pdf_extract import extract_text_from_pdf_bytes
from app.workers.connectors.base import BaseConnector, FetchedDocument

DRIVE_API_BASE = "https://www.googleapis.com/drive/v3"

SUPPORTED_MIME_TYPES = {
    "application/vnd.google-apps.document": "google_doc",
    "text/plain": "text",
    "text/markdown": "text",
    "application/pdf": "pdf",
}


class GoogleDriveConnector(BaseConnector):
    def __init__(self, access_token: str, refresh_token: str | None = None):
        super().__init__(access_token, refresh_token)
        self._new_page_token: str | None = None

    def _headers(self):
        return {"Authorization": f"Bearer {self.access_token}"}

    async def _fetch_file_content(self, client: httpx.AsyncClient, file_id: str, mime_type: str) -> str | None:
        if mime_type == "application/vnd.google-apps.document":
            resp = await client.get(
                f"{DRIVE_API_BASE}/files/{file_id}/export", headers=self._headers(), params={"mimeType": "text/plain"}
            )
            return resp.text if resp.status_code == 200 else None

        if mime_type in ("text/plain", "text/markdown"):
            resp = await client.get(f"{DRIVE_API_BASE}/files/{file_id}", headers=self._headers(), params={"alt": "media"})
            return resp.text if resp.status_code == 200 else None

        if mime_type == "application/pdf":
            resp = await client.get(f"{DRIVE_API_BASE}/files/{file_id}", headers=self._headers(), params={"alt": "media"})
            if resp.status_code == 200:
                return extract_text_from_pdf_bytes(resp.content)
            return None

        return None

    async def _list_files(self, client: httpx.AsyncClient, page_token: str | None = None):
        mime_filter = " or ".join(f"mimeType='{m}'" for m in SUPPORTED_MIME_TYPES)
        params = {
            "q": f"trashed=false and ({mime_filter})",
            "fields": "nextPageToken, files(id,name,mimeType,webViewLink,modifiedTime)",
            "pageSize": 100,
        }
        if page_token:
            params["pageToken"] = page_token
        resp = await client.get(f"{DRIVE_API_BASE}/files", headers=self._headers(), params=params)
        resp.raise_for_status()
        return resp.json()

    async def fetch_full(self):
        async with httpx.AsyncClient(timeout=60.0) as client:
            page_token = None
            while True:
                data = await self._list_files(client, page_token)
                for f in data.get("files", []):
                    text = await self._fetch_file_content(client, f["id"], f["mimeType"])
                    if text and text.strip():
                        yield FetchedDocument(
                            external_id=f["id"],
                            title=f["name"],
                            text=text,
                            mime_type=f["mimeType"],
                            source_url=f.get("webViewLink"),
                            metadata={"modified_time": f.get("modifiedTime")},
                        )
                page_token = data.get("nextPageToken")
                if not page_token:
                    break

            # Get current start page token for future incremental syncs
            token_resp = await client.get(f"{DRIVE_API_BASE}/changes/startPageToken", headers=self._headers())
            if token_resp.status_code == 200:
                self._new_page_token = token_resp.json().get("startPageToken")

    async def fetch_incremental(self, cursor: str | None):
        if not cursor:
            async for doc in self.fetch_full():
                yield doc
            return

        async with httpx.AsyncClient(timeout=60.0) as client:
            page_token = cursor
            while page_token:
                resp = await client.get(
                    f"{DRIVE_API_BASE}/changes",
                    headers=self._headers(),
                    params={"pageToken": page_token, "fields": "nextPageToken,newStartPageToken,changes(fileId,removed,file(id,name,mimeType,webViewLink,modifiedTime))"},
                )
                if resp.status_code != 200:
                    break
                data = resp.json()

                for change in data.get("changes", []):
                    if change.get("removed"):
                        continue
                    f = change.get("file")
                    if not f or f.get("mimeType") not in SUPPORTED_MIME_TYPES:
                        continue
                    text = await self._fetch_file_content(client, f["id"], f["mimeType"])
                    if text and text.strip():
                        yield FetchedDocument(
                            external_id=f["id"],
                            title=f["name"],
                            text=text,
                            mime_type=f["mimeType"],
                            source_url=f.get("webViewLink"),
                            metadata={"modified_time": f.get("modifiedTime")},
                        )

                if "newStartPageToken" in data:
                    self._new_page_token = data["newStartPageToken"]
                    break
                page_token = data.get("nextPageToken")

    def get_new_cursor(self) -> str | None:
        return self._new_page_token
