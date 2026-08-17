from __future__ import annotations

import uuid
from datetime import date as date_cls

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from stock_engines.narrative_templates import scrub_banned
from stock_schemas import (
    AlertView,
    AnalysisRunCreate,
    AnalysisRunStatus,
    AnalysisRunView,
    AssumptionSetCreate,
    AssumptionSetPatch,
    AssumptionSetView,
    CalcTrace,
    ClaimConfidence,
    ClaimView,
    CompanySearchHit,
    CompanyView,
    DashboardView,
    DimScoreView,
    DocumentView,
    EvidenceView,
    FinancialQualityPage,
    FinancialQualityScores,
    InvestmentScoreView,
    MetricPoint,
    MetricSeriesView,
    PeerComparePage,
    PeerRowView,
    PipelineStep,
    PriceBar,
    PriceHistoryView,
    IndexQuoteView,
    MarketOverviewView,
    QualityExtraPage,
    RadarItemView,
    RiskReportPage,
    RiskResultView,
    ScenarioAssumptionView,
    ScenarioValueView,
    ThesisReportPage,
    ThesisSectionView,
    ValuationReportPage,
    ValuationResultView,
    WatchlistItemView,
)

from app.config import get_settings
from app.db import SessionLocal, get_db
from app.ingest.fixtures import KNOWN_COMPANIES, normalize_symbol
from app.ingest.industry import sync_industry_map
from app.ingest.universe import lookup_symbol, search_universe
from app.models import Alert, AnalysisRun, Claim, Company, DataVersion, Document, Evidence, WatchlistItem
from app.pipeline import create_run, run_analysis_pipeline
from app.queue import enqueue_analysis
from app.services.assumptions import (
    create_assumption_set,
    get_assumption_row,
    list_assumption_rows,
    patch_assumption_set,
    row_to_view_dict,
)
from app.services.tracking import run_tracking_pass

router = APIRouter(prefix="/v1")


def _scrub_bullets(items: list | None) -> list[dict]:
    out: list[dict] = []
    for b in items or []:
        if not isinstance(b, dict):
            continue
        item = dict(b)
        if "text" in item and isinstance(item["text"], str):
            item["text"] = scrub_banned(item["text"])
        out.append(item)
    return out


def _run_view(run: AnalysisRun) -> AnalysisRunView:
    return AnalysisRunView(
        run_id=run.id,
        symbol=run.symbol,
        status=AnalysisRunStatus(run.status),
        data_version_id=run.data_version_id,
        assumption_set_id=run.assumption_set_id,
        engine_version=run.engine_version,
        steps=[PipelineStep(**s) for s in (run.steps or [])],
        error_code=run.error_code,
        error_message=run.error_message,
        created_at=run.created_at,
        updated_at=run.updated_at,
    )


async def _latest_run(
    db: AsyncSession, symbol: str, run_id: uuid.UUID | None
) -> AnalysisRun | None:
    if run_id:
        return await db.get(AnalysisRun, run_id)
    q = (
        select(AnalysisRun)
        .where(
            AnalysisRun.symbol == symbol,
            AnalysisRun.status.in_(("succeeded", "degraded")),
        )
        .order_by(AnalysisRun.created_at.desc())
        .limit(1)
    )
    return (await db.execute(q)).scalar_one_or_none()


async def _claims_for_run(
    db: AsyncSession, run_id: uuid.UUID, section: str | None = None
) -> list[ClaimView]:
    q = select(Claim).where(Claim.run_id == run_id)
    if section:
        q = q.where(Claim.section == section)
    claims = (await db.execute(q)).scalars().all()
    evid_ids = [eid for c in claims for eid in (c.evidence_ids or [])]
    evid_map: dict[str, Evidence] = {}
    if evid_ids:
        evs = (await db.execute(select(Evidence).where(Evidence.id.in_(evid_ids)))).scalars().all()
        evid_map = {e.id: e for e in evs}

    out: list[ClaimView] = []
    for c in claims:
        evidences = []
        for eid in c.evidence_ids or []:
            e = evid_map.get(eid)
            if e:
                evidences.append(
                    EvidenceView(
                        evidence_id=e.id,
                        kind=e.kind,
                        payload=e.payload or {},
                        source_uri=e.source_uri,
                        provider=e.provider,
                        page=e.page,
                        data_version_id=e.data_version_id,
                    )
                )
        out.append(
            ClaimView(
                claim_id=c.id,
                run_id=c.run_id,
                text=c.text,
                confidence=ClaimConfidence(c.confidence),
                section=c.section,
                dashboard_slot=c.dashboard_slot,
                evidence_ids=list(c.evidence_ids or []),
                calc_trace=CalcTrace(**c.calc_trace) if c.calc_trace else None,
                evidences=evidences,
            )
        )
    return out


