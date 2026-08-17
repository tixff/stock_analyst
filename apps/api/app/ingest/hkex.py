"""Best-effort HKEX annual report listing. No official public API."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from app.ingest.fixtures import normalize_symbol

logger = logging.getLogger(__name__)


def list_hkex_annual_reports(symbol: str, limit: int = 1) -> list[dict[str, Any]]:
    """Try HKEXnews title search; return [] if the unofficial endpoint fails."""
    sym = normalize_symbol(symbol)
    if not sym.endswith(".HK"):
        return []
    code = sym.split(".")[0].lstrip("0") or "0"
    url = "https://www1.hkexnews.hk/search/titleSearchServlet.do"
    try:
        with httpx.Client(timeout=20.0, follow_redirects=True) as client:
            resp = client.post(
                url,
                data={
                    "lang": "EN",
                    "market": "SEHK",
                    "searchType": "0",
                    "documentType": "11000",
                    "t1code": "40000",
                    "stockId": code,
                    "fromDate": "20180101",
                    "toDate": "20991231",
                    "title": "",
                },
                headers={"User-Agent": "Mozilla/5.0 stock-analyst-research", "Referer": "https://www1.hkexnews.hk/"},
            )
            if resp.status_code != 200:
                return []
            payload = resp.json()
    except Exception as exc:  # noqa: BLE001
        logger.info("HKEX list failed for %s: %s", sym, exc)
        return []

    rows = payload if isinstance(payload, list) else payload.get("result") or payload.get("fileInfoLst") or []
    out: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        title = str(row.get("title") or row.get("TITLE") or "")
        lower = title.lower()
        if "annual" not in lower and "年报" not in title and "年報" not in title:
            continue
        href = row.get("webPath") or row.get("FILE_LINK") or row.get("fileLink")
        if not href:
            continue
        if str(href).startswith("/"):
            href = "https://www1.hkexnews.hk" + href
        out.append(
            {
                "title": title[:500] or "Annual Report",
                "as_of": str(row.get("date") or row.get("DATE_TIME") or "")[:10] or None,
                "pdf_url": href,
                "source_uri": href,
                "provider": "hkex",
            }
        )
        if len(out) >= limit:
            break
    return out
