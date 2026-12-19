#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""数据源状态标签页与健康卡片。"""
from __future__ import annotations

import datetime
from typing import Any, Dict, List, Optional, Tuple

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame, QSizePolicy,
)
from PyQt5.QtCore import Qt

from config import (
    is_jian_project_url,
    jian_active_host,
    JIAN_API_HOST_PRIMARY,
    JIAN_API_HOST_BACKUP,
    WHEWS_HOST_PRIMARY,
    WHEWS_HOST_BACKUP,
    is_whews_url,
    is_whews_dedicated_endpoint,
    whews_active_host,
)
from utils.logger import get_logger

logger = get_logger()


def _ui():
    from gui.settings import window as w
    return w


def _styles():
    """取 window 样式/工具（供非 build 辅助函数使用）。"""
    return _ui()


def build(win) -> None:
    """创建数据源状态标签页（紧凑：数据源 + 状态 + 分钟条）"""
    w = _ui()
    _FittingScrollArea = w._FittingScrollArea
    _prepare_scroll_body = w._prepare_scroll_body
    _set_widget_style = w._set_widget_style
    COLOR_PAGE_BG = w.COLOR_PAGE_BG
    COLOR_TEXT = w.COLOR_TEXT
    STYLE_HINT = w.STYLE_HINT
    MARGIN_TAB = w.MARGIN_TAB

    scroll_area = _FittingScrollArea()
    _set_widget_style(scroll_area, f"QScrollArea {{ border: none; background: {COLOR_PAGE_BG}; }}")
    container = QWidget()
    _prepare_scroll_body(container)
    layout = QVBoxLayout(container)
    layout.setContentsMargins(MARGIN_TAB, MARGIN_TAB, MARGIN_TAB, MARGIN_TAB)
    layout.setSpacing(12)

    title = QLabel("服务器状态")
    _set_widget_style(title, f"font-size: 20px; font-weight: bold; color: {COLOR_TEXT};")
    layout.addWidget(title)

    hint = QLabel("每分钟记录一次，最多保留最近 60 分钟")
    hint.setWordWrap(True)
    _set_widget_style(hint, STYLE_HINT)
    layout.addWidget(hint)

    win.data_source_status_cards_container = QWidget()
    win.data_source_status_cards_layout = QVBoxLayout(win.data_source_status_cards_container)
    win.data_source_status_cards_layout.setContentsMargins(0, 6, 0, 0)
    win.data_source_status_cards_layout.setSpacing(10)
    layout.addWidget(win.data_source_status_cards_container)
    layout.addStretch()

    scroll_area.setWidget(container)
    win.notebook.addTab(scroll_area, "数据源状态")


def _format_ts(win, value: Any) -> str:
    """将 Unix 时间戳格式化为可读日期时间字符串。"""
    try:
        ts = float(value or 0)
        if ts <= 0:
            return "-"
        return datetime.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return "-"


def _status_chip_text(win, connection_state: str, heartbeat_state: str) -> str:
    """根据连接与心跳状态返回状态芯片展示文案。"""
    if connection_state == "connected" and heartbeat_state != "timeout":
        return "正常"
    if connection_state == "connecting":
        return "重连中"
    if connection_state == "disconnected":
        return "断开"
    if connection_state == "unconnected":
        return "未连接"
    if heartbeat_state == "timeout":
        return "心跳超时"
    return "未连接"


def _status_chip_color(win, connection_state: str, heartbeat_state: str) -> str:
    """根据连接与心跳状态返回状态芯片背景色（十六进制）。"""
    if connection_state == "connected" and heartbeat_state != "timeout":
        return "#2ECC71"
    if connection_state == "connecting":
        return "#F39C12"
    if connection_state == "unconnected":
        return "#95A5A6"
    if connection_state == "disconnected":
        return "#E74C3C"
    if heartbeat_state == "timeout":
        return "#E74C3C"
    return "#95A5A6"


