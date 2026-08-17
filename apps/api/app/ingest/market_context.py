"""Market context ingest: China 10Y yield proxy + CSI300 PE history.

Tries AkShare when available; falls back to fixture under fixture flags.
Never invents numbers silently when fixture fallback is disabled.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timezone
from typing import Any

import httpx

logger = logging.getLogger(__name__)

# Stylized but ordered series for offline / golden tests (not live market).
FIXTURE_BOND_YIELDS: list[dict[str, Any]] = [
    {"date": f"2024-{m:02d}-15", "value": v}
    for m, v in enumerate(
        [0.022, 0.0225, 0.023, 0.0235, 0.024, 0.0242, 0.0245, 0.0248, 0.025, 0.0252, 0.0255, 0.026],
        start=1,
    )
]

# Rising PE path into elevated percentile territory for red/yellow tests when using tail
FIXTURE_INDEX_PE: list[dict[str, Any]] = [
    {"date": f"2020-{((i % 12) + 1):02d}-01", "value": v}
    for i, v in enumerate(
        [
            10.5,
            11.0,
            11.2,
            11.5,
            12.0,
            12.5,
            13.0,
            12.8,
            12.2,
            11.8,
            11.5,
            11.2,
            11.0,
            11.5,
            12.0,
            12.5,
            13.0,
            13.5,
            14.0,
            14.5,
            15.0,
            15.5,
            16.0,
            16.5,
        ]
    )
]


def fixture_market_context_bundle(*, elevated: bool = False) -> dict[str, Any]:
    pe_hist = list(FIXTURE_INDEX_PE)
    bond = list(FIXTURE_BOND_YIELDS)
    if elevated:
        # push current to top of history → high percentile + rising rates
        pe_hist = pe_hist + [{"date": "2025-06-01", "value": 18.0}]
        bond = bond + [{"date": "2025-06-15", "value": 0.028}]
    else:
        # mid-range PE (not top of history) + flat-ish late rates → avoid permanent red in demos
        pe_hist = pe_hist[:-3] + [
            {"date": "2024-10-01", "value": 12.8},
            {"date": "2024-11-01", "value": 12.5},
            {"date": "2024-12-01", "value": 12.6},
        ]
        bond = bond[:-3] + [
            {"date": "2024-10-15", "value": 0.0245},
            {"date": "2024-11-15", "value": 0.0244},
            {"date": "2024-12-15", "value": 0.0245},
        ]
    return {
        "as_of": date.today().isoformat(),
        "bond_yield_10y": bond[-1]["value"],
        "bond_yield_history": bond,
        "index_code": "000300",
        "index_name": "沪深300",
        "index_pe_ttm": pe_hist[-1]["value"],
        "index_pe_history": pe_hist,
        "industry_pe_percentile": None,
        "provider": "fixture_market_context",
        "sources": ["fixture"],
    }


def _fetch_akshare_market_context() -> dict[str, Any] | None:
    try:
        import akshare as ak
    except ImportError:
        logger.info("akshare not installed; skip live market context")
        return None

    bond_hist: list[dict[str, Any]] = []
    pe_hist: list[dict[str, Any]] = []
    bond_yield: float | None = None
    index_pe: float | None = None

    # China bond yields — API names vary across akshare versions
    for fn_name in ("bond_china_yield", "bond_zh_us_rate"):
        fn = getattr(ak, fn_name, None)
        if fn is None:
            continue
        try:
            df = fn()
            if df is None or getattr(df, "empty", True):
                continue
            # Heuristic: find a 10Y / 十年 column and last rows
            cols = list(df.columns)
            y_col = None
            for c in cols:
                cs = str(c)
                if "10" in cs and ("年" in cs or "Y" in cs.upper() or "yield" in cs.lower()):
                    y_col = c
                    break
            if y_col is None:
                # often numeric columns after date
                for c in cols[1:]:
                    if str(df[c].dtype).startswith(("float", "int")):
                        y_col = c
                        break
            date_col = cols[0]
            tail = df.tail(36)
            for _, row in tail.iterrows():
                try:
                    val = float(row[y_col])
                except (TypeError, ValueError, KeyError):
                    continue
                # akshare sometimes returns percent points (2.5) not ratio
                if val > 1.0:
                    val = val / 100.0
                bond_hist.append({"date": str(row[date_col]), "value": val})
            if bond_hist:
                bond_yield = bond_hist[-1]["value"]
                break
        except Exception as exc:  # noqa: BLE001
            logger.warning("akshare %s failed: %s", fn_name, exc)

    for fn_name in ("stock_index_pe_lg", "stock_zh_index_value_csindex"):
        fn = getattr(ak, fn_name, None)
        if fn is None:
            continue
        try:
            # lg: often symbol-based; csindex: index code
            try:
                df = fn(symbol="sh000300")
            except TypeError:
                try:
                    df = fn(symbol="000300")
                except TypeError:
                    df = fn()
            if df is None or getattr(df, "empty", True):
                continue
            cols = list(df.columns)
            pe_col = None
            for c in cols:
                cs = str(c).lower()
                if "pe" in cs or "市盈" in str(c):
                    pe_col = c
                    break
            if pe_col is None:
                continue
            date_col = cols[0]
            tail = df.tail(60)
            for _, row in tail.iterrows():
                try:
                    val = float(row[pe_col])
                except (TypeError, ValueError, KeyError):
                    continue
                if val <= 0:
                    continue
                pe_hist.append({"date": str(row[date_col]), "value": val})
            if pe_hist:
                index_pe = pe_hist[-1]["value"]
                break
        except Exception as exc:  # noqa: BLE001
            logger.warning("akshare %s failed: %s", fn_name, exc)

    if bond_yield is None and index_pe is None:
        return None

    return {
        "as_of": date.today().isoformat(),
        "bond_yield_10y": bond_yield,
        "bond_yield_history": bond_hist,
        "index_code": "000300",
        "index_name": "沪深300",
        "index_pe_ttm": index_pe,
        "index_pe_history": pe_hist,
        "industry_pe_percentile": None,
        "provider": "akshare_market_context",
        "sources": ["akshare"],
    }


def _chart_monthly_closes(ysym: str, *, range_: str = "2y") -> list[dict[str, Any]]:
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ysym}"
    try:
        with httpx.Client(timeout=20.0, follow_redirects=True) as client:
            resp = client.get(
                url,
                params={"range": range_, "interval": "1mo"},
                headers={"User-Agent": "Mozilla/5.0 stock-analyst-research"},
            )
            resp.raise_for_status()
            payload = resp.json()
    except Exception as exc:  # noqa: BLE001
        logger.debug("yahoo chart history %s: %s", ysym, exc)
        return []
    result = ((payload.get("chart") or {}).get("result") or [None])[0]
    if not result:
        return []
    ts = result.get("timestamp") or []
    closes = (((result.get("indicators") or {}).get("quote") or [{}])[0]).get("close") or []
    out: list[dict[str, Any]] = []
    for t, c in zip(ts, closes):
        if c is None:
            continue
        try:
            ds = datetime.fromtimestamp(int(t), tz=timezone.utc).date().isoformat()
            out.append({"date": ds, "value": float(c)})
        except (TypeError, ValueError, OSError):
            continue
    return out


def _fetch_fred_dgs10() -> list[dict[str, Any]]:
    """US 10Y Treasury (percent) from FRED public CSV — no API key."""
    url = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10"
    try:
        with httpx.Client(timeout=20.0, follow_redirects=True) as client:
            resp = client.get(url, headers={"User-Agent": "Mozilla/5.0 stock-analyst-research"})
            resp.raise_for_status()
            text = resp.text
    except Exception as exc:  # noqa: BLE001
        logger.debug("FRED DGS10 fetch failed: %s", exc)
        return []
    return parse_fred_dgs10_csv(text)


def parse_fred_dgs10_csv(text: str) -> list[dict[str, Any]]:
    """Monthly last observation, yield as a ratio (4.25 → 0.0425)."""
    daily: list[tuple[str, float]] = []
    for line in text.splitlines()[1:]:
        parts = line.split(",")
        if len(parts) < 2:
            continue
        ds, raw = parts[0].strip(), parts[1].strip()
        if not ds or raw in {".", ""}:
            continue
        try:
            val = float(raw)
        except ValueError:
            continue
        if val > 1.0:
            val = val / 100.0
        daily.append((ds[:10], val))
    monthly: dict[str, tuple[str, float]] = {}
    for ds, val in daily:
        monthly[ds[:7]] = (ds, val)
    return [{"date": ds, "value": val} for ds, val in (monthly[k] for k in sorted(monthly))][-36:]


def _fetch_yahoo_market_context(market: str) -> dict[str, Any] | None:
    if market == "US":
        bond_sym, idx_code, idx_name = "^TNX", "SPX", "S&P 500"
    elif market == "HK":
        bond_sym, idx_code, idx_name = "^TNX", "HSI", "恒生指数"
    else:
        return None
    raw = _chart_monthly_closes(bond_sym)
    bond_hist: list[dict[str, Any]] = []
    for row in raw[-24:]:
        val = row["value"]
        if val > 1:
            val = val / 100.0
        bond_hist.append({"date": row["date"], "value": val})
    if not bond_hist:
        bond_hist = _fetch_fred_dgs10()[-24:]
        provider = "fred_dgs10"
        sources = ["fred"]
    else:
        provider = "yahoo_chart_market_context"
        sources = ["yahoo_chart"]
    bond_yield = bond_hist[-1]["value"] if bond_hist else None
    if bond_yield is None:
        return None
    etf = "SPY" if market == "US" else "2800.HK"
    index_pe, pe_hist = _index_pe_from_etf(etf)
    return {
        "as_of": date.today().isoformat(),
        "bond_yield_10y": bond_yield,
        "bond_yield_history": bond_hist,
        "index_code": idx_code,
        "index_name": idx_name,
        "index_pe_ttm": index_pe,
        "index_pe_history": pe_hist,
        "industry_pe_percentile": None,
        "provider": provider,
        "sources": sources + (["yahoo_etf_pe"] if index_pe is not None else []),
    }


def _index_pe_from_etf(ysym: str) -> tuple[float | None, list[dict[str, Any]]]:
    """ETF trailing PE + month-end price / TTM EPS as a PE path (not a vendor series)."""
    try:
        from app.ingest.adapters.yfinance_mkt import _quote_stats
    except Exception:  # noqa: BLE001
        return None, []
    try:
        stats = _quote_stats(ysym)
    except Exception as exc:  # noqa: BLE001
        logger.debug("index etf stats %s: %s", ysym, exc)
        return None, []
    pe = stats.get("pe")
    eps = stats.get("eps")
    monthly = _chart_monthly_closes(ysym, range_="5y")
    hist: list[dict[str, Any]] = []
    if eps:
        try:
            eps_f = float(eps)
        except (TypeError, ValueError):
            eps_f = None
        if eps_f and eps_f > 0:
            for row in monthly:
                try:
                    val = float(row["value"]) / eps_f
                except (TypeError, ValueError, KeyError, ZeroDivisionError):
                    continue
                if 1 <= val <= 80:
                    hist.append({"date": row["date"], "value": val})
    if pe is None and hist:
        pe = hist[-1]["value"]
    return pe, hist[-36:]


def load_market_context_bundle(
    *,
    use_fixture: bool = False,
    allow_fixture_fallback: bool = False,
    elevated_fixture: bool = False,
    market: str = "A",
) -> dict[str, Any]:
    """Return raw market context fields for MarketContextEngine."""
    if use_fixture:
        bundle = fixture_market_context_bundle(elevated=elevated_fixture)
        if market == "US":
            bundle["index_code"] = "SPX"
            bundle["index_name"] = "S&P 500"
        elif market == "HK":
            bundle["index_code"] = "HSI"
            bundle["index_name"] = "恒生指数"
        return bundle

    if market in ("US", "HK"):
        live = _fetch_yahoo_market_context(market)
        if live is not None:
            return live
        if allow_fixture_fallback:
            logger.warning("market context live fetch failed; using fixture fallback")
            bundle = fixture_market_context_bundle(elevated=elevated_fixture)
            bundle["provider"] = "fixture_fallback"
            bundle["index_code"] = "SPX" if market == "US" else "HSI"
            bundle["index_name"] = "S&P 500" if market == "US" else "恒生指数"
            return bundle
        return {
            "as_of": date.today().isoformat(),
            "bond_yield_10y": None,
            "bond_yield_history": [],
            "index_code": "SPX" if market == "US" else "HSI",
            "index_name": "S&P 500" if market == "US" else "恒生指数",
            "index_pe_ttm": None,
            "index_pe_history": [],
            "industry_pe_percentile": None,
            "provider": None,
            "sources": [],
            "insufficient": True,
        }

    live = _fetch_akshare_market_context()
    if live is not None:
        return live

    if allow_fixture_fallback:
        logger.warning("market context live fetch failed; using fixture fallback")
        bundle = fixture_market_context_bundle(elevated=elevated_fixture)
        bundle["provider"] = "fixture_fallback"
        return bundle

    return {
        "as_of": date.today().isoformat(),
        "bond_yield_10y": None,
        "bond_yield_history": [],
        "index_code": "000300",
        "index_name": "沪深300",
        "index_pe_ttm": None,
        "index_pe_history": [],
        "industry_pe_percentile": None,
        "provider": None,
        "sources": [],
        "insufficient": True,
    }
