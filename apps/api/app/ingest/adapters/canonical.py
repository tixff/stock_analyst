"""Shared helpers for canonical financial / market bundles."""

from __future__ import annotations

from datetime import date
from typing import Any

from app.ingest.fixtures import (
    KNOWN_COMPANIES,
    REQUIRED_FIELDS,
    normalize_symbol,
)
from app.ingest.universe import lookup_symbol


def to_float(v: Any) -> float | None:
    if v is None:
        return None
    try:
        if hasattr(v, "item"):
            try:
                v = v.item()
            except Exception:  # noqa: BLE001
                pass
        f = float(v)
        if f != f:  # NaN
            return None
        return f
    except (TypeError, ValueError):
        return None


def col(row: dict[str, Any], *names: str) -> float | None:
    """Exact column match first, then substring."""
    for n in names:
        if n in row:
            val = to_float(row[n])
            if val is not None:
                return val
    for n in names:
        for k, v in row.items():
            if n in str(k):
                val = to_float(v)
                if val is not None:
                    return val
    return None


def resolve_meta(symbol: str) -> dict[str, Any]:
    sym = normalize_symbol(symbol)
    code = sym.split(".")[0]
    looked = lookup_symbol(sym)
    known = KNOWN_COMPANIES.get(sym)
    if known:
        return {
            "name": known["name"],
            "exchange": known.get("exchange"),
            "industry": known.get("industry"),
            "industry_code": known.get("industry_code"),
            "list_status": known.get("list_status", "L"),
            "is_financial": bool(known.get("is_financial")),
        }
    if looked:
        return {
            "name": looked["name"],
            "exchange": looked.get("exchange"),
            "industry": looked.get("industry"),
            "industry_code": looked.get("industry_code"),
            "list_status": "L",
            "is_financial": False,
        }
    return {
        "name": code,
        "exchange": sym.split(".")[-1] if "." in sym else None,
        "industry": None,
        "industry_code": None,
        "list_status": "L",
        "is_financial": False,
    }


def em_code(symbol: str) -> str:
    """600519.SH → SH600519."""
    sym = normalize_symbol(symbol)
    code, exch = sym.split(".")[0], sym.split(".")[-1]
    return f"{exch}{code}"


def sina_paper_code(symbol: str) -> str:
    """600519.SH → sh600519 (AkShare sina paperCode)."""
    sym = normalize_symbol(symbol)
    code, exch = sym.split(".")[0], sym.split(".")[-1].lower()
    return f"{exch}{code}"


def missing_required(statements: list[dict[str, Any]]) -> list[str]:
    missing: set[str] = set()
    for item in statements:
        for f in REQUIRED_FIELDS:
            if item.get(f) is None:
                missing.add(f)
    return sorted(missing)


def finalize_financial(
    symbol: str,
    statements: list[dict[str, Any]],
    *,
    provider: str,
    sources: list[str],
    min_years: int = 3,
    extra_meta: dict[str, Any] | None = None,
    currency: str | None = None,
) -> dict[str, Any] | None:
    if len(statements) < min_years:
        return None
    statements = sorted(statements, key=lambda s: int(s["fiscal_year"]))
    complete = [s for s in statements if not missing_required([s])]
    if len(complete) >= min_years:
        statements = complete
    statements = statements[-10:]
    if len(statements) < min_years:
        return None
    meta = resolve_meta(symbol)
    if extra_meta:
        meta = {**meta, **{k: v for k, v in extra_meta.items() if v is not None}}
    if currency:
        meta["currency"] = currency
    return {
        "symbol": normalize_symbol(symbol),
        "meta": meta,
        "as_of": date.today().isoformat(),
        "sources": sources,
        "statements": statements,
        "missing_fields": missing_required(statements),
        "provider": provider,
        "currency": currency or meta.get("currency"),
    }


def _sane_pe(close: float | None, eps: float | None) -> float | None:
    """Reject mix-ups like 20-F ordinary-share EPS vs ADR price."""
    if close is None or eps is None or eps <= 0 or close <= 0:
        return None
    pe = close / eps
    if pe < 1 or pe > 80:
        return None
    return pe