def _build_health_strip_widget(win, minute_bars: List[bool]) -> Tuple[QWidget, List[QFrame]]:
    """构建近 60 分钟健康度条带，并返回条带控件与各分钟块以便原地刷新。"""
    strip = QWidget()
    row = QHBoxLayout(strip)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(2)
    total = 60
    padded: List[Any] = ([None] * max(0, total - len(minute_bars))) + minute_bars[-total:]
    bars: List[QFrame] = []
    for ok in padded:
        bar = QFrame(strip)
        bar.setFixedSize(5, 14)
        win._apply_health_bar_style(bar, ok)
        row.addWidget(bar)
        bars.append(bar)
    row.addStretch()
    return strip, bars


def _apply_health_bar_style(bar: QFrame, ok: Any) -> None:
    """仅在状态变化时更新分钟块样式，减少无效 setStyleSheet。"""
    _set_widget_style = _styles()._set_widget_style
    state = True if ok is True else (False if ok is False else None)
    if getattr(bar, "_ok_state", object()) == state:
        return
    bar._ok_state = state
    if state is True:
        _set_widget_style(bar, "background: #2ECC71; border-radius: 2px;")
    elif state is False:
        _set_widget_style(bar, "background: #E74C3C; border-radius: 2px;")
    else:
        _set_widget_style(bar, "background: #DDE2E6; border-radius: 2px;")


def _refresh_health_strip_bars(win, bars: List[QFrame], minute_bars: List[Any]) -> None:
    """原地刷新 60 分钟健康度条带颜色。"""
    total = 60
    padded: List[Any] = ([None] * max(0, total - len(minute_bars))) + list(minute_bars)[-total:]
    for bar, ok in zip(bars, padded):
        win._apply_health_bar_style(bar, ok)


def _compact_source_label(win, url: str, source_name: str) -> str:
    """将 WebSocket URL 压缩为设置页卡片上的短标签。"""
    low = (url or "").lower()
    name = (source_name or "").strip().lower()
    if is_jian_project_url(url) or name == "jian":
        host = ""
        parent = win.parent()
        if parent is not None and hasattr(parent, "get_data_source_health_snapshot"):
            try:
                health = (parent.get_data_source_health_snapshot() or {}).get(url) or {}
                host = (health.get("connect_host") or "").strip()
            except Exception:
                host = ""
        if not host:
            host = jian_active_host(
                getattr(win.config.ws_config, "jian_endpoint_mode", "auto")
            )
        if host == JIAN_API_HOST_BACKUP or JIAN_API_HOST_BACKUP in low:
            return "Jian Project API -Backup"
        return "Jian Project API -Primary"
    if "api.p2pquake.net" in low:
        return "P2PQuake"
    if "equake.top" in low:
        return "EQSC"
    if "ws-api.wolfx.jp/all_eew" in low:
        return "Wolfx all"
    if "ws-api.wolfx.jp/cwa_eew" in low:
        return "Wolfx cwa"
    if "ws-api.wolfx.jp/cenc_eqlist" in low:
        return "Wolfx cenc"
    if "ws-api.wolfx.jp/jma_eqlist" in low:
        return "Wolfx jma list"
    if "seismicportal.eu/standing_order" in low:
        return "EMSC"
    if "nowquake.cn" in low:
        return "NowQuake CENC-IR"
    if "api.aloys23.link" in low or name in ("pancakes", "pancakesapi"):
        return "PancakesAPI"
    if is_whews_url(url) or "api.2v8.cn/ws/all" in low or "api.beecld.com/ws/all" in low:
        host = ""
        parent = win.parent()
        if parent is not None and hasattr(parent, "get_data_source_health_snapshot"):
            try:
                health = (parent.get_data_source_health_snapshot() or {}).get(url) or {}
                host = (health.get("connect_host") or "").strip()
            except Exception:
                host = ""
        if not host:
            host = whews_active_host(
                getattr(win.config.ws_config, "whews_endpoint_mode", "auto")
            )
        if host == WHEWS_HOST_BACKUP or WHEWS_HOST_BACKUP in low:
            return "WeJet API -Backup"
        return "WeJet API -Primary"
    return source_name or url


