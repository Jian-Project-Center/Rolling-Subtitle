#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""设置页：解析状态 / 自定义源状态标签刷新。"""
from __future__ import annotations

from utils.logger import get_logger
from gui.settings.ui_chrome import (
    _set_widget_style, STYLE_STATUS_CONNECTED, STYLE_STATUS_NEUTRAL,
)

logger = get_logger()

def update_parse_status_labels(win):
    """根据本会话实际解析记录刷新「已解析」；「已启用」仍跟开关。"""
    try:
        parent = win.parent()
        parsed_keys = set()
        if parent is not None and hasattr(parent, "get_parsed_status_keys"):
            try:
                parsed_keys = set(parent.get_parsed_status_keys() or [])
            except Exception:
                parsed_keys = set()
        mc = win.config.message_config
        for key, lbl in win.source_parse_labels.items():
            if not lbl:
                continue
            status_texts = win.source_status_texts.get(
                key, ("已解析", "未解析", "解析状态：已解析 / 未解析")
            )
            connected_text, disconnected_text, tooltip = status_texts
            lbl.setToolTip(tooltip)
            # 「已启用/未启用」表示开关；「已解析/未解析」表示本会话是否收到过可解析数据
            if connected_text == "已启用" or disconnected_text == "未启用":
                cb = win.source_vars.get(key) or getattr(win, f"{key}_cb", None)
                if cb is not None and hasattr(cb, "isChecked"):
                    enabled = bool(cb.isChecked())
                else:
                    enabled = bool(getattr(mc, key, False))
                if enabled:
                    lbl.setText(connected_text)
                    _set_widget_style(lbl, STYLE_STATUS_CONNECTED)
                else:
                    lbl.setText(disconnected_text)
                    _set_widget_style(lbl, STYLE_STATUS_NEUTRAL)
                continue
            if key in parsed_keys:
                lbl.setText(connected_text)
                _set_widget_style(lbl, STYLE_STATUS_CONNECTED)
            else:
                lbl.setText(disconnected_text)
                _set_widget_style(lbl, STYLE_STATUS_NEUTRAL)
    except Exception as e:
        logger.debug(f"更新解析状态标签失败: {e}")
    

def update_custom_source_status(win):
    """根据当前自定义数据源 URL 与主窗口 manager 更新状态标签。仅当在「高级」页且标签已创建时执行。"""
    if not win.isVisible():
        return
    if win.notebook.currentIndex() != win._advanced_tab_index:
        return
    if not hasattr(win, 'custom_source_status_label') or win.custom_source_status_label is None:
        return
    try:
        # 优先使用当前输入框中的 URL（未保存也可预览状态）
        if hasattr(win, 'advanced_vars') and 'custom_url_entry' in win.advanced_vars:
            url = (win.advanced_vars['custom_url_entry'].text() or "").strip()
        else:
            url = (win.config.custom_data_source_url or "").strip()
        if not url:
            win.custom_source_status_label.setText("状态：未配置")
            return
        parent = win.parent()
        if parent is None:
            win.custom_source_status_label.setText("状态：未连接")
            return
        low = url.lower()
        if low.startswith("http://") or low.startswith("https://"):
            http_mgr = getattr(parent, "data_sources", None) or {}
            poll_mgr = http_mgr.get("http_polling") if isinstance(http_mgr, dict) else None
            if poll_mgr is None or not hasattr(poll_mgr, "get_custom_source_status"):
                win.custom_source_status_label.setText("状态：未连接")
                return
            status = poll_mgr.get_custom_source_status(url)
            if status == "ok":
                win.custom_source_status_label.setText("状态：已连接")
            elif status == "error":
                win.custom_source_status_label.setText("状态：已断开")
            else:
                win.custom_source_status_label.setText("状态：未连接")
            return
        if low.startswith("ws://") or low.startswith("wss://"):
            state_map = {}
            if hasattr(parent, "get_data_source_status"):
                state_map = parent.get_data_source_status() or {}
            state = state_map.get(url, "unconnected")
            if state == "connected":
                win.custom_source_status_label.setText("状态：已连接")
            elif state == "connecting":
                win.custom_source_status_label.setText("状态：重连中")
            elif state == "disconnected":
                win.custom_source_status_label.setText("状态：已断开")
            else:
                win.custom_source_status_label.setText("状态：未连接")
            return
        win.custom_source_status_label.setText("状态：未连接")
    except Exception as e:
        logger.debug(f"更新自定义数据源状态失败: {e}")
        if hasattr(win, 'custom_source_status_label') and win.custom_source_status_label is not None:
            win.custom_source_status_label.setText("状态：未连接")
    
