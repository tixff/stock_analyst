"""Industry map / peer resolution."""

from app.ingest.industry import (
    LIVE_INDUSTRY_BOARDS,
    SEED_INDUSTRY,
    industry_code_for_name,
    lookup_industry,
    peers_for,
)


def test_haitian_seed_peers():
    info = lookup_industry("603288")
    assert info is not None
    assert info["industry_code"] == "condiment"
    peers = peers_for("603288", limit=8, allow_live=False)
    assert peers[0] == "603288.SH"
    assert len(peers) >= 4
    assert "603027.SH" in peers or "600872.SH" in peers


def test_condiment_board_in_live_list():
    assert ("调味发酵品", "condiment") in LIVE_INDUSTRY_BOARDS
    assert "603288.SH" in SEED_INDUSTRY


def test_tcl_optical_seed_peers():
    info = lookup_industry("000100")
    assert info is not None
    assert info["industry_code"] == "optical_oe"
    peers = peers_for("000100", limit=8, allow_live=False)
    assert peers[0] == "000100.SZ"
    assert len(peers) >= 3
    assert "000725.SZ" in peers


def test_industry_code_for_name():
    assert industry_code_for_name("调味发酵品") == "condiment"
    assert industry_code_for_name("白酒") == "baijiu"
    assert industry_code_for_name("光学光电子") == "optical_oe"
    assert industry_code_for_name("自定义行业X").startswith("em_")