def _compute_health_percent(
    win,
    connection_state: str,
    heartbeat_state: str,
    timeout_count: int,
    heartbeat_age: Any,
    timeout_threshold: float,
) -> float:
    """综合连接、心跳超时与心跳年龄计算 0–100 健康度百分比。"""
    if connection_state == "disconnected":
        return 0.0
    if connection_state == "connecting":
        return 50.0
    if connection_state != "connected":
        return 30.0
    base = 100.0
    if heartbeat_state == "timeout":
        base -= 35.0
    if timeout_count > 0:
        base -= min(25.0, timeout_count * 2.0)
    try:
        if heartbeat_age is not None and timeout_threshold > 0:
            age = float(heartbeat_age)
            ratio = max(0.0, min(1.0, age / timeout_threshold))
            base -= ratio * 8.0
    except Exception:
        pass
    return max(0.0, min(100.0, base))


def _clear_status_cards(win) -> None:
    """清空「数据源状态」页全部卡片控件。"""
    if not hasattr(win, "data_source_status_cards_layout"):
        return
    for info in list(win._status_card_by_url.values()):
        card = info.get("card")
        if card is not None:
            card.setParent(None)
            card.deleteLater()
    win._status_card_by_url.clear()
    win._status_cards_url_order = []
    if win._status_cards_empty_label is not None:
        win._status_cards_empty_label.setParent(None)
        win._status_cards_empty_label.deleteLater()
        win._status_cards_empty_label = None
    while win.data_source_status_cards_layout.count():
        item = win.data_source_status_cards_layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.deleteLater()
    win._status_cards_stretch_item = None


def _create_status_card(
    win,
    url: str,
    title: str,
    status_text: str,
    status_color: str,
    history: List[Any],
) -> Dict[str, Any]:
    """创建单条数据源状态卡片（仅在 URL 集合变化时调用）。"""
    w = _styles()
    _set_widget_style = w._set_widget_style
    COLOR_CARD_BG = w.COLOR_CARD_BG
    COLOR_BORDER = w.COLOR_BORDER
    COLOR_TEXT = w.COLOR_TEXT

    card = QFrame()
    _set_widget_style(
        card,
        f"QFrame {{ background: {COLOR_CARD_BG}; border: 1px solid {COLOR_BORDER}; border-radius: 12px; }}",
    )
    card_layout = QVBoxLayout(card)
    card_layout.setContentsMargins(12, 10, 12, 10)
    card_layout.setSpacing(6)

    top_row = QHBoxLayout()
    left_title = QLabel(title)
    _set_widget_style(left_title, f"font-size: 14px; color: {COLOR_TEXT}; font-weight: bold;")
    top_row.addWidget(left_title)
    top_row.addStretch()
    right_status = QLabel(f"状态：{status_text}")
    _set_widget_style(right_status, f"font-size: 13px; color: {status_color};")
    top_row.addWidget(right_status)
    card_layout.addLayout(top_row)
    strip, bars = win._build_health_strip_widget(history)
    card_layout.addWidget(strip)
    win.data_source_status_cards_layout.addWidget(card)
    return {
        "url": url,
        "card": card,
        "title_label": left_title,
        "status_label": right_status,
        "bars": bars,
        "title": title,
        "status_text": status_text,
        "status_color": status_color,
    }


def _update_status_card_content(
    win,
    info: Dict[str, Any],
    title: str,
    status_text: str,
    status_color: str,
    history: List[Any],
) -> None:
    """原地更新已有卡片的标题、状态与分钟条。"""
    _set_widget_style = _styles()._set_widget_style
    if info.get("title") != title:
        info["title_label"].setText(title)
        info["title"] = title
    if info.get("status_text") != status_text or info.get("status_color") != status_color:
        info["status_label"].setText(f"状态：{status_text}")
        _set_widget_style(info["status_label"], f"font-size: 13px; color: {status_color};")
        info["status_text"] = status_text
        info["status_color"] = status_color
    win._refresh_health_strip_bars(info.get("bars") or [], history)