def _parse_as_of(payload: dict) -> date_cls | None:
    data_as_of = payload.get("data_as_of")
    return date_cls.fromisoformat(data_as_of) if data_as_of else None


def _valuation_view(raw: dict) -> ValuationResultView:
    return ValuationResultView(
        assumption_set_id=raw.get("assumption_set_id") or "default_v1",
        price=raw.get("price"),
        current_pe=raw.get("current_pe"),
        current_pb=raw.get("current_pb"),
        pe_percentile=raw.get("pe_percentile"),
        pb_percentile=raw.get("pb_percentile"),
        pe_band=raw.get("pe_band"),
        pb_band=raw.get("pb_band"),
        scenarios=[ScenarioValueView(**s) for s in raw.get("scenarios") or []],
        safety_margin_base=raw.get("safety_margin_base"),
        valuation_score=raw.get("valuation_score"),
        confidence=ClaimConfidence(raw.get("confidence", "medium")),
        calc_trace=raw.get("calc_trace") or {},
    )


def _risk_view(raw: dict) -> RiskResultView:
    return RiskResultView(
        risk_level=raw.get("risk_level") or "unknown",
        veto=bool(raw.get("veto")),
        radar=[RadarItemView(**r) for r in (raw.get("radar") or [])],
        top3=raw.get("top3") or [],
    )


@router.get("/health")
async def health() -> dict:
    return {"status": "ok", "engine_version": get_settings().engine_version}


@router.get("/companies/search", response_model=list[CompanySearchHit])
async def companies_search(q: str = Query(..., min_length=1)) -> list[CompanySearchHit]:
    hits = search_universe(q)
    return [
        CompanySearchHit(
            symbol=h["symbol"],
            name=h["name"],
            exchange=h.get("exchange"),
            industry=h.get("industry"),
        )
        for h in hits
    ]


@router.get("/companies/{symbol}", response_model=CompanyView)
async def get_company(symbol: str, db: AsyncSession = Depends(get_db)) -> CompanyView:
    sym = normalize_symbol(symbol)
    company = await db.get(Company, sym)
    if company is None:
        meta = KNOWN_COMPANIES.get(sym) or lookup_symbol(sym)
        if meta is None:
            raise HTTPException(status_code=404, detail="company not found")
        return CompanyView(
            symbol=meta.get("symbol", sym) if isinstance(meta, dict) else sym,
            name=meta["name"],
            exchange=meta.get("exchange"),
            industry=meta.get("industry"),
            list_status=meta.get("list_status", "L"),
            is_financial=bool(meta.get("is_financial", False)),
        )

    years = 0
    missing: list[str] = []
    q = (
        select(DataVersion)
        .where(DataVersion.symbol == sym)
        .order_by(DataVersion.created_at.desc())
        .limit(1)
    )
    dv = (await db.execute(q)).scalar_one_or_none()
    if dv:
        years = int((dv.completeness or {}).get("years", 0))
        missing = list(dv.missing_fields or [])

    return CompanyView(
        symbol=company.symbol,
        name=company.name,
        exchange=company.exchange,
        industry=company.industry,
        list_status=company.list_status,
        years_available=years,
        missing_fields=missing,
        is_financial=company.is_financial,
    )


@router.post("/analyses", response_model=AnalysisRunView)
async def post_analysis(
    body: AnalysisRunCreate, db: AsyncSession = Depends(get_db)
) -> AnalysisRunView:
    run = await create_run(
        db,
        symbol=body.symbol,
        force=body.force,
        assumption_set_id=body.assumption_set_id,
        dcf_assumption_set_id=body.dcf_assumption_set_id,
    )
    if run.status == "queued":
        enqueued = await enqueue_analysis(str(run.id))
        if not enqueued:
            settings = get_settings()
            if settings.inline_analysis_fallback:
                await run_analysis_pipeline(db, run.id)
                run = await db.get(AnalysisRun, run.id)
                assert run is not None
            # else leave queued for worker
    return _run_view(run)


