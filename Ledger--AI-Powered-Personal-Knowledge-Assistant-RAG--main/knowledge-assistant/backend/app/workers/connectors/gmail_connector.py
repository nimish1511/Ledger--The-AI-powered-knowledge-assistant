"""
Gmail connector.

Uses the Gmail API's `users.messages.list` + `users.messages.get`. Incremental
sync uses Gmail's `historyId` mechanism (far cheaper than re-listing all
messages), falling back to a full list on first sync or if the historyId has
expired (Gmail purges history after ~7 days of inactivity).
"""
import base64
from email.utils import parsedate_to_datetime

import httpx

from app.workers.connectors.base import BaseConnector, FetchedDocument

GMAIL_API_BASE = "https://gmail.googleapis.com/gmail/v1"


class GmailConnector(BaseConnector):
    def __init__(self, access_token: str, refresh_token: str | None = None):
        super().__init__(access_token, refresh_token)
        self._new_history_id: str | None = None

    def _headers(self):
        return {"Authorization": f"Bearer {self.access_token}"}

    async def _get_message(self, client: httpx.AsyncClient, message_id: str) -> FetchedDocument | None:
        resp = await client.get(
            f"{GMAIL_API_BASE}/users/me/messages/{message_id}",
            headers=self._headers(),
            params={"format": "full"},
        )
        if resp.status_code != 200:
            return None
        data = resp.json()

        headers = {h["name"]: h["value"] for h in data.get("payload", {}).get("headers", [])}
        subject = headers.get("Subject", "(no subject)")
        sender = headers.get("From", "")
        date_str = headers.get("Date")

        body_text = self._extract_body(data.get("payload", {}))

        metadata = {"from": sender, "labels": data.get("labelIds", [])}
        if date_str:
            try:
                metadata["date"] = parsedate_to_datetime(date_str).isoformat()
            except (TypeError, ValueError):
                pass

        return FetchedDocument(
            external_id=message_id,
            title=subject,
            text=f"From: {sender}\nSubject: {subject}\n\n{body_text}",
            mime_type="message/rfc822",
            source_url=f"https://mail.google.com/mail/u/0/#inbox/{message_id}",
            metadata=metadata,
        )

    def _extract_body(self, payload: dict) -> str:
        """Recursively find and decode the text/plain part of a (possibly multipart) message."""
        if payload.get("mimeType") == "text/plain" and "data" in payload.get("body", {}):
            return base64.urlsafe_b64decode(payload["body"]["data"]).decode("utf-8", errors="replace")

        for part in payload.get("parts", []):
            text = self._extract_body(part)
            if text:
                return text
        return ""

    async def fetch_full(self):
        async with httpx.AsyncClient(timeout=30.0) as client:
            page_token = None
            while True:
                params = {"maxResults": 100, "q": "-in:spam -in:trash"}
                if page_token:
                    params["pageToken"] = page_token
                resp = await client.get(f"{GMAIL_API_BASE}/users/me/messages", headers=self._headers(), params=params)
                resp.raise_for_status()
                data = resp.json()

                for msg_ref in data.get("messages", []):
                    doc = await self._get_message(client, msg_ref["id"])
                    if doc:
                        yield doc

                # capture the current historyId for future incremental syncs
                profile_resp = await client.get(f"{GMAIL_API_BASE}/users/me/profile", headers=self._headers())
                if profile_resp.status_code == 200:
                    self._new_history_id = str(profile_resp.json().get("historyId"))

                page_token = data.get("nextPageToken")
                if not page_token:
                    break

    async def fetch_incremental(self, cursor: str | None):
        if not cursor:
            async for doc in self.fetch_full():
                yield doc
            return

        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.get(
                f"{GMAIL_API_BASE}/users/me/history",
                headers=self._headers(),
                params={"startHistoryId": cursor, "historyTypes": "messageAdded"},
            )
            if resp.status_code != 200:
                # historyId expired or invalid — fall back to a full resync
                async for doc in self.fetch_full():
                    yield doc
                return

            data = resp.json()
            message_ids = set()
            for record in data.get("history", []):
                for added in record.get("messagesAdded", []):
                    message_ids.add(added["message"]["id"])

            for message_id in message_ids:
                doc = await self._get_message(client, message_id)
                if doc:
                    yield doc

            self._new_history_id = str(data.get("historyId", cursor))

    def get_new_cursor(self) -> str | None:
        return self._new_history_id
