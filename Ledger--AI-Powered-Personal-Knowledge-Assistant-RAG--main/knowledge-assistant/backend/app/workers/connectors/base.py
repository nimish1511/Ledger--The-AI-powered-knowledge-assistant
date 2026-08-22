"""
Base connector interface.

Every knowledge source (Gmail, Drive, Notion, file uploads, and future ones
like Slack/GitHub) implements this interface. The ingestion worker (tasks.py)
is written against this abstraction only — adding a new source means adding
one new connector class and one line in the registry, nothing else changes.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class FetchedDocument:
    """A normalized document ready for the ingestion pipeline, regardless of origin."""
    external_id: str
    title: str
    text: str
    mime_type: str = "text/plain"
    source_url: str | None = None
    metadata: dict = field(default_factory=dict)


class BaseConnector(ABC):
    """
    Contract:
      - fetch_incremental() is used for scheduled syncs and only returns
        documents changed since the stored sync cursor.
      - fetch_full() is used for the first sync or a manual full re-sync.
      - Both are async generators so a worker can stream-process large
        accounts without holding everything in memory at once.
    """

    def __init__(self, access_token: str, refresh_token: str | None = None):
        self.access_token = access_token
        self.refresh_token = refresh_token

    @abstractmethod
    async def fetch_full(self):
        """Yields FetchedDocument. Also responsible for yielding a final cursor via set_cursor()."""
        raise NotImplementedError

    @abstractmethod
    async def fetch_incremental(self, cursor: str | None):
        """Yields FetchedDocument for items changed since `cursor`."""
        raise NotImplementedError

    def get_new_cursor(self) -> str | None:
        """Called after a fetch completes to persist provider-specific sync state (page token, historyId, etc)."""
        return None
