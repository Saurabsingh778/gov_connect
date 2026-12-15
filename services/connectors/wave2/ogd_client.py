"""Wave 2 Client: Paginated Open Government Data (data.gov.in) REST API Client.

Handles DATA_GOV_API_KEY auth, automatic offset pagination past the default 10-row cap,
polite rate limiting, exponential backoff retries, and raw JSON archiving.
"""

import time
from typing import Any, Iterator

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.core.config import settings

OGD_BASE_URL = "https://api.data.gov.in/resource"


class DataGovInError(RuntimeError):
    pass


class DataGovInClient:
    def __init__(
        self,
        api_key: str | None = None,
        page_size: int = 500,
        min_delay_seconds: float = 0.5,
        timeout_seconds: float = 30.0,
    ) -> None:
        self.api_key = (api_key or settings.effective_data_gov_api_key).strip()
        if not self.api_key:
            raise DataGovInError(
                "Missing DATA_GOV_API_KEY in environment/.env. Register a free API key at https://data.gov.in/"
            )
        self.page_size = max(1, min(page_size, 1000))
        self.min_delay_seconds = min_delay_seconds
        self.client = httpx.Client(
            timeout=timeout_seconds,
            follow_redirects=True,
            headers={"User-Agent": "GovConnect-Bot/0.2 (+https://github.com/Saurabsingh778/gov_connect)"},
        )

    def close(self) -> None:
        self.client.close()

    def __enter__(self) -> "DataGovInClient":
        return self

    def __exit__(self, *args: Any) -> None:
        self.close()

    @retry(
        retry=retry_if_exception_type((httpx.TimeoutException, httpx.HTTPStatusError)),
        stop=stop_after_attempt(4),
        wait=wait_exponential(multiplier=1, min=1, max=12),
        reraise=True,
    )
    def fetch_page(
        self,
        resource_id: str,
        offset: int = 0,
        limit: int | None = None,
        filters: dict[str, str] | None = None,
    ) -> tuple[dict[str, Any], bytes, str]:
        url = f"{OGD_BASE_URL}/{resource_id}"
        params: dict[str, Any] = {
            "api-key": self.api_key,
            "format": "json",
            "offset": offset,
            "limit": limit or self.page_size,
        }
        if filters:
            for k, v in filters.items():
                params[f"filters[{k}]"] = v

        resp = self.client.get(url, params=params)
        resp.raise_for_status()
        payload = resp.json()
        return payload, resp.content, str(resp.url)

    def iter_resource_pages(
        self,
        resource_id: str,
        max_records: int | None = None,
        filters: dict[str, str] | None = None,
    ) -> Iterator[tuple[dict[str, Any], bytes, str]]:
        offset = 0
        fetched = 0
        total: int | None = None

        while True:
            page_limit = self.page_size
            if max_records is not None:
                remaining = max_records - fetched
                if remaining <= 0:
                    break
                page_limit = min(page_limit, remaining)

            payload, raw_bytes, safe_url = self.fetch_page(
                resource_id=resource_id,
                offset=offset,
                limit=page_limit,
                filters=filters,
            )
            # Strip api-key from stored provenance URL
            redacted_url = safe_url.replace(self.api_key, "REDACTED")
            records = payload.get("records") or []
            if total is None:
                try:
                    total = int(payload.get("total", len(records)))
                except (TypeError, ValueError):
                    total = len(records)

            yield payload, raw_bytes, redacted_url

            count = len(records)
            if count == 0:
                break
            fetched += count
            offset += count
            if fetched >= total:
                break
            if self.min_delay_seconds > 0:
                time.sleep(self.min_delay_seconds)
