"""SEC EDGAR companyfacts → canonical annual statements (US, no API key)."""

from __future__ import annotations

import json
import logging
import threading
from pathlib import Path
from typing import Any

import httpx

from app.config import get_settings
from app.ingest.adapters.canonical import finalize_financial
from app.ingest.fixtures import normalize_symbol
from app.ingest.tickers import yahoo_ticker

logger = logging.getLogger(__name__)

_CACHE_PATH = Path(__file__).resolve().parent.parent / "data" / "us_cik_map.json"
_LOCK = threading.Lock()
_CIK_MAP: dict[str, int] | None = None

# Popular tickers so lookup works even if company_tickers.json is 403.
SEED_CIK: dict[str, int] = {
    "AAPL": 320193,
    "MSFT": 789019,
    "GOOGL": 1652044,
    "GOOG": 1652044,
    "AMZN": 1018724,
    "NVDA": 1045810,
    "META": 1326801,
    "TSLA": 1318605,
    "BRK-B": 1067983,
    "JPM": 19617,
    "V": 1403161,
    "UNH": 731766,
    "JNJ": 200406,
    "WMT": 104169,
    "PG": 80424,
    "MA": 1141391,
    "XOM": 34088,
    "AVGO": 1730168,
    "ORCL": 1341439,
    "NFLX": 1065280,
    "AMD": 2488,
    "INTC": 50863,
    "CSCO": 858877,
    "COST": 909832,
    "ADBE": 796343,
    "HPQ": 47217,
    "DELL": 1571996,
    "NTES": 1110646,
    "JD": 1543151,
    "BIDU": 1329099,
    "BILI": 1723690,
}

REVENUE_TAGS = (
    "RevenueFromContractWithCustomerExcludingAssessedTax",
    "Revenues",
    "SalesRevenueNet",
    "RevenueFromContractWithCustomerIncludingAssessedTax",
)
OPEX_COST_TAGS = ("CostOfGoodsAndServicesSold", "CostOfRevenue", "CostOfGoodsSold")
OP_PROFIT_TAGS = ("OperatingIncomeLoss",)
# Prefer parent NI; ProfitLoss includes NCI but is what many ADRs tag after ~2017.
NI_TAGS = (
    "NetIncomeLoss",
    "NetIncomeLossAvailableToCommonStockholdersBasic",
    "ProfitLoss",
)
OCF_TAGS = ("NetCashProvidedByUsedInOperatingActivities",)
CAPEX_TAGS = ("PaymentsToAcquirePropertyPlantAndEquipment",)
ASSETS_TAGS = ("Assets",)
LIAB_TAGS = ("Liabilities",)
EQUITY_TAGS = ("StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest")
CASH_TAGS = ("CashAndCashEquivalentsAtCarryingValue", "Cash")
CA_TAGS = ("AssetsCurrent",)
CL_TAGS = ("LiabilitiesCurrent",)
EPS_TAGS = ("EarningsPerShareDiluted", "EarningsPerShareBasic")


def _headers() -> dict[str, str]:
    settings = get_settings()
    ua = getattr(settings, "sec_user_agent", None) or "StockAnalyst/0.11 (local; research@example.com)"
    return {
        "User-Agent": ua,
        "Accept": "application/json,text/plain,*/*",
        "Accept-Encoding": "gzip, deflate",
    }


def _get_json(url: str, timeout: float = 30.0) -> dict[str, Any] | list[Any] | None:
    try:
        with httpx.Client(timeout=timeout, follow_redirects=True, headers=_headers()) as client:
            resp = client.get(url)
            resp.raise_for_status()
            return resp.json()
    except Exception as exc:  # noqa: BLE001
        logger.warning("SEC GET failed %s: %s", url, exc)
        return None


def _load_cik_disk() -> dict[str, int]:
    if not _CACHE_PATH.exists():
        return {}
    try:
        raw = json.loads(_CACHE_PATH.read_text(encoding="utf-8"))
        return {str(k).upper(): int(v) for k, v in raw.items()}
    except Exception:  # noqa: BLE001
        return {}


def _save_cik_disk(mapping: dict[str, int]) -> None:
    try:
        _CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        _CACHE_PATH.write_text(json.dumps(mapping, indent=0), encoding="utf-8")
    except Exception as exc:  # noqa: BLE001
        logger.debug("cik map save failed: %s", exc)


def _refresh_cik_map() -> dict[str, int]:
    mapping = dict(SEED_CIK)
    mapping.update(_load_cik_disk())
    data = _get_json("https://www.sec.gov/files/company_tickers.json")
    if isinstance(data, dict):
        for row in data.values():
            if not isinstance(row, dict):
                continue
            ticker = str(row.get("ticker") or "").upper()
            cik = row.get("cik_str")
            if ticker and cik is not None:
                mapping[ticker] = int(cik)
        _save_cik_disk(mapping)
    return mapping


def ticker_to_cik(ticker: str) -> int | None:
    global _CIK_MAP
    t = ticker.upper()
    with _LOCK:
        if _CIK_MAP is None:
            _CIK_MAP = _refresh_cik_map()
        if t in _CIK_MAP:
            return _CIK_MAP[t]
        # one more live refresh if miss
        _CIK_MAP = _refresh_cik_map()
        return _CIK_MAP.get(t)


def cik_padded(cik: int) -> str:
    return f"{int(cik):010d}"


def _period_year(row: dict[str, Any]) -> int | None:
    """Fiscal period year: period end, not the filing's `fy` (comparatives share fy)."""
    end = str(row.get("end") or "")
    if len(end) >= 4 and end[:4].isdigit():
        return int(end[:4])
    fy = row.get("fy")
    if fy is None:
        return None
    try:
        return int(fy)
    except (TypeError, ValueError):
        return None


