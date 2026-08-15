"""Load / persist assumption sets for Valuation + DCF."""

from __future__ import annotations

import copy
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import flag_modified
from stock_engines.dcf import DCF_DEFAULT_V1, DcfAssumptionSet, DcfScenarioAssumptions
from stock_engines.valuation import DEFAULT_ASSUMPTION_SET, AssumptionSet, ScenarioAssumption

from app.models import AssumptionSetRow

SEED_IDS = {DEFAULT_ASSUMPTION_SET.assumption_set_id, DCF_DEFAULT_V1.assumption_set_id}


def _exit_pe_payload_from_default() -> dict[str, Any]:
    return {
        "notes": DEFAULT_ASSUMPTION_SET.notes,
        "scenarios": [
            {
                "name": s.name,
                "growth": s.growth,
                "exit_pe_mode": s.exit_pe_mode,
                "exit_pe_fixed": s.exit_pe_fixed,
            }
            for s in DEFAULT_ASSUMPTION_SET.scenarios
        ],
    }


def _dcf_payload_from_default() -> dict[str, Any]:
    return {
        "notes": DCF_DEFAULT_V1.notes,
        "method_declaration": DCF_DEFAULT_V1.method_declaration,
        "forecast_years": DCF_DEFAULT_V1.forecast_years,
        "tax_rate": DCF_DEFAULT_V1.tax_rate,
        "scenarios": [
            {
                "name": s.name,
                "growth": s.revenue_growth,
                "revenue_growth": s.revenue_growth,
                "ebit_margin": s.ebit_margin,
                "wacc": s.wacc,
                "terminal_growth": s.terminal_growth,
                "capex_to_sales": s.capex_to_sales,
                "nwc_to_sales": s.nwc_to_sales,
                "da_to_sales": s.da_to_sales,
            }
            for s in DCF_DEFAULT_V1.scenarios
        ],
    }


async def ensure_seed_assumption_sets(session: AsyncSession) -> None:
    changed = False
    for sid, label, kind, payload in (
        (
            DEFAULT_ASSUMPTION_SET.assumption_set_id,
            DEFAULT_ASSUMPTION_SET.label,
            "exit_pe",
            _exit_pe_payload_from_default(),
        ),
        (
            DCF_DEFAULT_V1.assumption_set_id,
            DCF_DEFAULT_V1.label,
            "dcf",
            _dcf_payload_from_default(),
        ),
    ):
        row = await session.get(AssumptionSetRow, sid)
        if row is None:
            session.add(
                AssumptionSetRow(
                    id=sid,
                    label=label,
                    kind=kind,
                    notes=payload.get("notes"),
                    payload=payload,
                    readonly=True,
                )
            )
            changed = True
        elif not row.readonly:
            row.readonly = True
            changed = True
    if changed:
        await session.commit()


def row_to_view_dict(row: AssumptionSetRow) -> dict[str, Any]:
    p = row.payload or {}
    scenarios = []
    for s in p.get("scenarios") or []:
        scenarios.append(
            {
                "name": s.get("name"),
                "growth": s.get("growth", s.get("revenue_growth", 0.0)),
                "exit_pe_mode": s.get("exit_pe_mode"),
                "exit_pe_fixed": s.get("exit_pe_fixed"),
                "wacc": s.get("wacc"),
                "terminal_growth": s.get("terminal_growth"),
                "ebit_margin": s.get("ebit_margin"),
                "capex_to_sales": s.get("capex_to_sales"),
                "nwc_to_sales": s.get("nwc_to_sales"),
                "da_to_sales": s.get("da_to_sales"),
            }
        )
    return {
        "assumption_set_id": row.id,
        "label": row.label,
        "notes": row.notes or "",
        "kind": row.kind,
        "readonly": bool(row.readonly),
        "method_declaration": p.get("method_declaration"),
        "forecast_years": p.get("forecast_years"),
        "tax_rate": p.get("tax_rate"),
        "scenarios": scenarios,
    }


def to_exit_pe_engine(row: AssumptionSetRow | None) -> AssumptionSet:
    if row is None:
        return DEFAULT_ASSUMPTION_SET
    p = row.payload or {}
    scenarios = [
        ScenarioAssumption(
            name=s["name"],
            growth=float(s.get("growth") or 0),
            exit_pe_mode=s.get("exit_pe_mode") or "median",
            exit_pe_fixed=s.get("exit_pe_fixed"),
        )
        for s in (p.get("scenarios") or [])
    ]
    if not scenarios:
        return DEFAULT_ASSUMPTION_SET
    return AssumptionSet(
        assumption_set_id=row.id,
        label=row.label,
        notes=row.notes or "",
        scenarios=scenarios,
    )