@router.get("/analyses/{run_id}", response_model=AnalysisRunView)
async def get_analysis(run_id: uuid.UUID, db: AsyncSession = Depends(get_db)) -> AnalysisRunView:
    run = await db.get(AnalysisRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="run not found")
    return _run_view(run)


@router.get("/assumption-sets", response_model=list[AssumptionSetView])
async def list_assumption_sets(db: AsyncSession = Depends(get_db)) -> list[AssumptionSetView]:
    rows = await list_assumption_rows(db)
    return [AssumptionSetView(**row_to_view_dict(r)) for r in rows]


@router.post("/assumption-sets", response_model=AssumptionSetView)
async def post_assumption_set(
    body: AssumptionSetCreate, db: AsyncSession = Depends(get_db)
) -> AssumptionSetView:
    scenarios = [s.model_dump() for s in body.scenarios] if body.scenarios else None
    try:
        row = await create_assumption_set(
            db,
            label=body.label,
            kind=body.kind,
            notes=body.notes,
            clone_from=body.clone_from,
            scenarios=scenarios,
            method_declaration=body.method_declaration,
            forecast_years=body.forecast_years,
            tax_rate=body.tax_rate,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return AssumptionSetView(**row_to_view_dict(row))


@router.get("/assumption-sets/{assumption_set_id}", response_model=AssumptionSetView)
async def get_assumption_set(
    assumption_set_id: str, db: AsyncSession = Depends(get_db)
) -> AssumptionSetView:
    row = await get_assumption_row(db, assumption_set_id)
    if row is None:
        raise HTTPException(status_code=404, detail="assumption set not found")
    return AssumptionSetView(**row_to_view_dict(row))


@router.patch("/assumption-sets/{assumption_set_id}", response_model=AssumptionSetView)
async def patch_assumption_set_route(
    assumption_set_id: str,
    body: AssumptionSetPatch,
    db: AsyncSession = Depends(get_db),
) -> AssumptionSetView:
    scenarios = [s.model_dump() for s in body.scenarios] if body.scenarios is not None else None
    try:
        row = await patch_assumption_set(
            db,
            assumption_set_id,
            label=body.label,
            notes=body.notes,
            scenarios=scenarios,
            method_declaration=body.method_declaration,
            forecast_years=body.forecast_years,
            tax_rate=body.tax_rate,
        )
    except KeyError:
        raise HTTPException(status_code=404, detail="assumption set not found") from None
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return AssumptionSetView(**row_to_view_dict(row))


@router.get("/companies/{symbol}/dashboard", response_model=DashboardView)
async def get_dashboard(
    symbol: str,
    run_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_db),
) -> DashboardView:
    sym = normalize_symbol(symbol)
    run = await _latest_run(db, sym, run_id)
    if run is None or not run.result_payload:
        raise HTTPException(status_code=404, detail="no dashboard for symbol")
    payload = run.result_payload
    scores_raw = payload.get("scores") or {}
    val = payload.get("valuation") or {}
    risk = payload.get("risk") or {}
    obs = payload.get("observation") or {}
    narrative = payload.get("narrative") or {}
    readiness = payload.get("advisor_readiness") or {}
    inv = payload.get("investment_score") or {}
    by_sc = {s["name"]: s for s in (val.get("scenarios") or [])}

    watching = (
        await db.execute(select(WatchlistItem).where(WatchlistItem.symbol == run.symbol))
    ).scalar_one_or_none()
    alert_n = (
        await db.execute(
            select(func.count())
            .select_from(Alert)
            .where(Alert.symbol == run.symbol, Alert.status == "open")
        )
    ).scalar_one()

    advisor_ready = bool(
        readiness.get("advisor_ready")
        if "advisor_ready" in readiness
        else obs.get("advisor_ready", False)
    )
    assessment_layer = str(
        readiness.get("layer")
        or obs.get("assessment_layer")
        or ("advisor" if advisor_ready else "financial")
    )

    return DashboardView(
        symbol=run.symbol,
        name=payload.get("company_name") or run.symbol,
        run_id=run.id,
        data_as_of=_parse_as_of(payload),
        data_version_id=run.data_version_id,
        engine_version=run.engine_version,
        status=AnalysisRunStatus(run.status),
        observation_verdict=scrub_banned(obs.get("text") or "") or "—",
        observation_code=obs.get("verdict_code"),
        observation_confidence=obs.get("confidence"),
        advisor_ready=advisor_ready,
        assessment_layer=assessment_layer,
        readiness_gaps=list(readiness.get("gaps") or []),
        market_context=payload.get("market_context"),
        policy_risk=payload.get("policy_risk"),
        history=payload.get("history"),
        decision=payload.get("decision"),
        quality_score=scores_raw.get("overall"),
        quality_subscores=FinancialQualityScores(
            profitability=scores_raw.get("profitability"),
            growth=scores_raw.get("growth"),
            cashflow=scores_raw.get("cashflow"),
            balance_sheet=scores_raw.get("balance_sheet"),
            overall=scores_raw.get("overall"),
            confidence=ClaimConfidence(scores_raw.get("confidence", "medium")),
        ),
        valuation_score=val.get("valuation_score"),
        risk_level=risk.get("risk_level"),
        price=val.get("price"),
        base_value=(by_sc.get("base") or {}).get("value"),
        bear_value=(by_sc.get("bear") or {}).get("value"),
        bull_value=(by_sc.get("bull") or {}).get("value"),
        safety_margin_base=val.get("safety_margin_base"),
        upside_bear=(by_sc.get("bear") or {}).get("upside_vs_price"),
        upside_base=(by_sc.get("base") or {}).get("upside_vs_price"),
        upside_bull=(by_sc.get("bull") or {}).get("upside_vs_price"),
        pe_percentile=val.get("pe_percentile"),
        pb_percentile=val.get("pb_percentile"),
        pe_ttm=val.get("current_pe")
        or (
            (payload.get("market_snapshot") or {}).get("pe_ttm")
            if isinstance(payload.get("market_snapshot"), dict)
            else None
        ),
        pb=val.get("current_pb")
        or (
            (payload.get("market_snapshot") or {}).get("pb")
            if isinstance(payload.get("market_snapshot"), dict)
            else None
        ),
        eps=(
            (payload.get("market_snapshot") or {}).get("eps")
            if isinstance(payload.get("market_snapshot"), dict)
            else None
        ),
        pe_history=list(
            ((payload.get("market_snapshot") or {}).get("pe_history") or [])
            if isinstance(payload.get("market_snapshot"), dict)
            else []
        ),
        assumption_set_id=payload.get("assumption_set_id") or run.assumption_set_id,
        why_track=_scrub_bullets(narrative.get("why_track")),
        why_wait=_scrub_bullets(narrative.get("why_wait")),
        path_conclusion=scrub_banned(narrative.get("path_conclusion") or "") or None,
        narrative_source=narrative.get("source"),
        business_score=(payload.get("business") or {}).get("score"),
        moat_score=(payload.get("moat") or {}).get("score"),
        governance_score=(payload.get("governance") or {}).get("score"),
        competition_score=(payload.get("competition") or {}).get("score"),
        economic_persistence=payload.get("economic_persistence"),
        investment_score=inv.get("overall"),
        investment_score_raw=inv.get("overall_raw"),
        investment_display_suppressed=bool(inv.get("display_suppressed")),
        investment_covered_weight=inv.get("covered_weight"),
        investment_uncovered=list(inv.get("uncovered") or []),
        industry=payload.get("industry"),
        industry_code=payload.get("industry_code"),
        market=payload.get("market"),
        currency=payload.get("currency"),
        watching=bool(watching and watching.enabled),
        open_alert_count=int(alert_n or 0),
        provider=payload.get("provider"),
        sources=list(payload.get("sources") or []),
        fixture_fallback=bool(payload.get("fixture_fallback")),
        missing_fields=list(payload.get("missing_fields") or []),
        price_history=_price_bars(_payload_price_history(payload)),
        price_history_provider=payload.get("market_provider")
        or (
            (payload.get("market_snapshot") or {}).get("provider")
            if isinstance(payload.get("market_snapshot"), dict)
            else None
        ),
    )


