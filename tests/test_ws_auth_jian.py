#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Jian WebSocket 换票辅助单测（mock transport）。"""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

import pytest

from data_sources.ws_auth_jian import (
    JianConnectPrep,
    jian_exchange_sync,
    prepare_jian_connect_url,
)


def test_jian_exchange_sync_passes_host():
    with patch("utils.jian_credentials.get_jian_access_token") as m:
        m.return_value = (True, "at_test", "ok")
        ok, token, msg = jian_exchange_sync("lk_x", "rt_y", 1.0, "api.example")
        assert ok is True
        assert token == "at_test"
        assert msg == "ok"
        m.assert_called_once()
        kwargs = m.call_args.kwargs
        assert kwargs.get("api_host") == "api.example"
        assert kwargs.get("persisted_refresh") == "rt_y"


@pytest.mark.asyncio
async def test_prepare_jian_non_jian_url_passthrough():
    prep = await prepare_jian_connect_url("wss://example.com/ws", "x")
    assert isinstance(prep, JianConnectPrep)
    assert prep.ok is True
    assert prep.connect_url == "wss://example.com/ws"


@pytest.mark.asyncio
async def test_prepare_jian_missing_token_waits():
    fake_cfg = SimpleNamespace(
        ws_config=SimpleNamespace(
            jian_endpoint_mode="auto",
            jian_login_token="",
            jian_refresh_token="",
            jian_refresh_expire_at=0,
        )
    )
    with patch("data_sources.ws_auth_jian.Config", return_value=fake_cfg), patch(
        "data_sources.ws_auth_jian.is_jian_project_url", return_value=True
    ), patch(
        "data_sources.ws_auth_jian.normalize_jian_endpoint_mode", return_value="auto"
    ), patch(
        "data_sources.ws_auth_jian.set_jian_endpoint_mode"
    ), patch(
        "data_sources.ws_auth_jian.jian_active_host", return_value="host"
    ), patch(
        "data_sources.ws_auth_jian.rewrite_jian_api_url", return_value="wss://host/ws"
    ):
        prep = await prepare_jian_connect_url("wss://sismotide.top/ws", "jian")
        assert prep.ok is False
        assert prep.sleep_seconds == 30.0
        assert prep.error == "no_token"