def to_dcf_engine(row: AssumptionSetRow | None) -> DcfAssumptionSet:
    if row is None:
        return DCF_DEFAULT_V1
    p = row.payload or {}
    scenarios = [
        DcfScenarioAssumptions(
            name=s["name"],
            revenue_growth=float(s.get("revenue_growth", s.get("growth") or 0)),
            ebit_margin=float(s.get("ebit_margin") or 0.25),
            wacc=float(s.get("wacc") or 0.1),
            terminal_growth=float(s.get("terminal_growth") or 0.02),
            capex_to_sales=(
                float(s["capex_to_sales"]) if s.get("capex_to_sales") is not None else None
            ),
            nwc_to_sales=float(s["nwc_to_sales"]) if s.get("nwc_to_sales") is not None else None,
            da_to_sales=float(s["da_to_sales"]) if s.get("da_to_sales") is not None else None,
        )
        for s in (p.get("scenarios") or [])
    ]
    if not scenarios:
        return DCF_DEFAULT_V1
    return DcfAssumptionSet(
        assumption_set_id=row.id,
        label=row.label,
        forecast_years=int(p.get("forecast_years") or DCF_DEFAULT_V1.forecast_years),
        tax_rate=float(p.get("tax_rate") if p.get("tax_rate") is not None else DCF_DEFAULT_V1.tax_rate),
        notes=row.notes or "",
        method_declaration=p.get("method_declaration") or "FCFF↔WACC",
        scenarios=scenarios,
    )


async def get_assumption_row(session: AsyncSession, set_id: str) -> AssumptionSetRow | None:
    await ensure_seed_assumption_sets(session)
    return await session.get(AssumptionSetRow, set_id)


async def list_assumption_rows(session: AsyncSession) -> list[AssumptionSetRow]:
    await ensure_seed_assumption_sets(session)
    return list((await session.execute(select(AssumptionSetRow).order_by(AssumptionSetRow.created_at))).scalars())


async def create_assumption_set(
    session: AsyncSession,
    *,
    label: str,
    kind: str,
    notes: str = "",
    clone_from: str | None = None,
    scenarios: list[dict[str, Any]] | None = None,
    method_declaration: str | None = None,
    forecast_years: int | None = None,
    tax_rate: float | None = None,
) -> AssumptionSetRow:
    await ensure_seed_assumption_sets(session)
    if clone_from:
        src = await session.get(AssumptionSetRow, clone_from)
        if src is None:
            raise ValueError(f"clone_from not found: {clone_from}")
        kind = src.kind
        payload = copy.deepcopy(src.payload or {})
        if notes:
            payload["notes"] = notes
        if scenarios is not None:
            payload["scenarios"] = scenarios
        if method_declaration is not None:
            payload["method_declaration"] = method_declaration
        if forecast_years is not None:
            payload["forecast_years"] = forecast_years
        if tax_rate is not None:
            payload["tax_rate"] = tax_rate
        notes = notes or src.notes or ""
    else:
        if kind == "dcf":
            payload = _dcf_payload_from_default()
            if method_declaration:
                payload["method_declaration"] = method_declaration
            if forecast_years is not None:
                payload["forecast_years"] = forecast_years
            if tax_rate is not None:
                payload["tax_rate"] = tax_rate
        else:
            kind = "exit_pe"
            payload = _exit_pe_payload_from_default()
        if scenarios is not None:
            payload["scenarios"] = scenarios
        payload["notes"] = notes

    new_id = f"custom_{uuid.uuid4().hex[:10]}"
    row = AssumptionSetRow(
        id=new_id,
        label=label,
        kind=kind,
        notes=notes,
        payload=payload,
        readonly=False,
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return row


async def patch_assumption_set(
    session: AsyncSession,
    set_id: str,
    *,
    label: str | None = None,
    notes: str | None = None,
    scenarios: list[dict[str, Any]] | None = None,
    method_declaration: str | None = None,
    forecast_years: int | None = None,
    tax_rate: float | None = None,
) -> AssumptionSetRow:
    row = await session.get(AssumptionSetRow, set_id)
    if row is None:
        raise KeyError(set_id)
    if row.readonly or set_id in SEED_IDS:
        raise PermissionError("system assumption set is readonly")
    payload = copy.deepcopy(row.payload or {})
    if label is not None:
        row.label = label
    if notes is not None:
        row.notes = notes
        payload["notes"] = notes
    if scenarios is not None:
        norm = copy.deepcopy(scenarios)
        if row.kind == "dcf":
            for s in norm:
                if "growth" in s and s.get("revenue_growth") is None:
                    s["revenue_growth"] = s["growth"]
                elif s.get("revenue_growth") is not None and "growth" not in s:
                    s["growth"] = s["revenue_growth"]
        payload["scenarios"] = norm
    if method_declaration is not None:
        payload["method_declaration"] = method_declaration
    if forecast_years is not None:
        payload["forecast_years"] = forecast_years
    if tax_rate is not None:
        payload["tax_rate"] = tax_rate
    row.payload = payload
    flag_modified(row, "payload")
    await session.commit()
    await session.refresh(row)
    return row