def _payload_price_history(payload: dict) -> list | None:
    hist = payload.get("price_history")
    if isinstance(hist, list):
        return hist
    for key in ("market_snapshot", "market"):
        block = payload.get(key)
        if isinstance(block, dict) and isinstance(block.get("price_history"), list):
            return block["price_history"]
    return []


def _price_bars(raw: list | None) -> list[PriceBar]:
    out: list[PriceBar] = []
    for row in raw or []:
        if not isinstance(row, dict) or row.get("close") is None or not row.get("date"):
            continue
        try:
            out.append(PriceBar(**{k: row.get(k) for k in ("date", "close", "open", "high", "low", "volume")}))
        except (TypeError, ValueError):
            continue
    return out


def _document_view(r: Document) -> DocumentView:
    return DocumentView(
        id=str(r.id),
        doc_type=r.doc_type,
        title=r.title,
        source_uri=r.source_uri,
        storage_uri=r.storage_uri,
        as_of=r.as_of.isoformat() if r.as_of else None,
        extract_status=r.extract_status,
        page_count=r.page_count,
        provider=r.provider,
        excerpt=(r.excerpt or r.text_preview or None),
    )


def _unique_document_views(docs: list[DocumentView]) -> list[DocumentView]:
    by_key: dict[str, DocumentView] = {}
    order: list[str] = []
    for d in docs:
        key = d.source_uri or d.id or d.title or str(len(order))
        prev = by_key.get(key)
        if prev is None:
            by_key[key] = d
            order.append(key)
            continue
        if d.extract_status == "ok" and prev.extract_status != "ok":
            by_key[key] = d
    return [by_key[k] for k in order]


