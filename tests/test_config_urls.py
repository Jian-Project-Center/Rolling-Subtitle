#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Jian / WeJet 主机与 URL 规范化。"""

from __future__ import annotations

import pytest

from config import (
    JIAN_API_HOST_BACKUP,
    JIAN_API_HOST_PRIMARY,
    JIAN_ENDPOINT_MODE_AUTO,
    JIAN_ENDPOINT_MODE_BACKUP,
    JIAN_ENDPOINT_MODE_PRIMARY,
    WHEWS_ENDPOINT_MODE_AUTO,
    WHEWS_ENDPOINT_MODE_BACKUP,
    WHEWS_ENDPOINT_MODE_PRIMARY,
    WHEWS_HOST_BACKUP,
    WHEWS_HOST_PRIMARY,
    jian_active_host,
    normalize_jian_endpoint_mode,
    normalize_whews_endpoint_mode,
    note_jian_connect_result,
    note_whews_connect_result,
    rewrite_jian_api_url,
    rewrite_whews_api_url,
    set_jian_endpoint_mode,
    set_whews_endpoint_mode,
    whews_active_host,
)


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("auto", WHEWS_ENDPOINT_MODE_AUTO),
        ("", WHEWS_ENDPOINT_MODE_AUTO),
        ("primary", WHEWS_ENDPOINT_MODE_PRIMARY),
        ("main", WHEWS_ENDPOINT_MODE_PRIMARY),
        ("backup", WHEWS_ENDPOINT_MODE_BACKUP),
        ("bak", WHEWS_ENDPOINT_MODE_BACKUP),
        ("PRIMARY", WHEWS_ENDPOINT_MODE_PRIMARY),
    ],
)
def test_normalize_whews_endpoint_mode(raw, expected):
    assert normalize_whews_endpoint_mode(raw) == expected


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("auto", JIAN_ENDPOINT_MODE_AUTO),
        ("primary", JIAN_ENDPOINT_MODE_PRIMARY),
        ("backup", JIAN_ENDPOINT_MODE_BACKUP),
        ("secondary", JIAN_ENDPOINT_MODE_BACKUP),
        ("junk", JIAN_ENDPOINT_MODE_AUTO),
    ],
)
def test_normalize_jian_endpoint_mode(raw, expected):
    assert normalize_jian_endpoint_mode(raw) == expected


def test_rewrite_whews_api_url_swaps_host():
    src = f"wss://{WHEWS_HOST_PRIMARY}/ws/all"
    out = rewrite_whews_api_url(src, WHEWS_HOST_BACKUP)
    assert WHEWS_HOST_BACKUP in out
    assert WHEWS_HOST_PRIMARY not in out
    assert out.endswith("/ws/all")


def test_rewrite_jian_api_url_swaps_host():
    src = f"wss://{JIAN_API_HOST_PRIMARY}/all"
    out = rewrite_jian_api_url(src, JIAN_API_HOST_BACKUP)
    assert JIAN_API_HOST_BACKUP in out
    assert JIAN_API_HOST_PRIMARY not in out


def test_whews_active_host_modes():
    set_whews_endpoint_mode("primary")
    assert whews_active_host("primary") == WHEWS_HOST_PRIMARY
    set_whews_endpoint_mode("backup")
    assert whews_active_host("backup") == WHEWS_HOST_BACKUP


def test_jian_active_host_modes():
    set_jian_endpoint_mode("primary")
    assert jian_active_host("primary") == JIAN_API_HOST_PRIMARY
    set_jian_endpoint_mode("backup")
    assert jian_active_host("backup") == JIAN_API_HOST_BACKUP


def test_whews_auto_failover_after_streak():
    # primary 会重置 streak 与活动主机；之后以 auto 统计失败
    set_whews_endpoint_mode("primary")
    assert whews_active_host("auto") == WHEWS_HOST_PRIMARY
    note_whews_connect_result(False, "auto")
    note_whews_connect_result(False, "auto")
    assert whews_active_host("auto") == WHEWS_HOST_PRIMARY
    note_whews_connect_result(False, "auto")
    assert whews_active_host("auto") == WHEWS_HOST_BACKUP


def test_jian_auto_failover_after_streak():
    set_jian_endpoint_mode("primary")
    assert jian_active_host("auto") == JIAN_API_HOST_PRIMARY
    note_jian_connect_result(False, "auto")
    note_jian_connect_result(False, "auto")
    assert jian_active_host("auto") == JIAN_API_HOST_PRIMARY
    note_jian_connect_result(False, "auto")
    assert jian_active_host("auto") == JIAN_API_HOST_BACKUP
