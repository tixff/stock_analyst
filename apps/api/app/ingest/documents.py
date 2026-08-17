"""Download / extract annual reports into Document rows + text chunks."""

from __future__ import annotations

import hashlib
import json
import logging
import uuid
from datetime import date
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.ingest.cninfo import list_annual_reports
from app.ingest.hkex import list_hkex_annual_reports
from app.ingest.adapters.sec_edgar import list_sec_annual_reports
from app.ingest.object_store import get_object_store
from app.ingest.provider import normalize_symbol
from app.ingest.tickers import market_of
from app.models import Document

logger = logging.getLogger(__name__)

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "docs"


def _load_fixture(symbol: str) -> dict[str, Any] | None:
    sym = normalize_symbol(symbol)
    code = sym.split(".")[0]
    path = FIXTURE_DIR / f"{code}_annual_excerpt.json"
    if not path.exists():
        # alias common demo
        path = FIXTURE_DIR / "600519_annual_excerpt.json"
        if code != "600519" or not path.exists():
            return None
    return json.loads(path.read_text(encoding="utf-8"))


def extract_pdf_pages(data: bytes) -> list[dict[str, Any]]:
    from pypdf import PdfReader
    from io import BytesIO

    reader = PdfReader(BytesIO(data))
    pages: list[dict[str, Any]] = []
    for i, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception:  # noqa: BLE001
            text = ""
        text = text.strip()
        if text:
            pages.append({"page": i, "text": text[:8000]})
    return pages


def download_pdf(url: str, *, timeout: float = 60.0) -> bytes | None:
    try:
        with httpx.Client(timeout=timeout, follow_redirects=True) as client:
            resp = client.get(
                url,
                headers={"User-Agent": "Mozilla/5.0 stock-analyst-research"},
            )
            resp.raise_for_status()
            if "pdf" not in (resp.headers.get("content-type") or "").lower() and not url.lower().endswith(
                ".pdf"
            ):
                # still accept if body looks like pdf
                if not resp.content.startswith(b"%PDF"):
                    return None
            return resp.content
    except Exception as exc:  # noqa: BLE001
        logger.warning("pdf download failed %s: %s", url, exc)
        return None


def _preview(chunks: list[dict[str, Any]], limit: int = 1200) -> str:
    parts: list[str] = []
    n = 0
    for c in chunks:
        t = (c.get("text") or "").strip()
        if not t:
            continue
        parts.append(t)
        n += len(t)
        if n >= limit:
            break
    return "\n".join(parts)[:limit]