@router.get("/companies/{symbol}/quotes", response_model=PriceHistoryView)
def get_quotes(
    symbol: str,
    range: str = Query("2y", description="1mo | 3mo | 6mo | 1y | 2y | 5y | 10y | max"),
) -> PriceHistoryView:
    from app.ingest.quotes import VALID_RANGES, fetch_price_quotes

    key = range if range in VALID_RANGES else "2y"
    payload = fetch_price_quotes(symbol, key)
    return PriceHistoryView(
        symbol=payload["symbol"],
        range=payload["range"],
        as_of=payload.get("as_of"),
        currency=payload.get("currency"),
        market=payload.get("market"),
        provider=payload.get("provider"),
        live=True,
        points=_price_bars(payload.get("points")),
    )


@router.get("/market/indices", response_model=MarketOverviewView)
def get_market_indices() -> MarketOverviewView:
    from app.ingest.indices import fetch_fixed_indices

    rows = fetch_fixed_indices()
    return MarketOverviewView(
        as_of=date_cls.today().isoformat(),
        indices=[IndexQuoteView(**row) for row in rows],
    )


@router.get("/companies/{symbol}/report/financials", response_model=FinancialQualityPage)
async def get_financials(
    symbol: str,
    run_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_db),
) -> FinancialQualityPage:
    sym = normalize_symbol(symbol)
    run = await _latest_run(db, sym, run_id)
    if run is None or not run.result_payload:
        raise HTTPException(status_code=404, detail="no successful financial report for symbol")

    payload = run.result_payload
    scores_raw = payload.get("scores", {})
    claim_views = await _claims_for_run(db, run.id, section="financials")
    metrics = [
        MetricSeriesView(
            metric_id=m["metric_id"],
            name=m["name"],
            unit=m.get("unit"),
            points=[MetricPoint(**p) for p in m.get("points", [])],
            calc_trace=CalcTrace(**m["calc_trace"]) if m.get("calc_trace") else None,
        )
        for m in payload.get("metrics", [])
    ]

    return FinancialQualityPage(
        symbol=run.symbol,
        name=payload.get("company_name") or run.symbol,
        run_id=run.id,
        data_as_of=_parse_as_of(payload),
        data_version_id=run.data_version_id,
        engine_version=run.engine_version,
        status=AnalysisRunStatus(run.status),
        scores=FinancialQualityScores(
            profitability=scores_raw.get("profitability"),
            growth=scores_raw.get("growth"),
            cashflow=scores_raw.get("cashflow"),
            balance_sheet=scores_raw.get("balance_sheet"),
            overall=scores_raw.get("overall"),
            confidence=ClaimConfidence(scores_raw.get("confidence", "medium")),
        ),
        metrics=metrics,
        claims=claim_views,
        provider=payload.get("provider"),
        sources=list(payload.get("sources") or []),
        fixture_fallback=bool(payload.get("fixture_fallback")),
        missing_fields=list(payload.get("missing_fields") or []),
    )


