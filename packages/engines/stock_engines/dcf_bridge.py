"""Working-capital / D&A helpers for FCFF bridge (V2.1)."""

from __future__ import annotations

from typing import Any


def _f(st: dict[str, Any] | None, *keys: str) -> float | None:
    if not st:
        return None
    for k in keys:
        v = st.get(k)
        if v is not None:
            try:
                return float(v)
            except (TypeError, ValueError):
                continue
    return None


def operating_nwc(statement: dict[str, Any] | None) -> float | None:
    """(CA − cash) − (CL − short-term interest-bearing debt)."""
    ca = _f(statement, "current_assets")
    cl = _f(statement, "current_liabilities")
    if ca is None or cl is None:
        return None
    cash = _f(statement, "cash") or 0.0
    std = _f(statement, "short_term_debt", "short_borrowings") or 0.0
    return (ca - cash) - (cl - std)


def simple_nwc(statement: dict[str, Any] | None) -> float | None:
    ca = _f(statement, "current_assets")
    cl = _f(statement, "current_liabilities")
    if ca is None or cl is None:
        return None
    return ca - cl


def compute_delta_nwc(
    prev: dict[str, Any] | None,
    curr: dict[str, Any] | None,
) -> tuple[float | None, str]:
    """Return (delta_nwc, source_tag)."""
    a0, a1 = operating_nwc(prev), operating_nwc(curr)
    if a0 is not None and a1 is not None:
        return a1 - a0, "operating_nwc"
    b0, b1 = simple_nwc(prev), simple_nwc(curr)
    if b0 is not None and b1 is not None:
        return b1 - b0, "ca_minus_cl"
    return None, "missing"


def calibrate_reinvestment(
    *,
    revenue: float | None,
    prev_revenue: float | None,
    capex: float | None,
    depreciation: float | None,
    delta_nwc: float | None,
) -> dict[str, float | None]:
    """Derive intensity ratios from last reported year (absolute values)."""
    out: dict[str, float | None] = {
        "capex_to_sales": None,
        "da_to_sales": None,
        "nwc_to_sales": None,
    }
    if revenue and revenue > 0:
        if capex is not None:
            out["capex_to_sales"] = abs(float(capex)) / revenue
        if depreciation is not None:
            out["da_to_sales"] = abs(float(depreciation)) / revenue
        if delta_nwc is not None and prev_revenue is not None:
            drev = revenue - prev_revenue
            if abs(drev) > 1e-6:
                out["nwc_to_sales"] = float(delta_nwc) / drev
            else:
                out["nwc_to_sales"] = abs(float(delta_nwc)) / revenue
        elif delta_nwc is not None:
            out["nwc_to_sales"] = abs(float(delta_nwc)) / revenue
    return out
