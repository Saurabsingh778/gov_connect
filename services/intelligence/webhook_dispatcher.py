"""Phase 6 Outbound Webhook Alert Dispatcher with HMAC-SHA256 Signing & SSRF Guard."""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import socket
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse


def compute_webhook_signature(payload_bytes: bytes, secret: str) -> str:
    """Compute an HMAC-SHA256 signature header (`sha256=<hex>`) for webhook authenticity."""
    digest = hmac.new(secret.encode("utf-8"), payload_bytes, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def verify_webhook_signature(payload_bytes: bytes, secret: str, signature_header: str) -> bool:
    """Verify an incoming `X-GovConnect-Signature` header in constant time."""
    if not signature_header or not signature_header.startswith("sha256="):
        return False
    expected = compute_webhook_signature(payload_bytes, secret)
    return hmac.compare_digest(expected, signature_header.strip())


def validate_webhook_url(url: str, *, allow_private_ips: bool = False) -> tuple[bool, str]:
    """Validate webhook target URL scheme and guard against SSRF to private/loopback networks."""
    try:
        parsed = urlparse(url.strip())
    except Exception:
        return False, "Malformed webhook URL."

    if parsed.scheme not in ("http", "https"):
        return False, "Webhook URL must use http:// or https://."
    if not parsed.hostname:
        return False, "Webhook URL must include a valid hostname."

    host = parsed.hostname.lower()
    if not allow_private_ips:
        if host in ("localhost", "127.0.0.1", "::1", "0.0.0.0") or host.endswith(".local"):
            return False, "Loopback or local hostnames are blocked for outbound webhooks."
        try:
            ip_obj = ipaddress.ip_address(host)
            if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_reserved:
                return False, f"Private or reserved IP address {host} is blocked for outbound webhooks."
        except ValueError:
            # Hostname rather than raw IP literal; best-effort DNS resolution check when online
            try:
                resolved = socket.getaddrinfo(host, None)
                for entry in resolved:
                    addr = entry[4][0]
                    ip_obj = ipaddress.ip_address(addr)
                    if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local:
                        return False, f"Hostname {host} resolves to a private/loopback IP."
            except OSError:
                # Offline or unresolved in sandbox; scheme + hostname checks already passed
                pass

    return True, "ok"


def build_watchlist_webhook_payload(
    *,
    watchlist_id: str,
    watchlist_name: str,
    alerts: list[dict[str, Any]],
) -> bytes:
    """Serialize a canonical JSON webhook payload for matched watchlist alerts."""
    body = {
        "event": "watchlist.alerts.digest",
        "version": "2.0",
        "sent_at": datetime.now(timezone.utc).isoformat(),
        "watchlist_id": watchlist_id,
        "watchlist_name": watchlist_name,
        "alert_count": len(alerts),
        "alerts": alerts,
    }
    return json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")


async def send_webhook_http(
    *,
    target_url: str,
    payload_bytes: bytes,
    secret: str,
    timeout_seconds: float = 10.0,
    allow_private_ips: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Sign and dispatch an outbound HTTP POST webhook (or simulate in `dry_run` mode)."""
    signature = compute_webhook_signature(payload_bytes, secret)
    ok, reason = validate_webhook_url(target_url, allow_private_ips=allow_private_ips)
    if not ok:
        return {
            "status": "FAILED",
            "http_status": None,
            "signature_header": signature,
            "error_message": reason,
        }

    if dry_run:
        return {
            "status": "DRY_RUN",
            "http_status": 200,
            "signature_header": signature,
            "error_message": None,
        }

    try:
        import httpx

        headers = {
            "Content-Type": "application/json",
            "User-Agent": "GovConnect-Webhook/2.0",
            "X-GovConnect-Event": "watchlist.alerts.digest",
            "X-GovConnect-Signature": signature,
        }
        async with httpx.AsyncClient(timeout=timeout_seconds, follow_redirects=False) as client:
            resp = await client.post(target_url, content=payload_bytes, headers=headers)
        delivered = 200 <= resp.status_code < 300
        return {
            "status": "DELIVERED" if delivered else "FAILED",
            "http_status": resp.status_code,
            "signature_header": signature,
            "error_message": None if delivered else f"HTTP {resp.status_code}",
        }
    except Exception as exc:
        return {
            "status": "FAILED",
            "http_status": None,
            "signature_header": signature,
            "error_message": str(exc)[:300],
        }