@router.get("/companies/{symbol}/report/valuation", response_model=ValuationReportPage)
async def get_valuation_report(
    symbol: str,
    run_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_db),
) -> ValuationReportPage:
    sym = normalize_symbol(symbol)
    run = await _latest_run(db, sym, run_id)
    if run is None or not run.result_payload or not run.result_payload.get("valuation"):
        raise HTTPException(status_code=404, detail="no valuation report for symbol")
    payload = run.result_payload
    return ValuationReportPage(
        symbol=run.symbol,
        name=payload.get("company_name") or run.symbol,
        run_id=run.id,
        data_as_of=_parse_as_of(payload),
        engine_version=run.engine_version,
        status=AnalysisRunStatus(run.status),
        valuation=_valuation_view(payload["valuation"]),
        dcf=payload.get("dcf"),
        claims=await _claims_for_run(db, run.id, section="valuation"),
    )


@router.get("/companies/{symbol}/report/risk", response_model=RiskReportPage)
async def get_risk_report(
    symbol: str,
    run_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_db),
) -> RiskReportPage:
    sym = normalize_symbol(symbol)
    run = await _latest_run(db, sym, run_id)
    if run is None or not run.result_payload or not run.result_payload.get("risk"):
        raise HTTPException(status_code=404, detail="no risk report for symbol")
    payload = run.result_payload
    return RiskReportPage(
        symbol=run.symbol,
        name=payload.get("company_name") or run.symbol,
        run_id=run.id,
        data_as_of=_parse_as_of(payload),
        engine_version=run.engine_version,
        status=AnalysisRunStatus(run.status),
        risk=_risk_view(payload["risk"]),
        claims=await _claims_for_run(db, run.id, section="risk"),
    )


@router.get("/companies/{symbol}/report/thesis", response_model=ThesisReportPage)
async def get_thesis_report(
    symbol: str,
    run_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_db),
) -> ThesisReportPage:
    sym = normalize_symbol(symbol)
    run = await _latest_run(db, sym, run_id)
    if run is None or not run.result_payload or not run.result_payload.get("narrative"):
        raise HTTPException(status_code=404, detail="no thesis for symbol")
    payload = run.result_payload
    narrative = payload.get("narrative") or {}
    obs = payload.get("observation") or {}
    thesis = narrative.get("thesis") or {}
    titles = {
        "bull": "上行逻辑",
        "bear": "下行逻辑",
        "what_must_go_right": "兑现条件",
        "what_would_change_my_mind": "证伪条件",
    }
    sections = [
        ThesisSectionView(key=k, title=titles[k], bullets=_scrub_bullets(thesis.get(k)))
        for k in titles
    ]
    # observation + thesis-related claims
    claims = await _claims_for_run(db, run.id, section="observation")
    return ThesisReportPage(
        symbol=run.symbol,
        name=payload.get("company_name") or run.symbol,
        run_id=run.id,
        data_as_of=_parse_as_of(payload),
        engine_version=run.engine_version,
        status=AnalysisRunStatus(run.status),
        observation_verdict=scrub_banned(obs.get("text") or "") or None,
        observation_code=obs.get("verdict_code"),
        sections=sections,
        source=narrative.get("source"),
        degraded=bool(narrative.get("degraded")),
        claims=claims,
    )


