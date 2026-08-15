from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy import JSON, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class Company(Base):
    __tablename__ = "companies"

    symbol: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    exchange: Mapped[str | None] = mapped_column(String(16))
    industry: Mapped[str | None] = mapped_column(String(64))
    industry_code: Mapped[str | None] = mapped_column(String(64), index=True)
    list_status: Mapped[str | None] = mapped_column(String(16), default="L")
    is_financial: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    data_versions: Mapped[list["DataVersion"]] = relationship(back_populates="company")
    documents: Mapped[list["Document"]] = relationship(back_populates="company")


class DataVersion(Base):
    __tablename__ = "data_versions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    symbol: Mapped[str] = mapped_column(ForeignKey("companies.symbol"), index=True)
    as_of: Mapped[date] = mapped_column(Date, nullable=False)
    sources: Mapped[list] = mapped_column(JSON, default=list)
    completeness: Mapped[dict] = mapped_column(JSON, default=dict)
    missing_fields: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    company: Mapped["Company"] = relationship(back_populates="data_versions")
    statements: Mapped[list["FinancialStatement"]] = relationship(back_populates="data_version")
    market_snapshot: Mapped["MarketSnapshot | None"] = relationship(
        back_populates="data_version", uselist=False
    )


class FinancialStatement(Base):
    __tablename__ = "financial_statements"
    __table_args__ = (UniqueConstraint("data_version_id", "fiscal_year", name="uq_dv_year"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    data_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("data_versions.id"), index=True)
    fiscal_year: Mapped[int] = mapped_column(Integer, nullable=False)
    statement_type: Mapped[str] = mapped_column(String(32), default="consolidated")
    currency: Mapped[str] = mapped_column(String(8), default="CNY")
    line_items: Mapped[dict] = mapped_column(JSON, default=dict)
    provider: Mapped[str | None] = mapped_column(String(32))
    source_uri: Mapped[str | None] = mapped_column(Text)

    data_version: Mapped["DataVersion"] = relationship(back_populates="statements")


class MarketSnapshot(Base):
    __tablename__ = "market_snapshots"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    data_version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("data_versions.id"), unique=True, index=True
    )
    as_of: Mapped[date] = mapped_column(Date, nullable=False)
    close: Mapped[float | None] = mapped_column(Float)
    pe_ttm: Mapped[float | None] = mapped_column(Float)
    pb: Mapped[float | None] = mapped_column(Float)
    eps: Mapped[float | None] = mapped_column(Float)
    bps: Mapped[float | None] = mapped_column(Float)
    market_cap: Mapped[float | None] = mapped_column(Float)
    total_shares: Mapped[float | None] = mapped_column(Float)
    pe_history: Mapped[list] = mapped_column(JSON, default=list)
    pb_history: Mapped[list] = mapped_column(JSON, default=list)
    provider: Mapped[str | None] = mapped_column(String(32))
    payload: Mapped[dict] = mapped_column(JSON, default=dict)

    data_version: Mapped["DataVersion"] = relationship(back_populates="market_snapshot")


class AnalysisRun(Base):
    __tablename__ = "analysis_runs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    symbol: Mapped[str] = mapped_column(ForeignKey("companies.symbol"), index=True)
    data_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("data_versions.id"), nullable=True
    )
    assumption_set_id: Mapped[str | None] = mapped_column(String(64))
    dcf_assumption_set_id: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(32), default="queued", index=True)
    engine_version: Mapped[str] = mapped_column(String(32))
    steps: Mapped[list] = mapped_column(JSON, default=list)
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_message: Mapped[str | None] = mapped_column(Text)
    result_payload: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Claim(Base):
    __tablename__ = "claims"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("analysis_runs.id"), index=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[str] = mapped_column(String(32), nullable=False)
    section: Mapped[str] = mapped_column(String(64), default="financials")
    dashboard_slot: Mapped[str | None] = mapped_column(String(64))
    evidence_ids: Mapped[list] = mapped_column(JSON, default=list)
    calc_trace: Mapped[dict | None] = mapped_column(JSON)
    metric_id: Mapped[str | None] = mapped_column(String(64))


class Evidence(Base):
    __tablename__ = "evidences"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("analysis_runs.id"), index=True)
    data_version_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("data_versions.id"))
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    source_uri: Mapped[str | None] = mapped_column(Text)
    provider: Mapped[str | None] = mapped_column(String(32))
    page: Mapped[int | None] = mapped_column(Integer)


class Document(Base):
    """Annual report / notice metadata + extract status (V2.0)."""

    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    symbol: Mapped[str] = mapped_column(ForeignKey("companies.symbol"), index=True)
    doc_type: Mapped[str] = mapped_column(String(32), default="notice")
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    source_uri: Mapped[str | None] = mapped_column(Text)
    storage_uri: Mapped[str | None] = mapped_column(Text)
    as_of: Mapped[date | None] = mapped_column(Date)
    content_hash: Mapped[str | None] = mapped_column(String(64))
    excerpt: Mapped[str | None] = mapped_column(Text)
    text_preview: Mapped[str | None] = mapped_column(Text)
    page_count: Mapped[int | None] = mapped_column(Integer)
    extract_status: Mapped[str | None] = mapped_column(String(16))  # queued|ok|failed
    provider: Mapped[str | None] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    company: Mapped["Company"] = relationship(back_populates="documents")


class AssumptionSetRow(Base):
    """User / system assumption sets (V1.1)."""

    __tablename__ = "assumption_sets"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    label: Mapped[str] = mapped_column(String(128), nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)  # exit_pe | dcf
    notes: Mapped[str | None] = mapped_column(Text)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    readonly: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class WatchlistItem(Base):
    __tablename__ = "watchlist_items"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    symbol: Mapped[str] = mapped_column(ForeignKey("companies.symbol"), unique=True, index=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Alert(Base):
    __tablename__ = "alerts"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    symbol: Mapped[str] = mapped_column(ForeignKey("companies.symbol"), index=True)
    rule_id: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(16), default="open", index=True)  # open | ack
    message: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    claim_ids: Mapped[list] = mapped_column(JSON, default=list)
    run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("analysis_runs.id"), nullable=True)
    fired_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
