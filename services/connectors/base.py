from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass(frozen=True)
class RawPayload:
    source_code: str
    source_url: str
    content_bytes: bytes
    mime_type: str
    fetched_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    etag: str | None = None
    last_modified: str | None = None


class BaseConnector(ABC):
    """Abstract adapter interface for every government portal connector."""

    source_code: str
    portal_name: str
    base_url: str
    min_delay_seconds: float = 2.0

    @abstractmethod
    async def fetch_index(self) -> list[dict[str, Any]]:
        """Fetch a listing of candidate record URLs or API items."""

    @abstractmethod
    async def fetch_detail(self, item: dict[str, Any]) -> RawPayload:
        """Fetch raw bytes (PDF/HTML/JSON) for a single record."""

    @abstractmethod
    def normalize(self, payload: RawPayload) -> dict[str, Any]:
        """Convert raw payload into a canonical GovConnect extraction dictionary."""

    @abstractmethod
    async def health_check(self) -> bool:
        """Verify portal reachability and expected structure without mutating state."""
