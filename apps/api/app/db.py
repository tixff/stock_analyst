from collections.abc import AsyncGenerator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import get_settings


class Base(DeclarativeBase):
    pass


settings = get_settings()

connect_args = {}
if settings.database_url.startswith("sqlite"):
    connect_args = {"check_same_thread": False}

engine = create_async_engine(settings.database_url, echo=False, connect_args=connect_args)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


def _sqlite_column_names(sync_conn, table: str) -> set[str]:
    rows = sync_conn.execute(text(f"PRAGMA table_info({table})")).fetchall()
    return {r[1] for r in rows}


def ensure_sqlite_schema(sync_conn) -> None:
    """create_all does not ALTER; add columns on existing SQLite files."""
    if sync_conn.dialect.name != "sqlite":
        return
    tables = {
        r[0]
        for r in sync_conn.execute(
            text("SELECT name FROM sqlite_master WHERE type='table'")
        ).fetchall()
    }
    if "analysis_runs" in tables:
        cols = _sqlite_column_names(sync_conn, "analysis_runs")
        if "dcf_assumption_set_id" not in cols:
            sync_conn.execute(
                text("ALTER TABLE analysis_runs ADD COLUMN dcf_assumption_set_id VARCHAR(64)")
            )
    if "documents" in tables:
        cols = _sqlite_column_names(sync_conn, "documents")
        alters = {
            "storage_uri": "ALTER TABLE documents ADD COLUMN storage_uri TEXT",
            "text_preview": "ALTER TABLE documents ADD COLUMN text_preview TEXT",
            "page_count": "ALTER TABLE documents ADD COLUMN page_count INTEGER",
            "extract_status": "ALTER TABLE documents ADD COLUMN extract_status VARCHAR(16)",
        }
        for name, sql in alters.items():
            if name not in cols:
                sync_conn.execute(text(sql))


async def init_db_schema() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(ensure_sqlite_schema)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with SessionLocal() as session:
        yield session
