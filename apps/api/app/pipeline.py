from __future__ import annotations

import logging
import uuid
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from stock_engines.advisor_readiness import (
    business_has_document_uri,
    count_moat_doc_evidence,
    evaluate_advisor_readiness,
)
from stock_engines.dcf import DCF_DEFAULT_V1, DcfEngine
from stock_engines.dcf_bridge import compute_delta_nwc
from stock_engines.decision import DecisionEngine, falsifier_verdict_suggestion
from stock_engines.falsifiers import build_falsifiers, evaluate_falsifiers
from stock_engines.financial import FinancialEngine, StatementYear
from stock_engines.history import HistoryEngine
from stock_engines.investment_score import InvestmentScoreEngine
from stock_engines.market_context import MarketContextEngine
from stock_engines.observation import (
    ObservationRulesEngine,
    apply_expected_return_revision,
    apply_falsifier_revision,
    apply_history_revision,
    apply_market_context_revision,
    apply_policy_risk_revision,
)
from stock_engines.peer_compare import PeerCompareEngine, PeerRow
from stock_engines.policy_risk import PolicyRiskEngine
from stock_engines.quality_extra import (
    BusinessEngine,
    CompetitionEngine,
    GovernanceEngine,
    MoatEngine,
)
from stock_engines.risk import RiskEngine
from stock_engines.score import FinancialQualityScoreEngine
from stock_engines.valuation import DEFAULT_ASSUMPTION_SET, ValuationEngine

from app.config import get_settings
from app.ingest.fixtures import normalize_symbol
from app.ingest.adapters.canonical import enrich_market_from_financials
from app.ingest.documents import ensure_documents_for_symbol
from app.ingest.history_analogy import load_analogy_cards
from app.ingest.industry import lookup_industry, peers_for
from app.ingest.market_context import load_market_context_bundle
from app.ingest.policy_pack import load_policy_context
from app.ingest.providers import detect_market, load_bundles
from app.ingest.universe import lookup_symbol, search_universe
from app.models import (
    AnalysisRun,
    Claim,
    Company,
    DataVersion,
    Evidence,
    FinancialStatement,
    MarketSnapshot,
)
from app.services.assumptions import get_assumption_row, to_dcf_engine, to_exit_pe_engine
from app.services.narrative import narrative_to_payload, try_llm_narrative
from app.services.peers import light_peer_snapshot

logger = logging.getLogger(__name__)

PIPELINE_STEPS = [
    "ResolveSymbol",
    "EnsureData",
    "FinancialEngine",
    "FinancialQualityScore",
    "ValuationEngine",
    "DcfEngine",
    "RiskEngine",
    "PeerResolve",
    "QualityExtra",
    "InvestmentScore",
    "MarketContext",
    "PolicyRisk",
    "HistoryEngine",
    "ObservationRules",
    "DecisionEngine",
    "Narrative",
    "EvidenceCommit",
    "MarkRun",
]


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _step(steps: list[dict[str, Any]], name: str, status: str, message: str | None = None) -> None:
    for s in steps:
        if s["name"] == name:
            s["status"] = status
            s["message"] = message
            return
    steps.append({"name": name, "status": status, "message": message})


def _set_steps(run: AnalysisRun, steps: list[dict[str, Any]]) -> None:
    # copy so SQLAlchemy JSON dirty-tracking always fires
    run.steps = [dict(s) for s in steps]


def _commit_claim(
    session: AsyncSession,
    *,
    run_id: uuid.UUID,
    data_version_id: uuid.UUID | None,
    claim,
    provider: str | None,
) -> None:
    evid_id = f"ev_{claim.claim_id}_{run_id.hex[:8]}"
    payload = dict(claim.evidence_payload or {})
    source_uri = payload.get("source_uri")
    page = payload.get("page")
    page_i = int(page) if page is not None else None
    session.add(
        Evidence(
            id=evid_id,
            run_id=run_id,
            data_version_id=data_version_id,
            kind=claim.evidence_kind,
            payload=payload,
            source_uri=source_uri,
            provider=provider if claim.evidence_kind != "document" else (provider or "document"),
            page=page_i,
        )
    )
    session.add(
        Claim(
            id=f"{claim.claim_id}:{run_id.hex[:8]}",
            run_id=run_id,
            text=claim.text,
            confidence=claim.confidence,
            section=claim.section,
            dashboard_slot=claim.dashboard_slot,
            evidence_ids=[evid_id],
            calc_trace=claim.calc_trace,
            metric_id=claim.metric_id,
        )
    )


def _valuation_payload(val) -> dict[str, Any]:
    return {
        "assumption_set_id": val.assumption_set_id,
        "price": val.price,
        "current_pe": val.current_pe,
        "current_pb": val.current_pb,
        "pe_percentile": val.pe_percentile,
        "pb_percentile": val.pb_percentile,
        "pe_band": val.pe_band,
        "pb_band": val.pb_band,
        "scenarios": [
            {
                "name": s.name,
                "growth": s.growth,
                "exit_pe": s.exit_pe,
                "forward_eps": s.forward_eps,
                "value": s.value,
                "upside_vs_price": s.upside_vs_price,
            }
            for s in val.scenarios
        ],
        "safety_margin_base": val.safety_margin_base,
        "valuation_score": val.valuation_score,
        "confidence": val.confidence,
        "calc_trace": val.calc_trace,
    }


