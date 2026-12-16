"""Synchronous SQLAlchemy session and upsert helpers for CLI ingestion pipelines."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import create_engine, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.db.models import Department, RawDocument, Source

engine = create_engine(settings.database_url_sync, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def get_or_create_source(
    session: Session,
    source_code: str,
    portal_name: str,
    base_url: str,
    tier: str = "TIER_2_DAILY",
) -> Source:
    src = session.execute(select(Source).where(Source.source_code == source_code)).scalar_one_or_none()
    if src is None:
        src = Source(
            source_id=uuid.uuid4(),
            source_code=source_code,
            portal_name=portal_name,
            base_url=base_url,
            tier=tier,
            health_status="ACTIVE",
        )
        session.add(src)
        session.flush()
    return src


def update_source_health(
    session: Session,
    source_id: uuid.UUID,
    health_status: str = "ACTIVE",
    mark_success: bool = True,
) -> None:
    src = session.execute(select(Source).where(Source.source_id == source_id)).scalar_one_or_none()
    if src is None:
        return
    src.health_status = health_status
    if mark_success:
        src.last_success_at = datetime.now(timezone.utc)
    session.flush()


def get_existing_raw_document(session: Session, source_id: uuid.UUID, sha256_hash: str) -> RawDocument | None:
    return session.execute(
        select(RawDocument).where(
            RawDocument.source_id == source_id,
            RawDocument.sha256_hash == sha256_hash,
        )
    ).scalar_one_or_none()


def record_raw_document(
    session: Session,
    source_id: uuid.UUID,
    source_url: str,
    sha256_hash: str,
    s3_key: str,
    mime_type: str,
    extractor_version: str = "v0.3.0",
) -> RawDocument:
    stmt = (
        pg_insert(RawDocument)
        .values(
            doc_id=uuid.uuid4(),
            source_id=source_id,
            source_url=source_url,
            sha256_hash=sha256_hash,
            s3_key=s3_key,
            mime_type=mime_type,
            extractor_version=extractor_version,
            fetched_at=datetime.now(timezone.utc),
        )
        .on_conflict_do_nothing(constraint="uq_raw_documents_source_hash")
    )
    session.execute(stmt)
    session.flush()
    return session.execute(
        select(RawDocument).where(
            RawDocument.source_id == source_id,
            RawDocument.sha256_hash == sha256_hash,
        )
    ).scalar_one()


def get_or_create_department(
    session: Session,
    name: str,
    ministry_or_state: str = "Government of India",
    level: str = "CENTRAL",
    official_url: str | None = None,
) -> Department:
    clean_name = " ".join(name.split())[:255]
    dept = session.execute(
        select(Department).where(Department.name == clean_name, Department.level == level)
    ).scalar_one_or_none()
    if dept is not None:
        if official_url and not dept.official_url:
            dept.official_url = official_url
            session.flush()
        return dept

    stmt = (
        pg_insert(Department)
        .values(
            department_id=uuid.uuid4(),
            name=clean_name,
            ministry_or_state=ministry_or_state[:255],
            level=level,
            official_url=official_url,
        )
        .on_conflict_do_nothing(constraint="uq_departments_name_level")
    )
    session.execute(stmt)
    session.flush()
    return session.execute(
        select(Department).where(Department.name == clean_name, Department.level == level)
    ).scalar_one()