def _update_data_source_health_table(win) -> None:
    """刷新「数据源状态」页卡片列表（URL 集合不变时复用控件）。"""
    _set_widget_style = _styles()._set_widget_style
    try:
        if not hasattr(win, "data_source_status_cards_layout") or win.data_source_status_cards_layout is None:
            return
        parent = win.parent()
        status_map: Dict[str, str] = {}
        health_map: Dict[str, Dict[str, Any]] = {}
        if parent is not None and hasattr(parent, "get_data_source_status"):
            status_map = parent.get_data_source_status() or {}
        if parent is not None and hasattr(parent, "get_data_source_health_snapshot"):
            health_map = parent.get_data_source_health_snapshot() or {}

        urls = sorted(set(list(status_map.keys()) + list(health_map.keys())))
        urls = [u for u in urls if not is_whews_dedicated_endpoint(u)]

        if not urls:
            if win._status_card_by_url or win._status_cards_empty_label is None:
                win._clear_status_cards()
                empty_label = QLabel("暂无可展示的数据源状态")
                _set_widget_style(empty_label, "font-size: 15px; color: #8A8A8A; padding: 8px 0;")
                win.data_source_status_cards_layout.addWidget(empty_label)
                win._status_cards_empty_label = empty_label
            return

        if win._status_cards_empty_label is not None:
            win._status_cards_empty_label.setParent(None)
            win._status_cards_empty_label.deleteLater()
            win._status_cards_empty_label = None

        for old_url in list(win._status_card_by_url.keys()):
            if old_url not in urls:
                info = win._status_card_by_url.pop(old_url)
                card = info.get("card")
                if card is not None:
                    win.data_source_status_cards_layout.removeWidget(card)
                    card.setParent(None)
                    card.deleteLater()
        win._status_cards_url_order = [u for u in win._status_cards_url_order if u in win._status_card_by_url]

        need_rebuild_order = win._status_cards_url_order != urls

        for url in urls:
            health = health_map.get(url, {})
            source_name = win.config.get_source_name(url) or url
            compact_name = win._compact_source_label(url, source_name)
            connection_state = health.get("connection_state") or status_map.get(url, "unconnected")
            heartbeat_state = health.get("heartbeat_state", "unknown")
            enabled = health.get("enabled")
            if enabled is None:
                enabled = connection_state not in ("unconnected",)

            status_text = win._status_chip_text(connection_state, heartbeat_state)
            status_color = win._status_chip_color(connection_state, heartbeat_state)
            minute_key = datetime.datetime.now().strftime("%Y%m%d%H%M")
            if win._status_last_minute_key.get(url) != minute_key:
                history = win._status_minute_bars.setdefault(url, [])
                if enabled and connection_state in ("connected", "connecting", "disconnected"):
                    is_ok = connection_state == "connected" and heartbeat_state != "timeout"
                    history.append(bool(is_ok))
                else:
                    history.append(None)
                if len(history) > 60:
                    del history[:-60]
                win._status_last_minute_key[url] = minute_key
            history = win._status_minute_bars.get(url, [])

            info = win._status_card_by_url.get(url)
            if info is None:
                info = win._create_status_card(url, compact_name, status_text, status_color, history)
                win._status_card_by_url[url] = info
                need_rebuild_order = True
            else:
                win._update_status_card_content(info, compact_name, status_text, status_color, history)

        if need_rebuild_order:
            while win.data_source_status_cards_layout.count():
                item = win.data_source_status_cards_layout.takeAt(0)
                if item is not None and item.widget() is None and item.spacerItem() is not None:
                    continue
            for url in urls:
                info = win._status_card_by_url.get(url)
                if info and info.get("card") is not None:
                    win.data_source_status_cards_layout.addWidget(info["card"])
            win.data_source_status_cards_layout.addStretch()
            win._status_cards_url_order = list(urls)
        else:
            has_stretch = False
            for i in range(win.data_source_status_cards_layout.count()):
                item = win.data_source_status_cards_layout.itemAt(i)
                if item is not None and item.spacerItem() is not None:
                    has_stretch = True
                    break
            if not has_stretch:
                win.data_source_status_cards_layout.addStretch()
    except Exception as e:
        logger.debug(f"更新数据源健康状态失败: {e}")
