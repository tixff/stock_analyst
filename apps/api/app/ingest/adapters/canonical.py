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


def enrich_market_from_financials(market: dict[str, Any], bundle: dict[str, Any]) -> None:
    """Fill EPS / PE from annual statements when the quote feed has no valuation fields."""
    stmts = bundle.get("statements") or []
    if market.get("eps") is None:
        for st in reversed(stmts):
            if st.get("eps"):
                market["eps"] = st["eps"]
                break
    close = market.get("close")
    eps = market.get("eps")
    try:
        eps_f = float(eps) if eps is not None else None
        close_f = float(close) if close is not None else None
    except (TypeError, ValueError):
        eps_f = close_f = None
    if market.get("pe_ttm") is None and close_f and eps_f and eps_f > 0:
        market["pe_ttm"] = close_f / eps_f
        if not market.get("pe_history"):
            market["pe_history"] = [
                {"date": market.get("as_of") or date.today().isoformat(), "value": market["pe_ttm"]}
            ]
    miss = list(market.get("missing_fields") or [])
    if market.get("pe_ttm") is not None:
        miss = [m for m in miss if m not in ("pe_ttm", "pe_history")]
    if market.get("close") is not None:
        miss = [m for m in miss if m != "close"]
    market["missing_fields"] = miss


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
        "provider": None,
        "sources": [],
        "missing_fields": miss,
    }


def parse_chain(raw: str) -> list[str]:
    return [p.strip() for p in (raw or "").split(",") if p.strip()]