def _fy_usd(concept: dict[str, Any] | None) -> dict[int, float]:
    """Annual USD (or USD/*) series keyed by period-end year; latest filing wins."""
    if not concept:
        return {}
    units = concept.get("units") or {}
    rows = units.get("USD")
    if not rows:
        for key, val in units.items():
            if "USD" in str(key).upper():
                rows = val
                break
    if not rows:
        return {}
    best: dict[int, tuple[str, float]] = {}
    for r in rows:
        if not isinstance(r, dict):
            continue
        fp = str(r.get("fp") or "")
        if fp and fp != "FY":
            continue
        form = str(r.get("form") or "")
        if form.endswith("Q") or form in {"10-Q", "10-Q/A"}:
            continue
        year = _period_year(r)
        if year is None:
            continue
        try:
            val = float(r["val"])
        except (TypeError, ValueError, KeyError):
            continue
        filed = str(r.get("filed") or "")
        prev = best.get(year)
        if prev is None or filed >= prev[0]:
            best[year] = (filed, val)
    return {year: pair[1] for year, pair in best.items()}


def _first_series(gaap: dict[str, Any], tags: tuple[str, ...]) -> dict[int, float]:
    """Merge tags in order: earlier tags win, later tags fill missing years."""
    out: dict[int, float] = {}
    for tag in tags:
        series = _fy_usd(gaap.get(tag))
        for year, val in series.items():
            out.setdefault(year, val)
    return out


def statements_from_companyfacts(facts: dict[str, Any]) -> list[dict[str, Any]]:
    gaap = (facts.get("facts") or {}).get("us-gaap") or {}
    ifrs = (facts.get("facts") or {}).get("ifrs-full") or {}
    book = gaap or ifrs
    rev = _first_series(book, REVENUE_TAGS)
    cost = _first_series(book, OPEX_COST_TAGS)
    op = _first_series(book, OP_PROFIT_TAGS)
    ni = _first_series(book, NI_TAGS)
    ocf = _first_series(book, OCF_TAGS)
    capex = _first_series(book, CAPEX_TAGS)
    assets = _first_series(book, ASSETS_TAGS)
    liab = _first_series(book, LIAB_TAGS)
    eq = _first_series(book, EQUITY_TAGS)
    cash = _first_series(book, CASH_TAGS)
    ca = _first_series(book, CA_TAGS)
    cl = _first_series(book, CL_TAGS)
    eps = _first_series(book, EPS_TAGS)
    years = sorted(set(rev) | set(ni) | set(assets) | set(eq))
    out: list[dict[str, Any]] = []
    for y in years:
        out.append(
            {
                "fiscal_year": y,
                "revenue": rev.get(y),
                "operating_cost": cost.get(y),
                "operating_profit": op.get(y),
                "net_profit_parent": ni.get(y),
                "ocf": ocf.get(y),
                "capex": abs(capex[y]) if y in capex and capex[y] is not None else None,
                "total_assets": assets.get(y),
                "total_liabilities": liab.get(y),
                "equity_parent": eq.get(y),
                "cash": cash.get(y),
                "current_assets": ca.get(y),
                "current_liabilities": cl.get(y),
                "interest_bearing_debt": None,
                "short_term_debt": None,
                "depreciation": None,
                "eps": eps.get(y),
            }
        )
    return out


def fetch_sec_financial(symbol: str) -> dict[str, Any] | None:
    sym = normalize_symbol(symbol)
    if not sym.endswith(".US"):
        return None
    ticker = yahoo_ticker(sym)
    cik = ticker_to_cik(ticker)
    if cik is None:
        logger.warning("no CIK for %s", ticker)
        return None
    facts = _get_json(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik_padded(cik)}.json")
    if not isinstance(facts, dict):
        return None
    stmts = statements_from_companyfacts(facts)
    name = facts.get("entityName")
    return finalize_financial(
        sym,
        stmts,
        provider="sec_edgar",
        sources=["sec_companyfacts"],
        extra_meta={"name": name, "exchange": "US", "market": "US"},
        currency="USD",
    )


def list_sec_annual_reports(symbol: str, limit: int = 1) -> list[dict[str, Any]]:
    """Latest 10-K PDF URLs from submissions API."""
    sym = normalize_symbol(symbol)
    ticker = yahoo_ticker(sym)
    cik = ticker_to_cik(ticker)
    if cik is None:
        return []
    data = _get_json(f"https://data.sec.gov/submissions/CIK{cik_padded(cik)}.json")
    if not isinstance(data, dict):
        return []
    recent = (data.get("filings") or {}).get("recent") or {}
    forms = recent.get("form") or []
    accessions = recent.get("accessionNumber") or []
    docs = recent.get("primaryDocument") or []
    dates = recent.get("filingDate") or []
    out: list[dict[str, Any]] = []
    cik_nolead = str(int(cik))
    for form, acc, doc, filed in zip(forms, accessions, docs, dates):
        if str(form) not in ("10-K", "10-K/A", "20-F"):
            continue
        acc_nodash = str(acc).replace("-", "")
        pdf_url = f"https://www.sec.gov/Archives/edgar/data/{cik_nolead}/{acc_nodash}/{doc}"
        out.append(
            {
                "title": f"{form} {filed}",
                "as_of": str(filed)[:10],
                "pdf_url": pdf_url,
                "source_uri": pdf_url,
                "provider": "sec_edgar",
            }
        )
        if len(out) >= limit:
            break
    return out
