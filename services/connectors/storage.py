"""Immutable raw payload archiving (local disk cache + optional MinIO/S3 upload)."""

import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from app.core.config import settings


@dataclass(frozen=True)
class ArchivedArtifact:
    sha256_hash: str
    s3_key: str
    local_path: Path
    uploaded_to_s3: bool


def archive_raw_bytes(
    source_code: str,
    content: bytes,
    extension: str = "json",
    base_local_dir: Path | None = None,
) -> ArchivedArtifact:
    sha256_hash = hashlib.sha256(content).hexdigest()
    date_prefix = datetime.now(timezone.utc).strftime("%Y/%m/%d")
    ext = extension.lstrip(".")
    s3_key = f"raw/{source_code}/{date_prefix}/{sha256_hash}.{ext}"

    local_root = base_local_dir or Path("data")
    local_path = local_root / s3_key
    local_path.parent.mkdir(parents=True, exist_ok=True)
    if not local_path.exists():
        local_path.write_bytes(content)

    uploaded = False
    try:
        import boto3
        from botocore.client import Config

        s3 = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
            config=Config(connect_timeout=2, read_timeout=5, retries={"max_attempts": 1}),
        )
        s3.put_object(Bucket=settings.s3_bucket_raw_docs, Key=s3_key, Body=content)
        uploaded = True
    except Exception:
        # Local disk cache remains authoritative if MinIO is not running yet.
        uploaded = False

    return ArchivedArtifact(
        sha256_hash=sha256_hash,
        s3_key=s3_key,
        local_path=local_path,
        uploaded_to_s3=uploaded,
    )
