#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Jian Project WebSocket 换票与握手 URL 准备。"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Optional, Tuple

from config import (
    Config,
    is_jian_project_url,
    normalize_jian_endpoint_mode,
    set_jian_endpoint_mode,
    jian_active_host,
    rewrite_jian_api_url,
    note_jian_connect_result,
)
from utils.logger import get_logger

logger = get_logger()


@dataclass
class JianConnectPrep:
    """Jian 握手准备结果。"""

    ok: bool
    connect_url: str = ""
    error: str = ""
    sleep_seconds: float = 0.0
    mode: str = "auto"


def jian_exchange_sync(
    login_key: str,
    refresh_token: str,
    refresh_expire_at: float,
    api_host: str,
) -> Tuple[bool, str, str]:
    """同步换取 Jian 访问令牌（供 to_thread 调用）。"""
    from utils.jian_credentials import get_jian_access_token

    return get_jian_access_token(
        login_key,
        persisted_refresh=refresh_token,
        persisted_refresh_expire_at=refresh_expire_at,
        api_host=api_host,
    )


async def prepare_jian_connect_url(url: str, source_name: str) -> JianConnectPrep:
    """按主备模式换票并返回实际握手 URL；失败时带重试间隔。"""
    if not is_jian_project_url(url or ""):
        return JianConnectPrep(ok=True, connect_url=url)

    ws_cfg = Config().ws_config
    mode = normalize_jian_endpoint_mode(getattr(ws_cfg, "jian_endpoint_mode", "auto"))
    set_jian_endpoint_mode(mode)
    active_host = jian_active_host(mode)
    connect_url = rewrite_jian_api_url(url, active_host)
    login_key = (getattr(ws_cfg, "jian_login_token", "") or "").strip()
    refresh_token = (getattr(ws_cfg, "jian_refresh_token", "") or "").strip()
    refresh_expire_at = float(getattr(ws_cfg, "jian_refresh_expire_at", 0) or 0)

    if not refresh_token and not login_key:
        logger.error(
            f"[{source_name}] 未配置 Jian 长期 Token，暂停连接"
            "（请在设置中粘贴邮件 lk_ 并点「连接」换取 180 天 Token）"
        )
        return JianConnectPrep(ok=False, sleep_seconds=30.0, mode=mode, error="no_token")

    try:
        from utils.jian_credentials import append_jian_ws_key, peek_jian_refresh_bundle

        ok, at_token, msg = await asyncio.to_thread(
            jian_exchange_sync,
            login_key,
            refresh_token,
            refresh_expire_at,
            active_host,
        )
        if not ok or not at_token:
            logger.error(f"[{source_name}] Jian 换取访问令牌失败: {msg}")
            note_jian_connect_result(False, mode)
            return JianConnectPrep(ok=False, sleep_seconds=15.0, mode=mode, error=str(msg or ""))

        new_rt, new_exp = peek_jian_refresh_bundle(refresh_token or login_key)
        if new_rt and new_rt != refresh_token:
            ws_cfg.jian_refresh_token = new_rt
            ws_cfg.jian_refresh_expire_at = float(new_exp or 0)
            ws_cfg.jian_login_token = ""
            try:
                Config().save_config()
                logger.info(f"[{source_name}] 已将 Jian 长期 Token 写入本地配置")
            except Exception as e_save:
                logger.warning(f"[{source_name}] 保存 Jian 长期 Token 失败: {e_save}")

        connect_url = append_jian_ws_key(connect_url, at_token)
        logger.info(f"[{source_name}] 已附带 Jian 访问令牌握手（{active_host}）")
        return JianConnectPrep(ok=True, connect_url=connect_url, mode=mode)
    except Exception as e:
        logger.error(f"[{source_name}] Jian 鉴权异常: {e}")
        return JianConnectPrep(ok=False, sleep_seconds=15.0, mode=mode, error=str(e))
