"""Annual-report listing with failover: cninfo (AkShare) → Eastmoney notices → direct cninfo POST."""

from __future__ import annotations

import logging
import re
from datetime import date, timedelta
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx

from app.ingest.provider import normalize_symbol

logger = logging.getLogger(__name__)

CNINFO_QUERY = "http://www.cninfo.com.cn/new/hisAnnouncement/query"
EM_NOTICE_API = (
    "https://np-cnotice-stock.eastmoney.com/api/content/ann"
    "?art_code={art_code}&client_source=web&page_index=1"
)


def _market_plate(symbol: str) -> tuple[str, str]:
    sym = normalize_symbol(symbol)
    code = sym.split(".")[0]
    if sym.endswith(".SZ"):
        return code, "szse"
    if sym.endswith(".BJ"):
        return code, "bj"
    return code, "sse"


def _is_full_annual_title(title: str) -> bool:
    t = title or ""
    if "摘要" in t or "英文" in t:
        return False
    if any(x in t for x in ("半年度", "一季", "三季", "季度")):
        return False
    return ("年度报告" in t) or ("年报" in t and "半年" not in t)


def _cninfo_pdf_from_detail(detail_url: str) -> str | None:
    """Map cninfo detail page → static PDF (finalpage/{date}/{id}.PDF)."""
    if not detail_url:
        return None
    if detail_url.lower().endswith(".pdf"):
        return detail_url
    qs = parse_qs(urlparse(detail_url).query)
    ann_id = (qs.get("announcementId") or [None])[0]
    ann_time = (qs.get("announcementTime") or [None])[0]
    if not ann_id or not ann_time:
        m_id = re.search(r"announcementId=(\d+)", detail_url)
        m_tm = re.search(r"announcementTime=([\d-]+)", detail_url)
        ann_id = ann_id or (m_id.group(1) if m_id else None)
        ann_time = ann_time or (m_tm.group(1) if m_tm else None)
    if not ann_id or not ann_time:
        return None
    return f"http://static.cninfo.com.cn/finalpage/{ann_time}/{ann_id}.PDF"


def _eastmoney_pdf_from_notice(detail_url: str, *, timeout: float = 20.0) -> str | None:
    m = re.search(r"(AN\d+)", detail_url or "")
    if not m:
        return None
    art = m.group(1)
    try:
        with httpx.Client(timeout=timeout, follow_redirects=True) as client:
            resp = client.get(
                EM_NOTICE_API.format(art_code=art),
                headers={"User-Agent": "Mozilla/5.0 stock-analyst-research"},
            )
            resp.raise_for_status()
            data = (resp.json() or {}).get("data") or {}
            attaches = data.get("attach_list") or data.get("attach_list_ch") or []
            for att in attaches:
                url = att.get("attach_url") if isinstance(att, dict) else None
                if url and ".pdf" in str(url).lower():
                    return str(url).split("?")[0] if "?" in str(url) else str(url)
                if url:
                    return str(url)
    except Exception as exc:  # noqa: BLE001
        logger.debug("eastmoney pdf resolve failed %s: %s", art, exc)
    return None


