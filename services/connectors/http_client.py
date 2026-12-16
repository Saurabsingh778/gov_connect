"""Polite HTTP client with rate limiting, ETag/Last-Modified caching, retries, and CAPTCHA detection."""

from __future__ import annotations

import time
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx

DEFAULT_USER_AGENT = "GovConnect-Bot/0.3 (+https://github.com/Saurabsingh778/gov_connect)"

CAPTCHA_MARKERS = (
    "g-recaptcha",
    "h-captcha",
    "enter the code shown",
    "enter captcha",
    "captchaimage",
    "securimage",
    "verify you are human",
    "cf-turnstile",
)


class CaptchaBlockedError(RuntimeError):
    """Raised when a government portal presents a CAPTCHA wall."""


@dataclass(frozen=True)
class HttpFetchResult:
    url: str
    status_code: int
    content: bytes
    content_type: str
    etag: str | None
    last_modified: str | None
    not_modified: bool = False


class PoliteHttpClient:
    """Synchronous HTTP client enforcing per-domain crawl delays and conditional requests."""

    def __init__(
        self,
        min_delay_seconds: float = 2.0,
        timeout_seconds: float = 30.0,
        max_retries: int = 3,
        verify_ssl: bool = True,
        user_agent: str = DEFAULT_USER_AGENT,
    ) -> None:
        self.min_delay_seconds = max(0.0, min_delay_seconds)
        self.max_retries = max(1, max_retries)
        self._last_request_by_host: dict[str, float] = {}
        self._client = httpx.Client(
            timeout=timeout_seconds,
            follow_redirects=True,
            verify=verify_ssl,
            headers={"User-Agent": user_agent},
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "PoliteHttpClient":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def _respect_domain_delay(self, url: str) -> None:
        if self.min_delay_seconds <= 0:
            return
        host = urlparse(url).netloc.lower()
        last_ts = self._last_request_by_host.get(host)
        if last_ts is not None:
            elapsed = time.monotonic() - last_ts
            if elapsed < self.min_delay_seconds:
                time.sleep(self.min_delay_seconds - elapsed)
        self._last_request_by_host[host] = time.monotonic()

    @staticmethod
    def looks_like_captcha(html_text: str) -> bool:
        lower = html_text.lower()
        return any(marker in lower for marker in CAPTCHA_MARKERS)

    def get(
        self,
        url: str,
        etag: str | None = None,
        last_modified: str | None = None,
        check_captcha: bool = True,
    ) -> HttpFetchResult:
        req_headers: dict[str, str] = {}
        if etag:
            req_headers["If-None-Match"] = etag
        if last_modified:
            req_headers["If-Modified-Since"] = last_modified

        last_exc: Exception | None = None
        for attempt in range(self.max_retries):
            self._respect_domain_delay(url)
            try:
                resp = self._client.get(url, headers=req_headers)
                if resp.status_code == 304:
                    return HttpFetchResult(
                        url=str(resp.url),
                        status_code=304,
                        content=b"",
                        content_type=resp.headers.get("content-type", ""),
                        etag=resp.headers.get("etag") or etag,
                        last_modified=resp.headers.get("last-modified") or last_modified,
                        not_modified=True,
                    )

                if resp.status_code in (429, 500, 502, 503, 504) and attempt + 1 < self.max_retries:
                    time.sleep(min(2**attempt, 8))
                    continue

                resp.raise_for_status()
                content_type = resp.headers.get("content-type", "application/octet-stream").split(";")[0].strip()

                if check_captcha and "html" in content_type.lower():
                    if self.looks_like_captcha(resp.text):
                        raise CaptchaBlockedError(f"CAPTCHA wall detected at {resp.url}")

                return HttpFetchResult(
                    url=str(resp.url),
                    status_code=resp.status_code,
                    content=resp.content,
                    content_type=content_type,
                    etag=resp.headers.get("etag"),
                    last_modified=resp.headers.get("last-modified"),
                    not_modified=False,
                )
            except CaptchaBlockedError:
                raise
            except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError) as exc:
                last_exc = exc
                if attempt + 1 < self.max_retries:
                    time.sleep(min(2**attempt, 8))
                    continue
                raise

        assert last_exc is not None
        raise last_exc
