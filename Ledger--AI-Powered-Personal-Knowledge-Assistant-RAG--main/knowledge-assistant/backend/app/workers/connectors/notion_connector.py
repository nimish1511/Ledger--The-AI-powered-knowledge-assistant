"""
Notion connector.

Uses Notion's search + blocks API. Notion doesn't expose a delta/history feed
on the free API tier in the same way Gmail/Drive do, so incremental sync here
is done by searching with `sort: last_edited_time` and stopping once we reach
pages last-edited before our stored cursor timestamp — cheaper than a full
re-crawl while still using only public API surface.
"""
import httpx

from app.workers.connectors.base import BaseConnector, FetchedDocument

NOTION_API_BASE = "https://api.notion.com/v1"
NOTION_VERSION = "2022-06-28"


class NotionConnector(BaseConnector):
    def __init__(self, access_token: str, refresh_token: str | None = None):
        super().__init__(access_token, refresh_token)
        self._latest_edited_time: str | None = None

    def _headers(self):
        return {
            "Authorization": f"Bearer {self.access_token}",
            "Notion-Version": NOTION_VERSION,
            "Content-Type": "application/json",
        }

    async def _get_page_text(self, client: httpx.AsyncClient, block_id: str) -> str:
        """Recursively walk a page's block children and flatten to plain text."""
        texts: list[str] = []
        cursor = None
        while True:
            params = {"page_size": 100}
            if cursor:
                params["start_cursor"] = cursor
            resp = await client.get(f"{NOTION_API_BASE}/blocks/{block_id}/children", headers=self._headers(), params=params)
            if resp.status_code != 200:
                break
            data = resp.json()

            for block in data.get("results", []):
                block_type = block.get("type")
                rich_text = block.get(block_type, {}).get("rich_text", [])
                line = "".join(rt.get("plain_text", "") for rt in rich_text)
                if line:
                    texts.append(line)
                if block.get("has_children"):
                    texts.append(await self._get_page_text(client, block["id"]))

            if not data.get("has_more"):
                break
            cursor = data.get("next_cursor")

        return "\n".join(texts)

    def _extract_title(self, page: dict) -> str:
        properties = page.get("properties", {})
        for prop in properties.values():
            if prop.get("type") == "title":
                rich_text = prop.get("title", [])
                return "".join(rt.get("plain_text", "") for rt in rich_text) or "(untitled)"
        return "(untitled)"

    async def _search_pages(self, client: httpx.AsyncClient, start_cursor: str | None = None):
        body = {
            "filter": {"property": "object", "value": "page"},
            "sort": {"direction": "descending", "timestamp": "last_edited_time"},
            "page_size": 50,
        }
        if start_cursor:
            body["start_cursor"] = start_cursor
        resp = await client.post(f"{NOTION_API_BASE}/search", headers=self._headers(), json=body)
        resp.raise_for_status()
        return resp.json()

    async def fetch_full(self):
        async with httpx.AsyncClient(timeout=30.0) as client:
            cursor = None
            first_page = True
            while True:
                data = await self._search_pages(client, cursor)
                for page in data.get("results", []):
                    if first_page:
                        self._latest_edited_time = page.get("last_edited_time")
                        first_page = False
                    text = await self._get_page_text(client, page["id"])
                    if text.strip():
                        yield FetchedDocument(
                            external_id=page["id"],
                            title=self._extract_title(page),
                            text=text,
                            mime_type="application/notion",
                            source_url=page.get("url"),
                            metadata={"last_edited_time": page.get("last_edited_time")},
                        )
                if not data.get("has_more"):
                    break
                cursor = data.get("next_cursor")

    async def fetch_incremental(self, cursor: str | None):
        if not cursor:
            async for doc in self.fetch_full():
                yield doc
            return

        async with httpx.AsyncClient(timeout=30.0) as client:
            search_cursor = None
            first_page = True
            while True:
                data = await self._search_pages(client, search_cursor)
                stop = False
                for page in data.get("results", []):
                    if first_page:
                        self._latest_edited_time = page.get("last_edited_time")
                        first_page = False
                    if page.get("last_edited_time", "") <= cursor:
                        stop = True
                        break
                    text = await self._get_page_text(client, page["id"])
                    if text.strip():
                        yield FetchedDocument(
                            external_id=page["id"],
                            title=self._extract_title(page),
                            text=text,
                            mime_type="application/notion",
                            source_url=page.get("url"),
                            metadata={"last_edited_time": page.get("last_edited_time")},
                        )
                if stop or not data.get("has_more"):
                    break
                search_cursor = data.get("next_cursor")

    def get_new_cursor(self) -> str | None:
        return self._latest_edited_time
