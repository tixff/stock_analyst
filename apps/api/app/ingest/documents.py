"""Download / extract annual reports into Document rows + text chunks."""

from __future__ import annotations

import hashlib
import json
import logging
import re
import uuid
from datetime import date
from html.parser import HTMLParser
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


class _HtmlTextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in {"script", "style", "noscript"} or t.endswith(":hidden"):
            self._skip += 1
        elif t in {"p", "div", "tr", "h1", "h2", "h3", "h4", "li", "br", "table"}:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in {"script", "style", "noscript"} or t.endswith(":hidden"):
            if self._skip:
                self._skip -= 1
        elif t in {"p", "div", "tr", "h1", "h2", "h3", "h4", "li"}:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip:
            return
        text = data.strip()
        if text:
            self.parts.append(text)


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


def extract_html_chunks(data: bytes, *, chunk_size: int = 4000, max_chunks: int = 80) -> list[dict[str, Any]]:
    text = data.decode("utf-8", errors="ignore")
    parser = _HtmlTextExtractor()
    try:
        parser.feed(text)
        parser.close()
    except Exception:  # noqa: BLE001
        blob = re.sub(r"<[^>]+>", " ", text)
    else:
        blob = " ".join(parser.parts)
    lines = [ln.strip() for ln in blob.splitlines() if ln.strip()]
    kept: list[str] = []
    for ln in lines:
        if ln.startswith("http://") or ln.startswith("https://"):
            continue
        if "fasb.org" in ln or "xbrl.org" in ln:
            continue
        if "sec.gov" in ln and " " not in ln:
            continue
        if re.match(r"^\d{10}\b", ln):
            continue
        tokens = ln.split()
        if sum(1 for w in tokens if ":" in w) >= 2:
            continue
        letters = sum(ch.isalpha() for ch in ln)
        cjk = sum(1 for ch in ln if "\u4e00" <= ch <= "\u9fff")
        if cjk < 8 and letters < 12 and " " not in ln:
            continue
        kept.append(ln)
    blob = re.sub(r"[ \t]+", " ", "\n".join(kept))
    lower = blob.lower()
    for marker in ("item 4.", "information on the company", "item 5.", "business overview"):
        idx = lower.find(marker)
        if idx >= 800:
            blob = blob[idx:]
            break
    chunks: list[dict[str, Any]] = []
    if not blob:
        return chunks
    limit = min(len(blob), chunk_size * max_chunks)
    for i, start in enumerate(range(0, limit, chunk_size), start=1):
        piece = blob[start : start + chunk_size].strip()
        if piece:
            chunks.append({"page": i, "text": piece[:8000]})
    return chunks


def _filing_headers(url: str) -> dict[str, str]:
    if "sec.gov" in url.lower():
        settings = get_settings()
        ua = getattr(settings, "sec_user_agent", None) or "StockAnalyst/0.11 (local; research@example.com)"
        return {
            "User-Agent": ua,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Encoding": "gzip, deflate",
        }
    return {"User-Agent": "Mozilla/5.0 stock-analyst-research"}


def download_filing(url: str, *, timeout: float = 90.0) -> tuple[bytes | None, str]:
    """Return (body, kind) where kind is pdf | html | unknown."""
    try:
        with httpx.Client(timeout=timeout, follow_redirects=True) as client:
            resp = client.get(url, headers=_filing_headers(url))
            resp.raise_for_status()
            body = resp.content
            ctype = (resp.headers.get("content-type") or "").lower()
            if body.startswith(b"%PDF") or "pdf" in ctype or url.lower().endswith(".pdf"):
                return body, "pdf"
            if (
                "html" in ctype
                or url.lower().endswith((".htm", ".html"))
                or body.lstrip()[:32].lower().startswith((b"<!doctype", b"<html", b"<document"))
            ):
                return body, "html"
            return body, "unknown"
    except Exception as exc:  # noqa: BLE001
        logger.warning("filing download failed %s: %s", url, exc)
        return None, "unknown"


def download_pdf(url: str, *, timeout: float = 60.0) -> bytes | None:
    body, kind = download_filing(url, timeout=timeout)
    if kind == "pdf":
        return body
    return None


def _prefer_document(rows: list[Document]) -> Document:
    def key(row: Document) -> tuple:
        created = row.created_at
        ts = created.timestamp() if created is not None else 0.0
        return (
            row.extract_status == "ok",
            bool(row.excerpt or row.text_preview),
            ts,
        )

    return max(rows, key=key)


async def _existing_document(
    session: AsyncSession,
    symbol: str,
    *,
    content_hash: str | None,
    source_uri: str | None,
) -> Document | None:
    rows: list[Document] = []
    if content_hash:
        rows = list(
            (
                await session.execute(
                    select(Document).where(
                        Document.symbol == symbol,
                        Document.content_hash == content_hash,
                    )
                )
            ).scalars()
        )
    if not rows and source_uri:
        rows = list(
            (
                await session.execute(
                    select(Document).where(
                        Document.symbol == symbol,
                        Document.source_uri == source_uri,
                    )
                )
            ).scalars()
        )
    if not rows:
        return None
    keep = _prefer_document(rows)
    for extra in rows:
        if extra.id != keep.id:
            await session.delete(extra)
    return keep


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
    if not reports:
        existing_rows = list(
            (
                await session.execute(
                    select(Document)
                    .where(Document.symbol == sym, Document.source_uri.isnot(None))
                    .order_by(Document.created_at.desc())
                    .limit(max_reports)
                )
            ).scalars()
        )
        for row in existing_rows:
            reports.append(
                {
                    "title": row.title,
                    "as_of": row.as_of.isoformat() if row.as_of else None,
                    "pdf_url": row.source_uri,
                    "source_uri": row.source_uri,
                    "provider": row.provider or "filings",
                }
            )
        if not reports:
            logger.warning("no annual reports listed for %s (%s)", sym, mkt)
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
            raw, kind = download_filing(pdf_url)
            if raw:
                content_hash = hashlib.sha256(raw).hexdigest()
                ext = "pdf" if kind == "pdf" else "html" if kind == "html" else "bin"
                key = f"annual/{sym.replace('.', '_')}/{content_hash[:16]}.{ext}"
                try:
                    storage_uri = store.put_bytes(key, raw)
                except Exception as exc:  # noqa: BLE001
                    logger.warning("object put failed: %s", exc)
                    storage_uri = None
                try:
                    if kind == "pdf":
                        pages = extract_pdf_pages(raw)
                    else:
                        pages = extract_html_chunks(raw)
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
                    logger.warning("filing extract failed: %s", exc)
                    extract_status = "failed"
            else:
                extract_status = "failed"
        else:
            extract_status = "failed"

        existing = await _existing_document(session, sym, content_hash=content_hash, source_uri=source_uri)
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
            existing.content_hash = content_hash or existing.content_hash
            existing.title = title[:500] or existing.title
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