@router.get("/companies/{symbol}/report/peers", response_model=PeerComparePage)
async def get_peers_report(
    symbol: str,
    run_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_db),
) -> PeerComparePage:
    sym = normalize_symbol(symbol)
    run = await _latest_run(db, sym, run_id)
    if run is None or not run.result_payload or not run.result_payload.get("peers"):
        raise HTTPException(status_code=404, detail="no peers report for symbol")
    payload = run.result_payload
    peers = payload.get("peers") or {}
    rows = [
        PeerRowView(
            symbol=r["symbol"],
            name=r.get("name") or r["symbol"],
            roe=r.get("roe"),
            gross_margin=r.get("gross_margin"),
            net_margin=r.get("net_margin"),
            debt_ratio=r.get("debt_ratio"),
            quality_overall=r.get("quality_overall"),
            pe_percentile=r.get("pe_percentile"),
            safety_margin_base=r.get("safety_margin_base"),
            is_self=bool(r.get("is_self")),
        )
        for r in (peers.get("rows") or [])
    ]
    return PeerComparePage(
        symbol=run.symbol,
        name=payload.get("company_name") or run.symbol,
        run_id=run.id,
        data_as_of=_parse_as_of(payload),
        engine_version=run.engine_version,
        status=AnalysisRunStatus(run.status),
        industry=peers.get("industry"),
        industry_code=peers.get("industry_code"),
        rows=rows,
        self_ranks=dict(peers.get("self_ranks") or {}),
        claims=await _claims_for_run(db, run.id, section="peers"),
    )


@router.get("/companies/{symbol}/report/quality", response_model=QualityExtraPage)
async def get_quality_extra_report(
    symbol: str,
    run_id: uuid.UUID | None = None,
    db: AsyncSession = Depends(get_db),
) -> QualityExtraPage:
    sym = normalize_symbol(symbol)
    run = await _latest_run(db, sym, run_id)
    if run is None or not run.result_payload:
        raise HTTPException(status_code=404, detail="no quality report for symbol")
    payload = run.result_payload
    if not any(payload.get(k) for k in ("moat", "business", "governance", "investment_score")):
        raise HTTPException(status_code=404, detail="no quality-extra for symbol")
    inv = payload.get("investment_score") or {}
    all_claims = await _claims_for_run(db, run.id)
    claims = [
        c
        for c in all_claims
        if c.section in ("moat", "business", "governance", "persistence", "competition")
    ]
    competition_raw = payload.get("competition") or {}
    doc_views = _unique_document_views(
        [DocumentView(**d) for d in (payload.get("documents_meta") or [])]
    )
    if not doc_views:
        rows = list(
            (
                await db.execute(
                    select(Document)
                    .where(Document.symbol == sym)
                    .order_by(Document.created_at.desc())
                    .limit(20)
                )
            ).scalars()
        )
        doc_views = _unique_document_views([_document_view(r) for r in rows])
    return QualityExtraPage(
        symbol=run.symbol,
        name=payload.get("company_name") or run.symbol,
        run_id=run.id,
        data_as_of=_parse_as_of(payload),
        engine_version=run.engine_version,
        status=AnalysisRunStatus(run.status),
        business=DimScoreView(**(payload.get("business") or {})),
        moat=DimScoreView(**(payload.get("moat") or {})),
        governance=DimScoreView(**(payload.get("governance") or {})),
        competition=DimScoreView(**competition_raw) if competition_raw else None,
        economic_persistence=payload.get("economic_persistence"),
        investment_score=InvestmentScoreView(
            overall=inv.get("overall"),
            overall_raw=inv.get("overall_raw"),
            display_suppressed=bool(inv.get("display_suppressed")),
            suppress_reason=inv.get("suppress_reason"),
            covered_weight=float(inv.get("covered_weight") or 0),
            uncovered=list(inv.get("uncovered") or []),
            dimensions=list(inv.get("dimensions") or []),
        ),
        documents=doc_views,
        claims=claims,
    )


@router.get("/companies/{symbol}/documents", response_model=list[DocumentView])
async def list_company_documents(
    symbol: str,
    db: AsyncSession = Depends(get_db),
) -> list[DocumentView]:
    sym = normalize_symbol(symbol)
    rows = list(
        (
            await db.execute(
                select(Document)
                .where(Document.symbol == sym)
                .order_by(Document.created_at.desc())
                .limit(20)
            )
        ).scalars()
    )
    return [_document_view(r) for r in rows]


@router.post("/admin/sync-industry")
async def admin_sync_industry(all_boards: bool = False) -> dict:
    """Refresh industry map from Eastmoney boards.

    Default: whitelist boards (白酒/家电/电池/调味发酵品…).
    `all_boards=true`: pull every EM industry board (slow, rate-limit sensitive).
    Analysis also auto-resolves peers on demand when the local map is thin.
    """
    mapping = sync_industry_map(force_refresh=True, all_boards=all_boards)
    return {"count": len(mapping), "all_boards": all_boards}


