#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""互斥与主源规范化：行为锁测。"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from config import (
    DATA_PROVIDER_CAPQHT,
    DATA_PROVIDER_EQSC,
    DATA_PROVIDER_JIAN,
    DATA_PROVIDER_WHEWS,
    enforce_jma_report_mutex,
    enforce_weather_source_mutex,
    normalize_data_provider,
    sync_weather_source_to_provider,
)


def _weather_cfg(**kwargs):
    base = {
        "jian_parse_weather": False,
        "whews_parse_weatheralarm": False,
    }
    base.update(kwargs)
    return SimpleNamespace(**base)


def _jma_cfg(**kwargs):
    base = {
        "jian_parse_jma": False,
        "whews_parse_jma": False,
        "capqht_parse_jma_report": False,
        "eqsc_parse_jma_report": False,
        "p2pquake_parse_551": False,
    }
    base.update(kwargs)
    return SimpleNamespace(**base)


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("jian", DATA_PROVIDER_JIAN),
        ("JianProject", DATA_PROVIDER_JIAN),
        ("jian_project", DATA_PROVIDER_JIAN),
        ("sismotide", DATA_PROVIDER_JIAN),
        ("whews", DATA_PROVIDER_WHEWS),
        ("capqht", DATA_PROVIDER_CAPQHT),
        ("capquake", DATA_PROVIDER_CAPQHT),
        ("eqsc", DATA_PROVIDER_EQSC),
        ("equake", DATA_PROVIDER_EQSC),
        ("equake.top", DATA_PROVIDER_EQSC),
        ("", DATA_PROVIDER_JIAN),
        ("unknown", DATA_PROVIDER_JIAN),
        (None, DATA_PROVIDER_JIAN),
    ],
)
def test_normalize_data_provider(raw, expected):
    assert normalize_data_provider(raw) == expected


def test_weather_mutex_single_ok():
    cfg = _weather_cfg(jian_parse_weather=True)
    assert enforce_weather_source_mutex(cfg) == "jian"
    assert cfg.jian_parse_weather is True
    assert cfg.whews_parse_weatheralarm is False


def test_weather_mutex_conflict_prefer():
    cfg = _weather_cfg(jian_parse_weather=True, whews_parse_weatheralarm=True)
    keep = enforce_weather_source_mutex(cfg, prefer="whews")
    assert keep == "whews"
    assert cfg.jian_parse_weather is False
    assert cfg.whews_parse_weatheralarm is True


def test_weather_mutex_conflict_default_first():
    cfg = _weather_cfg(jian_parse_weather=True, whews_parse_weatheralarm=True)
    keep = enforce_weather_source_mutex(cfg, prefer="")
    assert keep == "jian"
    assert cfg.jian_parse_weather is True
    assert cfg.whews_parse_weatheralarm is False


def test_sync_weather_to_whews_when_any_on():
    cfg = _weather_cfg(jian_parse_weather=True)
    assert sync_weather_source_to_provider(cfg, DATA_PROVIDER_WHEWS) == "whews"
    assert cfg.whews_parse_weatheralarm is True
    assert cfg.jian_parse_weather is False


def test_sync_weather_to_jian_when_any_on():
    cfg = _weather_cfg(whews_parse_weatheralarm=True)
    assert sync_weather_source_to_provider(cfg, "jian") == "jian"
    assert cfg.jian_parse_weather is True
    assert cfg.whews_parse_weatheralarm is False


def test_sync_weather_both_off_stays_off():
    cfg = _weather_cfg()
    assert sync_weather_source_to_provider(cfg, DATA_PROVIDER_JIAN) == ""
    assert cfg.jian_parse_weather is False
    assert cfg.whews_parse_weatheralarm is False


def test_sync_weather_capqht_closes_both():
    cfg = _weather_cfg(jian_parse_weather=True, whews_parse_weatheralarm=True)
    assert sync_weather_source_to_provider(cfg, DATA_PROVIDER_CAPQHT) == ""
    assert cfg.jian_parse_weather is False
    assert cfg.whews_parse_weatheralarm is False


def test_sync_weather_eqsc_closes_both():
    cfg = _weather_cfg(jian_parse_weather=True, whews_parse_weatheralarm=True)
    assert sync_weather_source_to_provider(cfg, DATA_PROVIDER_EQSC) == ""
    assert cfg.jian_parse_weather is False
    assert cfg.whews_parse_weatheralarm is False


def test_sync_weather_capqht_then_restore_to_jian():
    """切到 CAPQHT 会暂关勾选，但切回 Jian/Whews 时应按意向恢复。"""
    cfg = _weather_cfg(jian_parse_weather=True)
    assert sync_weather_source_to_provider(cfg, DATA_PROVIDER_CAPQHT) == ""
    assert cfg.jian_parse_weather is False
    assert getattr(cfg, "_weather_wanted", False) is True
    assert sync_weather_source_to_provider(cfg, DATA_PROVIDER_JIAN) == "jian"
    assert cfg.jian_parse_weather is True
    assert cfg.whews_parse_weatheralarm is False


def test_sync_weather_eqsc_then_restore_to_jian():
    cfg = _weather_cfg(jian_parse_weather=True)
    assert sync_weather_source_to_provider(cfg, DATA_PROVIDER_EQSC) == ""
    assert getattr(cfg, "_weather_wanted", False) is True
    assert sync_weather_source_to_provider(cfg, DATA_PROVIDER_JIAN) == "jian"
    assert cfg.jian_parse_weather is True


def test_sync_weather_capqht_then_restore_to_whews():
    cfg = _weather_cfg(whews_parse_weatheralarm=True)
    assert sync_weather_source_to_provider(cfg, DATA_PROVIDER_CAPQHT) == ""
    assert sync_weather_source_to_provider(cfg, DATA_PROVIDER_WHEWS) == "whews"
    assert cfg.whews_parse_weatheralarm is True
    assert cfg.jian_parse_weather is False


def test_sync_weather_explicit_wanted_false_stays_off():
    cfg = _weather_cfg(jian_parse_weather=True)
    sync_weather_source_to_provider(cfg, DATA_PROVIDER_CAPQHT)
    assert sync_weather_source_to_provider(
        cfg, DATA_PROVIDER_JIAN, weather_wanted=False
    ) == ""
    assert cfg.jian_parse_weather is False


def test_jma_mutex_prefer_main():
    cfg = _jma_cfg(jian_parse_jma=True, p2pquake_parse_551=True)
    assert enforce_jma_report_mutex(cfg, prefer="main") == "main"
    assert cfg.p2pquake_parse_551 is False
    assert cfg.jian_parse_jma is True


def test_jma_mutex_prefer_main_eqsc():
    cfg = _jma_cfg(eqsc_parse_jma_report=True, p2pquake_parse_551=True)
    assert enforce_jma_report_mutex(cfg, prefer="main") == "main"
    assert cfg.p2pquake_parse_551 is False
    assert cfg.eqsc_parse_jma_report is True


def test_jma_mutex_prefer_p2p():
    cfg = _jma_cfg(whews_parse_jma=True, p2pquake_parse_551=True)
    assert enforce_jma_report_mutex(cfg, prefer="p2p") == "p2p"
    assert cfg.p2pquake_parse_551 is True
    assert cfg.whews_parse_jma is False


def test_jma_mutex_only_p2p():
    cfg = _jma_cfg(p2pquake_parse_551=True)
    assert enforce_jma_report_mutex(cfg) == "p2p"


def test_jma_mutex_neither():
    cfg = _jma_cfg()
    assert enforce_jma_report_mutex(cfg) == ""