async def ensure_documents_for_symbol(
    session: AsyncSession,
    symbol: str,
    *,
    use_fixture: bool = False,
    max_reports: int = 1,
) -> list[dict[str, Any]]:
    """Persist documents and return pipeline-facing meta with chunks."""
    sym = normalize_symbol(symbol)
    settings = get_settings()
    out: list[dict[str, Any]] = []

    if use_fixture or settings.use_fixture_data:
        fixture = _load_fixture(sym)
        if not fixture:
            return []
        chunks = list(fixture.get("chunks") or [])
        source_uri = fixture.get("source_uri")
        for c in chunks:
            c.setdefault("source_uri", source_uri)
        preview = _preview(chunks)
        content_hash = hashlib.sha256(preview.encode("utf-8")).hexdigest()
        existing = (
            await session.execute(
                select(Document).where(
                    Document.symbol == sym,
                    Document.content_hash == content_hash,
                )
            )
        ).scalar_one_or_none()
        if existing is None:
            doc = Document(
                id=uuid.uuid4(),
                symbol=sym,
                doc_type=fixture.get("doc_type") or "annual_report",
                title=fixture.get("title") or "年报 fixture",
                source_uri=source_uri,
                storage_uri=None,
                as_of=date.fromisoformat(fixture["as_of"]) if fixture.get("as_of") else None,
                content_hash=content_hash,
                excerpt=preview,
                text_preview=preview,
                page_count=len(chunks),
                extract_status="ok",
                provider=fixture.get("provider") or "fixture",
            )
            session.add(doc)
            await session.flush()
            doc_id = str(doc.id)
        else:
            doc_id = str(existing.id)
            existing.excerpt = preview
            existing.text_preview = preview
            existing.extract_status = "ok"
            existing.page_count = len(chunks)

        out.append(
            {
                "id": doc_id,
                "doc_type": "annual_report",
                "title": fixture.get("title"),
                "source_uri": source_uri,
                "storage_uri": None,
                "as_of": fixture.get("as_of"),
                "excerpt": preview,
                "extract_status": "ok",
                "page_count": len(chunks),
                "provider": "fixture",
                "chunks": chunks,
            }
        )
        return out

    reports = []
    mkt = market_of(sym)
    if mkt == "US":
        reports = list_sec_annual_reports(sym, limit=max_reports)
    elif mkt == "HK":
        reports = list_hkex_annual_reports(sym, limit=max_reports)
    else:
        reports = list_annual_reports(sym, limit=max_reports)
    store = get_object_store()
    for rep in reports:
        pdf_url = rep.get("pdf_url") or rep.get("source_uri")
        title = rep.get("title") or "年度报告"
        as_of_s = rep.get("as_of")
        as_of_d = None
        if as_of_s:
            try:
                as_of_d = date.fromisoformat(str(as_of_s)[:10])
            except ValueError:
                as_of_d = None

        extract_status = "queued"
        storage_uri = None
        chunks: list[dict[str, Any]] = []
        content_hash = None
        preview = None
        page_count = None
        source_uri = pdf_url

        if pdf_url:
            raw = download_pdf(pdf_url)
            if raw:
                content_hash = hashlib.sha256(raw).hexdigest()
                key = f"annual/{sym.replace('.', '_')}/{content_hash[:16]}.pdf"
                try:
                    storage_uri = store.put_bytes(key, raw)
                except Exception as exc:  # noqa: BLE001
                    logger.warning("object put failed: %s", exc)
                    storage_uri = None
                try:
                    pages = extract_pdf_pages(raw)
                    chunks = [
                        {
                            "page": p["page"],
                            "text": p["text"],
                            "source_uri": source_uri or storage_uri,
                        }
                        for p in pages
                    ]
                    # keep engine input bounded
                    if len(chunks) > 80:
                        chunks = chunks[:40] + chunks[-40:]
                    preview = _preview(chunks)
                    page_count = len(pages)
                    extract_status = "ok" if chunks else "failed"
                except Exception as exc:  # noqa: BLE001
                    logger.warning("pdf extract failed: %s", exc)
                    extract_status = "failed"
            else:
                extract_status = "failed"
        else:
            extract_status = "failed"

        # dedupe by hash or title+date
        existing = None
        if content_hash:
            existing = (
                await session.execute(
                    select(Document).where(
                        Document.symbol == sym,
                        Document.content_hash == content_hash,
                    )
                )
            ).scalar_one_or_none()
        if existing is None:
            doc = Document(
                id=uuid.uuid4(),
                symbol=sym,
                doc_type="annual_report",
                title=title[:500],
                source_uri=source_uri,
                storage_uri=storage_uri,
                as_of=as_of_d,
                content_hash=content_hash,
                excerpt=preview,
                text_preview=preview,
                page_count=page_count,
                extract_status=extract_status,
                provider=rep.get("provider") or "filings",
            )
            session.add(doc)
            await session.flush()
            doc_id = str(doc.id)
        else:
            existing.storage_uri = storage_uri or existing.storage_uri
            existing.excerpt = preview or existing.excerpt
            existing.text_preview = preview or existing.text_preview
            existing.page_count = page_count or existing.page_count
            existing.extract_status = extract_status
            existing.source_uri = source_uri or existing.source_uri
            doc_id = str(existing.id)

        out.append(
            {
                "id": doc_id,
                "doc_type": "annual_report",
                "title": title,
                "source_uri": source_uri,
                "storage_uri": storage_uri,
                "as_of": as_of_s,
                "excerpt": preview,
                "extract_status": extract_status,
                "page_count": page_count,
                "provider": rep.get("provider") or "filings",
                "chunks": chunks,
            }
        )

    return out