@router.get("/watchlist", response_model=list[WatchlistItemView])
async def list_watchlist(db: AsyncSession = Depends(get_db)) -> list[WatchlistItemView]:
    rows = (await db.execute(select(WatchlistItem).order_by(WatchlistItem.created_at.desc()))).scalars().all()
    return [
        WatchlistItemView(id=r.id, symbol=r.symbol, enabled=r.enabled, created_at=r.created_at)
        for r in rows
    ]


@router.post("/watchlist/{symbol}", response_model=WatchlistItemView)
async def add_watchlist(symbol: str, db: AsyncSession = Depends(get_db)) -> WatchlistItemView:
    sym = normalize_symbol(symbol)
    if await db.get(Company, sym) is None:
        # ensure company row exists for FK
        hit = lookup_symbol(sym) or (KNOWN_COMPANIES.get(sym) and {"symbol": sym, **KNOWN_COMPANIES[sym]})
        if not hit:
            raise HTTPException(status_code=404, detail="company not found")
        session_co = Company(
            symbol=sym,
            name=hit.get("name") or sym,
            exchange=hit.get("exchange"),
            industry=hit.get("industry"),
            industry_code=hit.get("industry_code"),
        )
        db.add(session_co)
        await db.flush()
    existing = (
        await db.execute(select(WatchlistItem).where(WatchlistItem.symbol == sym))
    ).scalar_one_or_none()
    if existing:
        existing.enabled = True
        await db.commit()
        await db.refresh(existing)
        return WatchlistItemView(
            id=existing.id, symbol=existing.symbol, enabled=existing.enabled, created_at=existing.created_at
        )
    item = WatchlistItem(id=uuid.uuid4(), symbol=sym, enabled=True)
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return WatchlistItemView(id=item.id, symbol=item.symbol, enabled=item.enabled, created_at=item.created_at)


@router.delete("/watchlist/{symbol}")
async def remove_watchlist(symbol: str, db: AsyncSession = Depends(get_db)) -> dict:
    sym = normalize_symbol(symbol)
    existing = (
        await db.execute(select(WatchlistItem).where(WatchlistItem.symbol == sym))
    ).scalar_one_or_none()
    if existing is None:
        raise HTTPException(status_code=404, detail="not on watchlist")
    existing.enabled = False
    await db.commit()
    return {"symbol": sym, "enabled": False}


@router.get("/alerts", response_model=list[AlertView])
async def list_alerts(
    symbol: str | None = None,
    status: str | None = Query(default="open"),
    db: AsyncSession = Depends(get_db),
) -> list[AlertView]:
    q = select(Alert).order_by(Alert.fired_at.desc()).limit(100)
    if symbol:
        q = q.where(Alert.symbol == normalize_symbol(symbol))
    if status:
        q = q.where(Alert.status == status)
    rows = (await db.execute(q)).scalars().all()
    return [
        AlertView(
            id=r.id,
            symbol=r.symbol,
            rule_id=r.rule_id,
            status=r.status,
            message=r.message,
            payload=r.payload or {},
            claim_ids=list(r.claim_ids or []),
            run_id=r.run_id,
            fired_at=r.fired_at,
        )
        for r in rows
    ]


@router.post("/admin/run-tracking")
async def admin_run_tracking(
    force_rerun: bool = True,
    db: AsyncSession = Depends(get_db),
) -> dict:
    return await run_tracking_pass(db, force_rerun=force_rerun)


@router.get("/claims/{claim_id}", response_model=ClaimView)
async def get_claim(claim_id: str, db: AsyncSession = Depends(get_db)) -> ClaimView:
    claim = await db.get(Claim, claim_id)
    if claim is None:
        raise HTTPException(status_code=404, detail="claim not found")
    views = await _claims_for_run(db, claim.run_id)
    for v in views:
        if v.claim_id == claim_id:
            return v
    raise HTTPException(status_code=404, detail="claim not found")


async def execute_run_by_id(run_id: str) -> None:
    async with SessionLocal() as session:
        await run_analysis_pipeline(session, uuid.UUID(run_id))
