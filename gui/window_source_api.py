#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""主窗：数据源状态查询与 Wolfx 手动查询。"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Set, Tuple

from config import WOLFX_ALL_EEW_URL
from utils.logger import get_logger

logger = get_logger()

def send_websocket_message(win, url: str, message: str):
    """
    发送消息到WebSocket连接
    
    Args:
        url: WebSocket URL
        message: 要发送的消息（字符串或JSON字符串）
        
    Returns:
        bool: 是否发送成功
    """
    try:
        if not win.ws_manager:
            logger.warning("WebSocket管理器未初始化")
            return False
        
        return win.ws_manager.send_message(url, message)
    except Exception as e:
        logger.error(f"发送WebSocket消息失败: {e}")
        return False
def get_data_source_status(win):
    """
    获取各数据源连接状态，供设置窗口显示。
    返回 Dict[url, state]，state: connected / connecting / disconnected / unconnected。
    """
    result: Dict[str, str] = {}
    try:
        if win.ws_manager and hasattr(win.ws_manager, 'get_connection_status'):
            result.update(win.ws_manager.get_connection_status())
    except Exception as e:
        logger.debug(f"获取数据源连接状态失败: {e}")
    return result
def get_parsed_status_keys(win):
    """返回本会话已成功解析过的设置页状态键集合。"""
    return set(win._parsed_status_keys)
def get_whews_cea_auth_status(win):
    """返回 WeJet CEA App 鉴权状态：(none|pending|ok|failed, message)。"""
    try:
        if win.ws_manager and hasattr(win.ws_manager, "get_whews_cea_auth_status"):
            return win.ws_manager.get_whews_cea_auth_status()
    except Exception as e:
        logger.debug(f"获取 CEA App 鉴权状态失败: {e}")
    return ("none", "")
def _mark_source_parsed(win, source_name: str, parsed_data: Optional[Dict[str, Any]],):
    """记录本会话已成功解析的数据源状态键。"""
    try:
        for key in win._resolve_parse_status_keys(source_name, parsed_data):
            win._parsed_status_keys.add(key)
    except Exception as e:
        logger.debug(f"记录解析状态失败: {e}")
def get_data_source_health_snapshot(win):
    """获取数据源健康状态快照（供设置页/状态页展示）"""
    try:
        if win.ws_manager and hasattr(win.ws_manager, "get_health_status"):
            return win.ws_manager.get_health_status()
    except Exception as e:
        logger.debug(f"获取数据源健康状态失败: {e}")
    return {}
def send_wolfx_manual_query(win, command: str):
    """
    发送 Wolfx all_eew 手动查询指令（query_sceew/query_jmaeew/.../query_cenceqlist 等）。

    Args:
        command: 查询指令字符串

    Returns:
        bool: 是否已成功加入发送队列
    """
    cmd = (command or "").strip().lower()
    allowed = {
        "query_sceew",
        "query_jmaeew",
        "query_fjeew",
        "query_cqeew",
        "query_cenceew",
        "query_cenceqlist",
        "query_jmaeqlist",
    }
    if cmd not in allowed:
        logger.warning(f"不支持的 Wolfx 查询指令: {command}")
        return False
    wolfx_url = WOLFX_ALL_EEW_URL
    return win.send_websocket_message(wolfx_url, cmd)
