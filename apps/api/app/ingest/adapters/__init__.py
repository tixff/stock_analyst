"""Financial / market data adapters + failover chain."""

from app.ingest.adapters.chain import load_financial_bundle, load_market_bundle

__all__ = ["load_financial_bundle", "load_market_bundle"]