def enrich_market_from_financials(market: dict[str, Any], bundle: dict[str, Any]) -> None:
    """Fill EPS / PE from annual statements when the quote feed has no valuation fields."""
    stmts = bundle.get("statements") or []
    close = market.get("close")
    try:
        close_f = float(close) if close is not None else None
    except (TypeError, ValueError):
        close_f = None
    if market.get("eps") is None:
        for st in reversed(stmts):
            if not st.get("eps"):
                continue
            try:
                cand = float(st["eps"])
            except (TypeError, ValueError):
                continue
            if close_f is None or _sane_pe(close_f, cand) is not None:
                market["eps"] = cand
            break
    eps = market.get("eps")
    try:
        eps_f = float(eps) if eps is not None else None
    except (TypeError, ValueError):
        eps_f = None
    if market.get("pe_ttm") is None:
        pe = _sane_pe(close_f, eps_f)
        if pe is not None:
            market["pe_ttm"] = pe
    if market.get("pe_ttm") is None:
        _fill_pe_from_earnings(market, stmts, close_f)
    derived = _pe_history_from_prices(market.get("price_history") or [], stmts)
    quote_pe = market.get("pe_ttm")
    if derived and _derived_pe_aligns(derived, quote_pe):
        if len(derived) > len(market.get("pe_history") or []):
            market["pe_history"] = derived
    ttm_eps = None
    try:
        ttm_eps = float(market["eps"]) if market.get("eps") is not None else None
    except (TypeError, ValueError):
        ttm_eps = None
    if ttm_eps is None and close_f and market.get("pe_ttm"):
        try:
            pe_now = float(market["pe_ttm"])
            if pe_now > 0:
                ttm_eps = close_f / pe_now
        except (TypeError, ValueError):
            ttm_eps = None
    ttm_hist = _pe_history_from_ttm_eps(market.get("price_history") or [], ttm_eps)
    if ttm_hist and len(ttm_hist) > len(market.get("pe_history") or []):
        market["pe_history"] = ttm_hist
    if not market.get("pe_history") and market.get("pe_ttm") is not None:
        market["pe_history"] = [
            {"date": market.get("as_of") or date.today().isoformat(), "value": market["pe_ttm"]}
        ]
    miss = list(market.get("missing_fields") or [])
    if market.get("pe_ttm") is not None:
        miss = [m for m in miss if m != "pe_ttm"]
    if len(market.get("pe_history") or []) >= 3:
        miss = [m for m in miss if m != "pe_history"]
    elif "pe_history" not in miss:
        miss.append("pe_history")
    if market.get("close") is not None:
        miss = [m for m in miss if m != "close"]
    market["missing_fields"] = miss


def _fill_pe_from_earnings(market: dict[str, Any], stmts: list[dict[str, Any]], close_f: float | None) -> None:
    """PE = price / (net income / listed shares) when quote PE is missing."""
    shares = None
    for key in ("total_shares", "shares"):
        try:
            if market.get(key) is not None:
                shares = float(market[key])
                break
        except (TypeError, ValueError):
            continue
    ni = None
    for st in reversed(stmts):
        if st.get("net_profit_parent") is None:
            continue
        try:
            ni = float(st["net_profit_parent"])
        except (TypeError, ValueError):
            continue
        if ni:
            break
    if not close_f or not shares or shares <= 0 or not ni or ni <= 0:
        return
    eps = ni / shares
    pe = _sane_pe(close_f, eps)
    if pe is None:
        return
    market["pe_ttm"] = pe
    if market.get("eps") is None:
        market["eps"] = eps


def _derived_pe_aligns(derived: list[dict[str, Any]], quote_pe: Any) -> bool:
    if not derived:
        return False
    if quote_pe is None:
        return True
    try:
        q = float(quote_pe)
        last = float(derived[-1]["value"])
    except (TypeError, ValueError, KeyError):
        return False
    if q <= 0 or last <= 0:
        return False
    ratio = max(q, last) / min(q, last)
    return ratio <= 1.6


def _year_end_close(bars: list[dict[str, Any]], year: int) -> float | None:
    last: float | None = None
    prefix = str(year)
    for bar in bars:
        d = str(bar.get("date") or "")
        if d.startswith(prefix):
            try:
                last = float(bar["close"])
            except (TypeError, ValueError, KeyError):
                continue
    return last


def _pe_history_from_prices(
    bars: list[dict[str, Any]],
    statements: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Year-end close / that year's EPS — labeled derived, not a vendor PE series."""
    out: list[dict[str, Any]] = []
    for st in statements:
        try:
            year = int(st["fiscal_year"])
            eps = float(st["eps"]) if st.get("eps") is not None else None
        except (TypeError, ValueError, KeyError):
            continue
        if eps is None or eps <= 0:
            continue
        close = _year_end_close(bars, year)
        pe = _sane_pe(close, eps)
        if pe is None:
            continue
        out.append({"date": f"{year}-12-31", "value": pe, "source": "price_over_annual_eps"})
    return out


def _pe_history_from_ttm_eps(bars: list[dict[str, Any]], eps: float | None) -> list[dict[str, Any]]:
    """Month-end close / current TTM EPS — labeled derived."""
    if eps is None or eps <= 0:
        return []
    monthly: dict[str, tuple[str, float]] = {}
    for bar in bars:
        d = str(bar.get("date") or "")[:10]
        close = to_float(bar.get("close"))
        if len(d) < 10 or close is None:
            continue
        pe = _sane_pe(close, eps)
        if pe is None:
            continue
        monthly[d[:7]] = (d, pe)
    return [{"date": d, "value": pe, "source": "price_over_ttm_eps"} for d, pe in (monthly[k] for k in sorted(monthly))]


def empty_market_shell(*, missing: list[str] | None = None) -> dict[str, Any]:
    miss = missing or ["close", "pe_ttm", "pb", "pe_history", "pb_history"]
    return {
        "as_of": date.today().isoformat(),
        "close": None,
        "pe_ttm": None,
        "pb": None,
        "eps": None,
        "bps": None,
        "market_cap": None,
        "total_shares": None,
        "pe_history": [],
        "pb_history": [],
        "price_history": [],
        "provider": None,
        "sources": [],
        "missing_fields": miss,
    }


def parse_chain(raw: str) -> list[str]:
    return [p.strip() for p in (raw or "").split(",") if p.strip()]