def _risk_payload(risk) -> dict[str, Any]:
    return {
        "risk_level": risk.risk_level,
        "veto": risk.veto,
        "radar": [
            {
                "dimension": r.dimension,
                "level": r.level,
                "score": r.score,
                "summary": r.summary,
                "confidence": r.confidence,
            }
            for r in risk.radar
        ],
        "top3": risk.top3,
    }


async def run_analysis_pipeline(session: AsyncSession, run_id: uuid.UUID) -> None:
    settings = get_settings()
    run = await session.get(AnalysisRun, run_id)
    if run is None:
        return

    steps: list[dict[str, Any]] = list(run.steps or [])
    run.status = "running"
    run.updated_at = _now()
    await session.commit()

    try:
        _step(steps, "ResolveSymbol", "running")
        _set_steps(run, steps)
        await session.commit()

        symbol = normalize_symbol(run.symbol)
        run.symbol = symbol
        assumption_id = run.assumption_set_id or DEFAULT_ASSUMPTION_SET.assumption_set_id
        run.assumption_set_id = assumption_id
        dcf_assumption_id = run.dcf_assumption_set_id or DCF_DEFAULT_V1.assumption_set_id
        run.dcf_assumption_set_id = dcf_assumption_id

        exit_pe_row = await get_assumption_row(session, assumption_id)
        dcf_row = await get_assumption_row(session, dcf_assumption_id)
        # if user passed a dcf-kind id as primary, still keep exit pe default
        if exit_pe_row and exit_pe_row.kind == "dcf":
            exit_pe_engine_set = DEFAULT_ASSUMPTION_SET
            dcf_engine_set = to_dcf_engine(exit_pe_row)
            run.dcf_assumption_set_id = exit_pe_row.id
            dcf_assumption_id = exit_pe_row.id
        else:
            exit_pe_engine_set = to_exit_pe_engine(exit_pe_row)
            dcf_engine_set = to_dcf_engine(dcf_row)

        _step(steps, "ResolveSymbol", "succeeded")
        _step(steps, "EnsureData", "running")
        _set_steps(run, steps)
        await session.commit()

        try:
            bundle, market = load_bundles(
                symbol,
                use_fixture=settings.use_fixture_data,
                allow_fixture_fallback=settings.allow_fixture_fallback,
            )
        except Exception as exc:  # noqa: BLE001
            from app.ingest.providers import UnsupportedMarketError

            if isinstance(exc, UnsupportedMarketError):
                run.status = "failed"
                run.error_code = "UNSUPPORTED_MARKET"
                run.error_message = str(exc)
                _step(steps, "EnsureData", "failed", run.error_message)
                _set_steps(run, steps)
                run.updated_at = _now()
                await session.commit()
                return
            raise
        enrich_market_from_financials(market, bundle)
        meta = bundle["meta"]
        market_code = detect_market(symbol)

        if meta.get("is_financial"):
            run.status = "failed"
            run.error_code = "UNSUPPORTED_TEMPLATE"
            run.error_message = "金融股模板 V1 不支持"
            _step(steps, "EnsureData", "failed", run.error_message)
            _set_steps(run, steps)
            run.updated_at = _now()
            await session.commit()
            return

        company = await session.get(Company, symbol)
        ind_info = lookup_industry(symbol) or {}
        industry = meta.get("industry") or ind_info.get("industry")
        industry_code = meta.get("industry_code") or ind_info.get("industry_code")
        if company is None:
            company = Company(
                symbol=symbol,
                name=meta["name"],
                exchange=meta.get("exchange"),
                industry=industry,
                industry_code=industry_code,
                list_status=meta.get("list_status", "L"),
                is_financial=bool(meta.get("is_financial")),
            )
            session.add(company)
        else:
            company.name = meta["name"]
            company.exchange = meta.get("exchange")
            company.industry = industry or company.industry
            company.industry_code = industry_code or company.industry_code
            company.is_financial = bool(meta.get("is_financial"))

        # Annual report ingest (cninfo / HKEX / SEC 20-F HTML)
        await session.flush()
        docs_meta: list[dict[str, Any]] = []
        try:
            docs_meta = await ensure_documents_for_symbol(
                session,
                symbol,
                use_fixture=settings.use_fixture_data,
                max_reports=1,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("document ingest skip %s: %s", symbol, exc)
            docs_meta = []

        as_of = date.fromisoformat(bundle["as_of"]) if isinstance(bundle["as_of"], str) else bundle["as_of"]
        market_as_of = market.get("as_of") or as_of.isoformat()
        if isinstance(market_as_of, str):
            try:
                market_as_of_d = date.fromisoformat(market_as_of[:10])
            except ValueError:
                market_as_of_d = as_of
        else:
            market_as_of_d = market_as_of

        missing = list(dict.fromkeys([*(bundle.get("missing_fields") or []), *(market.get("missing_fields") or [])]))
        sources = list(dict.fromkeys([*(bundle.get("sources") or []), *(market.get("sources") or [])]))
        fin_attempts = bundle.get("provider_attempts") or []
        mkt_attempts = market.get("provider_attempts") or []

        dv = DataVersion(
            id=uuid.uuid4(),
            symbol=symbol,
            as_of=as_of,
            sources=sources,
            completeness={
                "years": len(bundle["statements"]),
                "market_as_of": market_as_of_d.isoformat(),
                "pe_history_n": len(market.get("pe_history") or []),
                "financial_provider": bundle.get("provider"),
                "market_provider": market.get("provider"),
                "financial_attempts": fin_attempts,
                "market_attempts": mkt_attempts,
            },
            missing_fields=missing,
        )
        session.add(dv)
        await session.flush()

        for st in bundle["statements"]:
            line_items = {k: v for k, v in st.items() if k != "fiscal_year"}
            session.add(
                FinancialStatement(
                    id=uuid.uuid4(),
                    data_version_id=dv.id,
                    fiscal_year=int(st["fiscal_year"]),
                    line_items=line_items,
                    provider=bundle.get("provider"),
                    currency=bundle.get("currency")
                    or meta.get("currency")
                    or ("USD" if market_code == "US" else "HKD" if market_code == "HK" else "CNY"),
                )
            )

        session.add(
            MarketSnapshot(
                id=uuid.uuid4(),
                data_version_id=dv.id,
                as_of=market_as_of_d,
                close=market.get("close"),
                pe_ttm=market.get("pe_ttm"),
                pb=market.get("pb"),
                eps=market.get("eps"),
                bps=market.get("bps"),
                market_cap=market.get("market_cap"),
                total_shares=market.get("total_shares"),
                pe_history=market.get("pe_history") or [],
                pb_history=market.get("pb_history") or [],
                provider=market.get("provider"),
                payload={
                    "sources": market.get("sources") or [],
                    "price_history": market.get("price_history") or [],
                },
            )
        )

        run.data_version_id = dv.id
        degraded = bool(missing)
        fin_try = ",".join(
            f"{a.get('name')}:{'ok' if a.get('ok') else a.get('error') or 'fail'}" for a in fin_attempts
        )
        mkt_try = ",".join(
            f"{a.get('name')}:{'ok' if a.get('ok') else a.get('error') or 'fail'}" for a in mkt_attempts
        )
        _step(
            steps,
            "EnsureData",
            "succeeded" if not degraded else "degraded",
            (
                f"years={len(bundle['statements'])} fin={bundle.get('provider')} "
                f"market={market.get('provider')} missing={missing} "
                f"fin_attempts=[{fin_try}] mkt_attempts=[{mkt_try}]"
            ),
        )

        # Financial
        _step(steps, "FinancialEngine", "running")
        _set_steps(run, steps)
        await session.commit()

        engine_years = [
            StatementYear(
                fiscal_year=int(st["fiscal_year"]),
                **{k: st.get(k) for k in StatementYear.__dataclass_fields__ if k != "fiscal_year"},
            )
            for st in bundle["statements"]
        ]
        metrics = FinancialEngine().compute(engine_years)
        _step(steps, "FinancialEngine", "succeeded", f"metrics={len(metrics)}")

        _step(steps, "FinancialQualityScore", "running")
        _set_steps(run, steps)
        await session.commit()
        scores = FinancialQualityScoreEngine().compute(metrics)
        _step(steps, "FinancialQualityScore", "succeeded")

        # Valuation
        _step(steps, "ValuationEngine", "running")
        _set_steps(run, steps)
        await session.commit()
        val = ValuationEngine().compute(
            price=market.get("close"),
            eps=market.get("eps"),
            current_pe=market.get("pe_ttm"),
            current_pb=market.get("pb"),
            pe_history=market.get("pe_history") or [],
            pb_history=market.get("pb_history") or [],
            assumption_set=exit_pe_engine_set,
        )
        if val.confidence == "insufficient_data":
            degraded = True
            _step(steps, "ValuationEngine", "degraded", val.confidence)
        else:
            _step(steps, "ValuationEngine", "succeeded")

        # DCF (FCFF ↔ WACC)
        _step(steps, "DcfEngine", "running")
        _set_steps(run, steps)
        await session.commit()
        last_st = bundle["statements"][-1] if bundle["statements"] else {}
        prev_st = bundle["statements"][-2] if len(bundle["statements"]) >= 2 else None
        shares = market.get("total_shares")
        delta_nwc, nwc_source = compute_delta_nwc(prev_st, last_st)
        da = last_st.get("depreciation")
        da_source = "reported" if da is not None else "assumed"
        dcf = DcfEngine().compute(
            revenue=last_st.get("revenue"),
            ebit=last_st.get("operating_profit"),
            depreciation=da,
            capex=last_st.get("capex"),
            delta_nwc=delta_nwc,
            ocf=last_st.get("ocf"),
            interest_bearing_debt=last_st.get("interest_bearing_debt"),
            cash=last_st.get("cash"),
            shares=shares,
            price=market.get("close"),
            prev_revenue=(prev_st or {}).get("revenue") if prev_st else None,
            nwc_source=nwc_source if delta_nwc is not None else "assumed",
            da_source=da_source,
            assumption_set=dcf_engine_set,
        )
        if dcf.confidence == "insufficient_data":
            degraded = True
            _step(steps, "DcfEngine", "degraded", dcf.cashflow_mode)
        elif dcf.degraded:
            _step(steps, "DcfEngine", "degraded", dcf.cashflow_mode)
        else:
            _step(steps, "DcfEngine", "succeeded", dcf.method_declaration)

        # Risk
        _step(steps, "RiskEngine", "running")
        _set_steps(run, steps)
        await session.commit()
        risk = RiskEngine().compute(metrics, val)
        _step(steps, "RiskEngine", "succeeded", f"level={risk.risk_level} veto={risk.veto}")

        # Peer resolve (light snapshots)
        _step(steps, "PeerResolve", "running")
        _set_steps(run, steps)
        await session.commit()
        peer_symbols = peers_for(symbol, limit=8, allow_live=True)
        peer_rows: list[PeerRow] = []
        peer_gm: list[float] = []
        peer_nm: list[float] = []
        peer_payload_rows: list[dict[str, Any]] = []
        peer_degraded = False
        for ps in peer_symbols:
            if ps == symbol:
                snap = {
                    "symbol": symbol,
                    "name": meta["name"],
                    "roe": None,
                    "gross_margin": None,
                    "net_margin": None,
                    "debt_ratio": None,
                    "quality_overall": scores.overall,
                    "metrics": metrics,
                }
                # fill from own metrics
                by = {m.metric_id: m for m in metrics}
                def _avg(mid: str) -> float | None:
                    s = by.get(mid)
                    if not s:
                        return None
                    vals = [p.value for p in s.points if p.value is not None][-5:]
                    return sum(vals) / len(vals) if vals else None

                snap["roe"] = _avg("roe")
                snap["gross_margin"] = _avg("gross_margin")
                snap["net_margin"] = _avg("net_margin")
                snap["debt_ratio"] = _avg("debt_ratio")
            else:
                snap = light_peer_snapshot(ps, use_fixture=settings.use_fixture_data)
                if snap is None:
                    peer_degraded = True
                    continue
            row = PeerRow(
                symbol=snap["symbol"],
                name=snap["name"],
                roe=snap.get("roe"),
                gross_margin=snap.get("gross_margin"),
                net_margin=snap.get("net_margin"),
                debt_ratio=snap.get("debt_ratio"),
                quality_overall=snap.get("quality_overall"),
                pe_percentile=val.pe_percentile if ps == symbol else None,
                safety_margin_base=val.safety_margin_base if ps == symbol else None,
                is_self=(ps == symbol),
            )
            peer_rows.append(row)
            peer_payload_rows.append(
                {
                    "symbol": row.symbol,
                    "name": row.name,
                    "roe": row.roe,
                    "gross_margin": row.gross_margin,
                    "net_margin": row.net_margin,
                    "debt_ratio": row.debt_ratio,
                    "quality_overall": row.quality_overall,
                    "pe_percentile": row.pe_percentile,
                    "safety_margin_base": row.safety_margin_base,
                    "is_self": row.is_self,
                }
            )
            if not row.is_self and row.gross_margin is not None:
                peer_gm.append(row.gross_margin)
            if not row.is_self and row.net_margin is not None:
                peer_nm.append(row.net_margin)

        peer_result = PeerCompareEngine().compute(
            peer_rows,
            industry=industry,
            industry_code=industry_code,
        )
        _step(
            steps,
            "PeerResolve",
            "degraded" if peer_degraded or len(peer_rows) < 2 else "succeeded",
            f"peers={len(peer_rows)}",
        )
        if peer_degraded:
            degraded = True

        # Moat / Business / Governance
        _step(steps, "QualityExtra", "running")
        _set_steps(run, steps)
        await session.commit()
        doc_chunks: list[dict[str, Any]] = []
        for d in docs_meta:
            for c in d.get("chunks") or []:
                chunk = dict(c)
                chunk.setdefault("source_uri", d.get("source_uri") or d.get("storage_uri"))
                doc_chunks.append(chunk)
        moat = MoatEngine().compute(
            metrics,
            peer_gross_margins=peer_gm,
            peer_net_margins=peer_nm,
            document_chunks=doc_chunks,
        )
        rev_vals = [st.get("revenue") for st in bundle["statements"] if st.get("revenue") is not None]
        revenue_avg = sum(rev_vals) / len(rev_vals) if rev_vals else None
        has_excerpt = any(d.get("excerpt") or d.get("chunks") for d in docs_meta)
        business = BusinessEngine().compute(
            has_document_excerpt=has_excerpt,
            document_count=len(docs_meta),
            revenue_avg=revenue_avg,
            document_chunks=doc_chunks,
        )
        governance = GovernanceEngine().compute(
            metrics,
            veto=risk.veto,
            risk_level=risk.risk_level,
        )
        competition = CompetitionEngine().compute(
            peer_count=len(peer_result.rows),
            self_ranks=peer_result.self_ranks,
            industry=industry,
        )
        _step(
            steps,
            "QualityExtra",
            "succeeded",
            f"moat={moat.score} biz={business.score} gov={governance.score} comp={competition.score}",
        )

        # Investment score
        _step(steps, "InvestmentScore", "running")
        _set_steps(run, steps)
        await session.commit()
        inv = InvestmentScoreEngine().compute(
            business=business.score,
            moat=moat.score,
            governance=governance.score,
            competition=competition.score,
            profitability=scores.profitability,
            growth=scores.growth,
            cashflow=scores.cashflow,
            balance_sheet=scores.balance_sheet,
            valuation=val.valuation_score,
        )
        _step(
            steps,
            "InvestmentScore",
            "succeeded",
            f"overall={inv.overall} covered={inv.covered_weight}",
        )

        # U2: market context
        _step(steps, "MarketContext", "running")
        _set_steps(run, steps)
        await session.commit()
        mkt_ctx_raw = load_market_context_bundle(
            use_fixture=settings.use_fixture_data,
            allow_fixture_fallback=settings.allow_fixture_fallback,
            market=market_code,
        )
        mkt_ctx = MarketContextEngine().compute(
            bond_yield_10y=mkt_ctx_raw.get("bond_yield_10y"),
            bond_yield_history=mkt_ctx_raw.get("bond_yield_history") or [],
            index_code=mkt_ctx_raw.get("index_code"),
            index_name=mkt_ctx_raw.get("index_name"),
            index_pe_ttm=mkt_ctx_raw.get("index_pe_ttm"),
            index_pe_history=mkt_ctx_raw.get("index_pe_history") or [],
            industry_pe_percentile=mkt_ctx_raw.get("industry_pe_percentile"),
            stock_pe_percentile=val.pe_percentile,
            provider=mkt_ctx_raw.get("provider"),
            as_of=mkt_ctx_raw.get("as_of"),
        )
        market_context_ok = mkt_ctx.light != "insufficient"
        if not market_context_ok:
            degraded = True
            _step(steps, "MarketContext", "degraded", mkt_ctx.confidence)
        else:
            _step(steps, "MarketContext", "succeeded", f"light={mkt_ctx.light}")

        # U3: policy risk (curated pack)
        _step(steps, "PolicyRisk", "running")
        _set_steps(run, steps)
        await session.commit()
        policy_raw = load_policy_context(
            symbol=symbol,
            industry_code=industry_code,
            industry=industry,
        )
        policy = PolicyRiskEngine().compute(
            industry_code=policy_raw.get("industry_code"),
            industry=policy_raw.get("industry"),
            symbol=policy_raw.get("symbol"),
            events=policy_raw.get("events") or [],
            industry_assessed=bool(policy_raw.get("industry_assessed")),
            sensitive_industry=bool(policy_raw.get("sensitive_industry")),
        )
        policy_state_ok = policy.light != "unevaluated"
        if not policy_state_ok:
            degraded = True
            _step(steps, "PolicyRisk", "degraded", policy.light)
        else:
            _step(
                steps,
                "PolicyRisk",
                "succeeded",
                f"light={policy.light} events={len(policy.active_events)}",
            )

        # U4: history / cycle
        _step(steps, "HistoryEngine", "running")
        _set_steps(run, steps)
        await session.commit()
        profit_level = [
            (int(st["fiscal_year"]), float(st["net_profit_parent"]))
            for st in bundle.get("statements") or []
            if st.get("fiscal_year") is not None and st.get("net_profit_parent") is not None
        ]
        hist = HistoryEngine().compute(
            metrics,
            profit_level_series=profit_level,
            pe_history=market.get("pe_history") or [],
            current_pe=market.get("pe_ttm"),
            pe_percentile=val.pe_percentile,
            bond_yield_history=mkt_ctx_raw.get("bond_yield_history") or [],
            bond_yield_10y=mkt_ctx.bond_yield_10y,
            analogies=load_analogy_cards(industry_code=industry_code),
            industry_code=industry_code,
        )
        _step(
            steps,
            "HistoryEngine",
            "succeeded",
            f"phase={hist.cycle_phase} trap={hist.value_trap_flag}",
        )

        # U0: advisor readiness (before observation)
        fiscal_years = sorted(
            {
                int(st["fiscal_year"])
                for st in bundle.get("statements") or []
                if st.get("fiscal_year") is not None
            }
        )
        biz_subs = business.subscores or {}
        six_q_hits = int(biz_subs.get("six_q_hits") or 0)
        moat_doc_n = int((moat.subscores or {}).get("doc_evidence_count") or 0)
        if moat_doc_n == 0:
            moat_doc_n = count_moat_doc_evidence(moat.claims)
        veto_flag = bool(risk.veto or (governance.score is not None and governance.score < 25))
        readiness = evaluate_advisor_readiness(
            fiscal_year_count=len(fiscal_years),
            quality_overall=scores.overall,
            valuation_confidence=val.confidence,
            business_six_q_hits=six_q_hits,
            business_has_doc_evidence=business_has_document_uri(business.claims),
            moat_doc_evidence_count=moat_doc_n,
            veto=veto_flag,
            market_context_ok=market_context_ok,
            require_market_context=settings.require_market_context_for_advisor,
            policy_state_ok=policy_state_ok,
            require_policy_state=settings.require_policy_state_for_advisor,
        )
        readiness_payload = readiness.to_dict()
        inv_payload = inv.to_dict(advisor_ready=readiness.ready)

        # Observation (+ U2 market + U3 policy revisions, downgrade only)
        _step(steps, "ObservationRules", "running")
        _set_steps(run, steps)
        await session.commit()
        fin_red = any(
            r.dimension in ("财务", "资产负债") and r.level == "red" for r in risk.radar
        )
        missing_critical = market.get("close") is None or scores.overall is None
        obs = ObservationRulesEngine().compute(
            quality_overall=scores.overall,
            safety_margin_base=val.safety_margin_base,
            pe_percentile=val.pe_percentile,
            risk_level=risk.risk_level,
            veto=veto_flag,
            missing_critical=missing_critical,
            financial_or_leverage_red=fin_red,
            advisor_ready=readiness.ready,
            readiness_gaps=readiness_payload.get("gaps") or [],
            safety_margin_threshold=mkt_ctx.safety_margin_threshold,
        )
        obs = apply_market_context_revision(
            obs,
            light=mkt_ctx.light,
            rate_trend=mkt_ctx.rate_trend,
            index_pe_percentile=mkt_ctx.index_pe_percentile,
            advisor_ready=readiness.ready,
        )
        obs = apply_policy_risk_revision(
            obs,
            light=policy.light,
            advisor_ready=readiness.ready,
        )
        obs = apply_history_revision(
            obs,
            earnings_down_unconfirmed=hist.earnings_down_unconfirmed,
            value_trap_flag=hist.value_trap_flag,
            advisor_ready=readiness.ready,
        )

        # Evaluate falsifiers on current snapshot (for decision + optional downgrade)
        by_m = {m.metric_id: m for m in metrics}

        def _metric_vals(mid: str) -> list[float]:
            s = by_m.get(mid)
            if not s:
                return []
            return [float(p.value) for p in s.points if p.value is not None]

        roe_vals = _metric_vals("roe")
        ocf_vals = _metric_vals("ocf_to_ni")
        falsifier_rules = build_falsifiers(
            roe_last=roe_vals[-1] if roe_vals else None,
            roe_prev=roe_vals[-2] if len(roe_vals) >= 2 else None,
            ocf_to_ni=ocf_vals[-1] if ocf_vals else None,
            safety_margin_base=val.safety_margin_base,
            pe_percentile=val.pe_percentile,
            veto=veto_flag,
            risk_level=risk.risk_level,
        )
        falsifiers_payload = [r.to_dict() for r in falsifier_rules]
        falsifier_snap = {
            "roe_last": roe_vals[-1] if roe_vals else None,
            "roe_prev": roe_vals[-2] if len(roe_vals) >= 2 else None,
            "ocf_to_ni": ocf_vals[-1] if ocf_vals else None,
            "safety_margin_base": val.safety_margin_base,
            "pe_percentile": val.pe_percentile,
            "veto": veto_flag,
            "risk_level": risk.risk_level,
        }
        fired_now = evaluate_falsifiers(falsifier_rules, falsifier_snap)
        fired_payload = [
            {
                **f.to_dict(),
                "verdict_suggestion": falsifier_verdict_suggestion(f.rule_id),
            }
            for f in fired_now
        ]
        fired_ids = [f.rule_id for f in fired_now]
        obs = apply_falsifier_revision(
            obs, fired_rule_ids=fired_ids, advisor_ready=readiness.ready
        )
        _step(
            steps,
            "ObservationRules",
            "succeeded",
            f"{obs.verdict_code} ready={readiness.ready} mkt={mkt_ctx.light} pol={policy.light} hist={hist.cycle_phase}",
        )

        # U5 decision: expected return + position cap (may further downgrade)
        _step(steps, "DecisionEngine", "running")
        _set_steps(run, steps)
        await session.commit()
        by_sc = {s.name: s for s in val.scenarios}
        prelim = DecisionEngine().compute(
            verdict_code=obs.verdict_code,
            advisor_ready=readiness.ready,
            price=val.price,
            base_value=getattr(by_sc.get("base"), "value", None),
            bear_value=getattr(by_sc.get("bear"), "value", None),
            bull_value=getattr(by_sc.get("bull"), "value", None),
            risk_free=mkt_ctx.bond_yield_10y,
            market_light=mkt_ctx.light,
            policy_light=policy.light,
            risk_level=risk.risk_level,
            safety_margin_base=val.safety_margin_base,
            assumption_set_id=assumption_id,
            dcf_assumption_set_id=dcf_assumption_id,
            falsifiers_fired=fired_payload,
        )
        obs = apply_expected_return_revision(
            obs,
            meets_base_hurdle=prelim.meets_base_hurdle,
            advisor_ready=readiness.ready,
        )
        decision = DecisionEngine().compute(
            verdict_code=obs.verdict_code,
            advisor_ready=readiness.ready,
            price=val.price,
            base_value=getattr(by_sc.get("base"), "value", None),
            bear_value=getattr(by_sc.get("bear"), "value", None),
            bull_value=getattr(by_sc.get("bull"), "value", None),
            risk_free=mkt_ctx.bond_yield_10y,
            market_light=mkt_ctx.light,
            policy_light=policy.light,
            risk_level=risk.risk_level,
            safety_margin_base=val.safety_margin_base,
            assumption_set_id=assumption_id,
            dcf_assumption_set_id=dcf_assumption_id,
            falsifiers_fired=fired_payload,
        )
        _step(
            steps,
            "DecisionEngine",
            "succeeded",
            f"cap={decision.position_cap_pct:.0%} hurdle={decision.meets_base_hurdle}",
        )

        # Narrative (template; optional LLM)
        _step(steps, "Narrative", "running")
        _set_steps(run, steps)
        await session.commit()
        structured_snapshot = {
            "quality_overall": scores.overall,
            "valuation_score": val.valuation_score,
            "safety_margin_base": val.safety_margin_base,
            "pe_percentile": val.pe_percentile,
            "price": val.price,
            "risk_level": risk.risk_level,
            "observation": obs.text,
            "moat": moat.score,
            "investment_score": inv_payload.get("overall"),
            "advisor_ready": readiness.ready,
            "assessment_layer": readiness.layer,
            "market_light": mkt_ctx.light,
            "policy_light": policy.light,
            "cycle_phase": hist.cycle_phase,
            "position_cap_pct": decision.position_cap_pct,
            "meets_base_hurdle": decision.meets_base_hurdle,
        }
        all_src_claims = [
            *scores.claims,
            *val.claims,
            *dcf.claims,
            *risk.claims,
            *peer_result.claims,
            *moat.claims,
            *business.claims,
            *governance.claims,
            *competition.claims,
            *mkt_ctx.claims,
            *policy.claims,
            *hist.claims,
            *obs.claims,
            *decision.claims,
        ]
        narrative = try_llm_narrative(
            settings=settings,
            company_name=meta["name"],
            observation_text=obs.text,
            observation_code=obs.verdict_code,
            quality_overall=scores.overall,
            valuation_score=val.valuation_score,
            safety_margin_base=val.safety_margin_base,
            pe_percentile=val.pe_percentile,
            risk_level=risk.risk_level,
            source_claims=all_src_claims,
            structured_snapshot=structured_snapshot,
        )
        if narrative.degraded or narrative.source == "template":
            _step(
                steps,
                "Narrative",
                "degraded" if not settings.openai_api_key else "succeeded",
                narrative.source,
            )
        else:
            _step(steps, "Narrative", "succeeded", narrative.source)

        # Evidence
        _step(steps, "EvidenceCommit", "running")
        _set_steps(run, steps)
        await session.commit()

        provider = bundle.get("provider") or market.get("provider")
        for claim in [
            *scores.claims,
            *val.claims,
            *dcf.claims,
            *risk.claims,
            *peer_result.claims,
            *moat.claims,
            *business.claims,
            *governance.claims,
            *competition.claims,
            *mkt_ctx.claims,
            *policy.claims,
            *hist.claims,
            *obs.claims,
            *decision.claims,
        ]:
            _commit_claim(
                session,
                run_id=run.id,
                data_version_id=dv.id,
                claim=claim,
                provider=provider,
            )

        metrics_payload = [
            {
                "metric_id": m.metric_id,
                "name": m.name,
                "unit": m.unit,
                "points": [
                    {
                        "fiscal_year": p.fiscal_year,
                        "value": p.value,
                        "insufficient_data": p.insufficient_data,
                    }
                    for p in m.points
                ],
                "calc_trace": {
                    "formula": m.calc_trace.formula,
                    "inputs": m.calc_trace.inputs,
                    "outputs": m.calc_trace.outputs,
                },
            }
            for m in metrics
        ]

        narrative_payload = narrative_to_payload(narrative)
        suffix = run.id.hex[:8]

        def _remap_ids(bullets: list) -> list:
            out = []
            for b in bullets:
                ids = []
                for cid in b.get("claim_ids") or []:
                    ids.append(cid if ":" in cid else f"{cid}:{suffix}")
                out.append({**b, "claim_ids": ids})
            return out

        narrative_payload["why_track"] = _remap_ids(narrative_payload.get("why_track") or [])
        narrative_payload["why_wait"] = _remap_ids(narrative_payload.get("why_wait") or [])
        thesis = narrative_payload.get("thesis") or {}
        narrative_payload["thesis"] = {k: _remap_ids(v or []) for k, v in thesis.items()}

        def _dim_payload(dim) -> dict[str, Any]:
            return {
                "score": dim.score,
                "confidence": dim.confidence,
                "subscores": getattr(dim, "subscores", {}) or {},
            }

        run.result_payload = {
            "scores": {
                "profitability": scores.profitability,
                "growth": scores.growth,
                "cashflow": scores.cashflow,
                "balance_sheet": scores.balance_sheet,
                "overall": scores.overall,
                "confidence": scores.confidence,
            },
            "metrics": metrics_payload,
            "valuation": _valuation_payload(val),
            "dcf": dcf.to_dict(),
            "risk": _risk_payload(risk),
            "falsifiers": falsifiers_payload,
            "peers": {
                "industry": industry,
                "industry_code": industry_code,
                "peer_symbols": peer_symbols,
                "rows": peer_payload_rows,
                "self_ranks": peer_result.self_ranks,
            },
            "moat": _dim_payload(moat),
            "business": _dim_payload(business),
            "governance": _dim_payload(governance),
            "competition": _dim_payload(competition),
            "economic_persistence": (moat.subscores or {}).get("economic_persistence"),
            "market_context": mkt_ctx.to_dict(),
            "policy_risk": {
                **policy.to_dict(),
                "pack_version": policy_raw.get("pack_version"),
            },
            "history": hist.to_dict(),
            "decision": decision.to_dict(),
            "falsifiers_fired": fired_payload,
            "investment_score": inv_payload,
            "advisor_readiness": readiness_payload,
            "documents_meta": [
                {
                    "id": d.get("id"),
                    "doc_type": d.get("doc_type"),
                    "title": d.get("title"),
                    "source_uri": d.get("source_uri"),
                    "storage_uri": d.get("storage_uri"),
                    "as_of": d.get("as_of"),
                    "extract_status": d.get("extract_status"),
                    "page_count": d.get("page_count"),
                    "provider": d.get("provider"),
                    "excerpt": (d.get("excerpt") or "")[:400] or None,
                }
                for d in docs_meta
            ],
            "observation": {
                "verdict_code": obs.verdict_code,
                "text": obs.text,
                "confidence": obs.confidence,
                "reason_trace": obs.reason_trace,
                "advisor_ready": readiness.ready,
                "assessment_layer": readiness.layer,
            },
            "narrative": narrative_payload,
            "market_snapshot": {
                "as_of": market_as_of_d.isoformat(),
                "close": market.get("close"),
                "pe_ttm": market.get("pe_ttm"),
                "pb": market.get("pb"),
                "eps": market.get("eps"),
                "bps": market.get("bps"),
                "provider": market.get("provider"),
                "pe_history": market.get("pe_history") or [],
            },
            "price_history": market.get("price_history") or [],
            "assumption_set_id": assumption_id,
            "dcf_assumption_set_id": dcf_assumption_id,
            "missing_fields": missing,
            "company_name": meta["name"],
            "industry": industry,
            "industry_code": industry_code,
            "market": market_code,
            "currency": bundle.get("currency")
            or meta.get("currency")
            or ("USD" if market_code == "US" else "HKD" if market_code == "HK" else "CNY"),
            "data_as_of": as_of.isoformat(),
            "provider": bundle.get("provider") or market.get("provider"),
            "financial_provider": bundle.get("provider"),
            "market_provider": market.get("provider"),
            "provider_attempts": {
                "financial": fin_attempts,
                "market": mkt_attempts,
            },
            "sources": sources,
            "fixture_fallback": (bundle.get("provider") == "fixture_fallback")
            or (market.get("provider") == "fixture_fallback"),
        }

        _step(steps, "EvidenceCommit", "succeeded")
        _step(steps, "MarkRun", "succeeded")
        _set_steps(run, steps)
        run.status = "degraded" if degraded else "succeeded"
        run.engine_version = settings.engine_version
        run.updated_at = _now()
        await session.commit()
        logger.info("analysis run %s finished status=%s", run.id, run.status)

    except Exception as exc:  # noqa: BLE001
        logger.exception("analysis run %s failed", run_id)
        run = await session.get(AnalysisRun, run_id)
        if run:
            _step(steps, "MarkRun", "failed", str(exc))
            _set_steps(run, steps)
            run.status = "failed"
            run.error_code = "PIPELINE_ERROR"
            run.error_message = str(exc)
            run.updated_at = _now()
            await session.commit()


async def find_reusable_run(
    session: AsyncSession, symbol: str, engine_version: str
) -> AnalysisRun | None:
    sym = normalize_symbol(symbol)
    q = (
        select(AnalysisRun)
        .where(
            AnalysisRun.symbol == sym,
            AnalysisRun.engine_version == engine_version,
            AnalysisRun.status.in_(("succeeded", "degraded")),
        )
        .order_by(AnalysisRun.created_at.desc())
        .limit(1)
    )
    res = await session.execute(q)
    return res.scalar_one_or_none()


async def create_run(
    session: AsyncSession,
    symbol: str,
    force: bool = False,
    assumption_set_id: str | None = None,
    dcf_assumption_set_id: str | None = None,
) -> AnalysisRun:
    settings = get_settings()
    sym = normalize_symbol(symbol)

    if not force:
        existing = await find_reusable_run(session, sym, settings.engine_version)
        if existing is not None:
            # only reuse when assumption ids match (or both default)
            want_a = assumption_set_id or DEFAULT_ASSUMPTION_SET.assumption_set_id
            want_d = dcf_assumption_set_id or DCF_DEFAULT_V1.assumption_set_id
            if (existing.assumption_set_id or DEFAULT_ASSUMPTION_SET.assumption_set_id) == want_a and (
                existing.dcf_assumption_set_id or DCF_DEFAULT_V1.assumption_set_id
            ) == want_d:
                return existing

    hit = lookup_symbol(sym)
    hits = [hit] if hit else search_universe(sym, limit=1)
    if hits:
        h = hits[0]
        sym = h["symbol"]
        if await session.get(Company, h["symbol"]) is None:
            session.add(
                Company(
                    symbol=h["symbol"],
                    name=h["name"],
                    exchange=h.get("exchange"),
                    industry=h.get("industry"),
                    industry_code=h.get("industry_code"),
                    list_status=h.get("list_status", "L"),
                    is_financial=bool(h.get("is_financial")),
                )
            )
            await session.flush()
    elif await session.get(Company, sym) is None:
        session.add(
            Company(
                symbol=sym,
                name=sym.split(".")[0],
                exchange=sym.split(".")[-1] if "." in sym else None,
            )
        )
        await session.flush()

    run = AnalysisRun(
        id=uuid.uuid4(),
        symbol=sym,
        status="queued",
        engine_version=settings.engine_version,
        assumption_set_id=assumption_set_id or DEFAULT_ASSUMPTION_SET.assumption_set_id,
        dcf_assumption_set_id=dcf_assumption_set_id or DCF_DEFAULT_V1.assumption_set_id,
        steps=[{"name": n, "status": "queued", "message": None} for n in PIPELINE_STEPS],
    )
    session.add(run)
    await session.commit()
    await session.refresh(run)
    return run
