#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""典型入站 JSON → adapter 解析字段锁。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _load(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_jian_jma_eew_fixture():
    from adapters.jian_project_adapter import JianProjectAdapter

    raw = _load("jian_jma_eew.json")
    adapter = JianProjectAdapter("jian", "wss://api.sismotide.top/all")
    adapter._enabled_internals = lambda: {"jma"}  # type: ignore[method-assign]
    parsed = adapter.parse(raw)
    assert parsed is not None
    assert parsed["type"] == "warning"
    assert parsed["source_type"] == "jma"
    assert parsed["jian"] is True
    assert parsed["event_id"] == "fixture-jma-eew-001"
    assert parsed["magnitude"] == pytest.approx(5.4)
    assert parsed["place_name"]
    assert "shock_time" in parsed


def test_jian_cenc_list_fixture():
    from adapters.jian_project_adapter import JianProjectAdapter

    raw = _load("jian_cenc_list.json")
    adapter = JianProjectAdapter("jian", "wss://api.sismotide.top/all")
    adapter._enabled_internals = lambda: {"cenc"}  # type: ignore[method-assign]
    items = adapter.parse_all_sources(raw)
    assert len(items) >= 1
    parsed = items[0]
    assert parsed["type"] == "report"
    assert parsed["source_type"] == "cenc"
    assert parsed["jian"] is True
    assert parsed["magnitude"] == pytest.approx(4.2)
    assert "汶川" in parsed["place_name"] or parsed["place_name"]


def test_p2pquake_tsunami_552_fixture():
    from adapters.p2pquake_tsunami_adapter import P2PQuakeTsunamiAdapter

    raw = _load("p2pquake_tsunami_552.json")
    adapter = P2PQuakeTsunamiAdapter("p2pquake_tsunami", "https://api.p2pquake.net/v2/history")
    parsed = adapter.parse(raw)
    assert parsed is not None
    assert parsed["type"] == "report"
    assert parsed["source_type"] == "p2pquake_tsunami"
    assert parsed["is_tsunami"] is True
    assert parsed["event_id"] == "fixture-p2p-tsunami-001"
    assert parsed["place_name"]