def _from_akshare_cninfo(symbol: str, *, limit: int, lookback_days: int = 800) -> list[dict[str, Any]]:
    try:
        import akshare as ak
    except ImportError:
        return []

    code, _plate = _market_plate(symbol)
    end = date.today()
    start = end - timedelta(days=lookback_days)
    try:
        df = ak.stock_zh_a_disclosure_report_cninfo(
            symbol=code,
            market="沪深京",
            keyword="",
            category="年报",
            start_date=start.strftime("%Y%m%d"),
            end_date=end.strftime("%Y%m%d"),
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("akshare cninfo disclosure failed for %s: %s", code, exc)
        return []

    if df is None or getattr(df, "empty", True):
        return []

    title_col = next((c for c in df.columns if "标题" in str(c)), df.columns[0])
    date_col = next((c for c in df.columns if "时间" in str(c) or "日期" in str(c)), None)
    url_col = next((c for c in df.columns if "链接" in str(c) or "url" in str(c).lower()), None)

    rows: list[dict[str, Any]] = []
    for _, r in df.iterrows():
        title = str(r[title_col])
        if not _is_full_annual_title(title):
            continue
        detail = str(r[url_col]) if url_col is not None and r.get(url_col) is not None else None
        pdf = _cninfo_pdf_from_detail(detail or "")
        as_of = str(r[date_col])[:10] if date_col is not None else None
        rows.append(
            {
                "doc_type": "annual_report",
                "title": title[:240],
                "as_of": as_of,
                "source_uri": pdf or detail,
                "pdf_url": pdf or detail,
                "detail_url": detail,
                "provider": "akshare_cninfo",
            }
        )
        if len(rows) >= limit:
            break
    return rows


def _from_eastmoney_notices(symbol: str, *, limit: int, lookback_days: int = 800) -> list[dict[str, Any]]:
    try:
        import akshare as ak
    except ImportError:
        return []

    code, _ = _market_plate(symbol)
    end = date.today()
    start = end - timedelta(days=lookback_days)
    try:
        df = ak.stock_individual_notice_report(
            security=code,
            symbol="财务报告",
            begin_date=start.strftime("%Y-%m-%d"),
            end_date=end.strftime("%Y-%m-%d"),
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("eastmoney notices failed for %s: %s", code, exc)
        return []

    if df is None or getattr(df, "empty", True):
        return []

    title_col = next((c for c in df.columns if "标题" in str(c)), df.columns[0])
    type_col = next((c for c in df.columns if "类型" in str(c)), None)
    date_col = next((c for c in df.columns if "日期" in str(c)), None)
    url_col = next((c for c in df.columns if "网址" in str(c) or "链接" in str(c)), None)

    rows: list[dict[str, Any]] = []
    for _, r in df.iterrows():
        title = str(r[title_col])
        ntype = str(r[type_col]) if type_col is not None else ""
        if type_col is not None:
            if ntype != "年度报告全文":
                continue
        elif not _is_full_annual_title(title):
            continue
        detail = str(r[url_col]) if url_col is not None and r.get(url_col) is not None else None
        pdf = _eastmoney_pdf_from_notice(detail or "") if detail else None
        as_of = str(r[date_col])[:10] if date_col is not None else None
        rows.append(
            {
                "doc_type": "annual_report",
                "title": title[:240],
                "as_of": as_of,
                "source_uri": pdf or detail,
                "pdf_url": pdf or detail,
                "detail_url": detail,
                "provider": "eastmoney_notice",
            }
        )
        if len(rows) >= limit:
            break
    return rows


def _from_cninfo_post(symbol: str, *, limit: int, timeout: float = 20.0) -> list[dict[str, Any]]:
    code, plate = _market_plate(symbol)
    column = "szse" if plate == "szse" else "sse"
    data = {
        "stock": f"{code},{code}",
        "tabName": "fulltext",
        "pageSize": 30,
        "pageNum": 1,
        "column": column,
        "category": "category_ndbg_szsh;",
        "seDate": "",
        "searchkey": "",
        "isHLtitle": "true",
    }
    rows: list[dict[str, Any]] = []
    try:
        with httpx.Client(timeout=timeout, follow_redirects=True) as client:
            resp = client.post(
                CNINFO_QUERY,
                data=data,
                headers={
                    "User-Agent": "Mozilla/5.0 stock-analyst-research",
                    "Referer": "http://www.cninfo.com.cn/",
                },
            )
            resp.raise_for_status()
            payload = resp.json()
        anns = payload.get("announcements") or []
        for a in anns:
            title = str(a.get("announcementTitle") or "")
            if not _is_full_annual_title(title):
                continue
            adjunct = a.get("adjunctUrl") or ""
            pdf = f"http://static.cninfo.com.cn/{adjunct}" if adjunct else None
            ann_date = str(a.get("announcementTime") or "")[:10]
            rows.append(
                {
                    "doc_type": "annual_report",
                    "title": title[:240],
                    "as_of": ann_date or None,
                    "source_uri": pdf,
                    "pdf_url": pdf,
                    "provider": "cninfo",
                }
            )
            if len(rows) >= limit:
                break
    except Exception as exc:  # noqa: BLE001
        logger.warning("cninfo annual list failed for %s: %s", symbol, exc)
    return rows


def list_annual_reports(symbol: str, *, limit: int = 3, timeout: float = 20.0) -> list[dict[str, Any]]:
    """Return recent full annual reports with downloadable pdf_url when possible."""
    sym = normalize_symbol(symbol)
    attempts: list[dict[str, Any]] = []

    for name, fn in (
        ("akshare_cninfo", lambda: _from_akshare_cninfo(sym, limit=limit)),
        ("eastmoney_notice", lambda: _from_eastmoney_notices(sym, limit=limit)),
        ("cninfo_post", lambda: _from_cninfo_post(sym, limit=limit, timeout=timeout)),
    ):
        try:
            rows = fn()
        except Exception as exc:  # noqa: BLE001
            attempts.append({"name": name, "ok": False, "error": str(exc)[:160]})
            continue
        if rows:
            # Prefer rows that already have a .pdf URL
            with_pdf = [r for r in rows if r.get("pdf_url") and ".pdf" in str(r["pdf_url"]).lower()]
            chosen = with_pdf or rows
            for r in chosen:
                r["provider_attempts"] = attempts + [{"name": name, "ok": True, "error": None}]
            return chosen[:limit]
        attempts.append({"name": name, "ok": False, "error": "empty"})

    logger.warning("no annual reports found for %s attempts=%s", sym, attempts)
    return []
