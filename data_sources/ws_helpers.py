#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""WebSocket 管理器模块级辅助（有效期、重连退避、批量限流）。"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, TYPE_CHECKING

from config import Config
from utils.logger import get_logger
from utils.message_processor import warning_shock_validity_remaining_seconds

if TYPE_CHECKING:
    from data_sources.websocket_manager import WebSocketManager

logger = get_logger()

def _parsed_warning_still_valid(parsed_data: Dict[str, Any]) -> bool:
    """入口侧发震时间窗口校验（WebSocket 回调前丢弃过期预警）。"""
    if parsed_data.get("type") != "warning":
        return True
    rem = warning_shock_validity_remaining_seconds(parsed_data, Config().message_config)
    if rem is None:
        return True
    return rem > 0


def _invalid_status_http_code(exc: Exception) -> Optional[int]:
    """从 WebSocket 连接异常中提取 HTTP 状态码（用于重连退避策略）。"""
    code = getattr(exc, "status_code", None)
    if code is not None:
        try:
            return int(code)
        except (TypeError, ValueError):
            pass
    m = re.search(r"HTTP (\d+)", str(exc))
    if m:
        try:
            return int(m.group(1))
        except ValueError:
            pass
    return None


def _reconnect_wait_seconds(http_code: Optional[int], attempt: int) -> Optional[int]:
    """按 HTTP 状态码计算额外重连等待秒数；429/503/521 使用更长间隔。"""
    if http_code == 429:
        return min(300, 60 + attempt * 30)
    if http_code in (503, 521):
        return min(120, 30 + attempt * 15)
    return None


def _dispatch_parsed_message(
    manager: "WebSocketManager",
    parsed_data: Dict[str, Any],
    actual_source: str,
    ws_source_name: str,
) -> None:
    """校验预警有效期后，将解析结果通过回调下发至 GUI 层。

    过期预警仍下发（带 _ws_expired），供设置页记为「已解析」，但不进入展示队列。
    """
    if not _parsed_warning_still_valid(parsed_data):
        logger.debug(
            "[%s] 预警已过期，WebSocket 层丢弃展示: event_id=%s place=%s",
            actual_source,
            parsed_data.get("event_id"),
            parsed_data.get("place_name"),
        )
        expired = dict(parsed_data)
        expired["_ws_expired"] = True
        manager.message_callback(actual_source, expired)
        return
    msg_type = parsed_data.get("type", "unknown")
    logger.info(f"[{actual_source}] {msg_type}消息")
    manager.message_callback(actual_source, parsed_data)


def _apply_bulk_dispatch_limit(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """按性能模式限制 initial_all / alllist 等批量入队数量。"""
    if not items:
        return []
    try:
        from utils.memory_policy import limit_bulk_parsed_messages

        cfg = Config()
        mode = getattr(cfg.gui_config, "performance_mode", "standard")
        limited = limit_bulk_parsed_messages(items, mode)
        if len(limited) < len(items):
            logger.info(
                "批量快照已按性能模式限流: %d -> %d (mode=%s)",
                len(items),
                len(limited),
                mode,
            )
        return limited
    except Exception as e:
        logger.debug(f"批量限流失败，使用原始列表: {e}")
        return items


def _emit_bulk_parse_status(
    manager: "WebSocketManager",
    all_parsed: List[Dict[str, Any]],
    source_name: str,
) -> None:
    """
    批量快照：先为「全部」成功解析项记设置页「已解析」。

    性能模式限流只影响后续上屏/入队，不得把被裁掉的源永久留在「未解析」。
    """
    for parsed_data in all_parsed:
        if not parsed_data:
            continue
        status_msg = dict(parsed_data)
        status_msg["_parse_status_only"] = True
        actual_source = manager._get_source_name_from_data(parsed_data, source_name)
        manager.message_callback(actual_source, status_msg)
