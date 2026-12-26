#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""设置窗：气象源 / JMA 情报互斥接线。"""
from __future__ import annotations

from typing import List, Tuple

from config import MAIN_JMA_REPORT_PARSE_FLAGS, P2P_JMA_REPORT_PARSE_FLAG
from utils.logger import get_logger

logger = get_logger()

def wire_weather_source_mutex(win):
    win._weather_mutex_sync = False
    specs = [
        ("jian_parse_weather_cb", "jian_parse_weather"),
        ("whews_parse_weatheralarm_cb", "whews_parse_weatheralarm"),
    ]
    tip = "气象预警全局仅能启用一个数据源（Jian / Whews 互斥）；切换主数据源时会一并切换"
    for cb_attr, _flag in specs:
        cb = getattr(win, cb_attr, None)
        if cb is None:
            continue
        cb.setToolTip(tip)
        try:
            cb.stateChanged.disconnect()
        except Exception:
            pass
        cb.stateChanged.connect(
            lambda _state, active=cb_attr, s=specs: win._on_weather_source_mutex_changed(
                active, s
            )
        )
def wire_jma_report_mutex(win):
    """P2PQuake 551 与主源 JMA 情报互斥。"""
    win._jma_report_mutex_sync = False
    main_cbs = [f"{flag}_cb" for flag in MAIN_JMA_REPORT_PARSE_FLAGS]
    p2p_cb = f"{P2P_JMA_REPORT_PARSE_FLAG}_cb"
    tip = (
        "P2PQuake 地震情报（551）与主数据源 JMA 情报互斥，"
        "同时只能启用一侧，避免重复轮播。"
    )
    for attr in main_cbs + [p2p_cb]:
        cb = getattr(win, attr, None)
        if cb is None:
            continue
        prev = cb.toolTip() or ""
        cb.setToolTip(f"{prev}\n{tip}".strip() if prev else tip)
        cb.stateChanged.connect(
            lambda _state, active=attr: win._on_jma_report_mutex_changed(active)
        )
def on_jma_report_mutex_changed(win, active_attr: str):
    """勾选主源 JMA 或 P2P 551 时，关闭另一侧。"""
    if getattr(win, "_jma_report_mutex_sync", False):
        return
    cb = getattr(win, active_attr, None)
    if cb is None or not cb.isChecked():
        return
    win._jma_report_mutex_sync = True
    try:
        p2p_attr = f"{P2P_JMA_REPORT_PARSE_FLAG}_cb"
        main_attrs = [f"{flag}_cb" for flag in MAIN_JMA_REPORT_PARSE_FLAGS]
        if active_attr == p2p_attr:
            for other_attr in main_attrs:
                other = getattr(win, other_attr, None)
                if other is not None and other.isChecked():
                    other.setChecked(False)
        elif active_attr in main_attrs:
            other = getattr(win, p2p_attr, None)
            if other is not None and other.isChecked():
                other.setChecked(False)
    finally:
        win._jma_report_mutex_sync = False
def apply_jma_report_mutex_to_ui(win, prefer: str = "main"):
    """全选/恢复等批量勾选后，按 prefer 收敛 JMA 情报互斥。"""
    win._jma_report_mutex_sync = True
    try:
        p2p = getattr(win, f"{P2P_JMA_REPORT_PARSE_FLAG}_cb", None)
        main_any = any(
            (cb := getattr(win, f"{flag}_cb", None)) is not None and cb.isChecked()
            for flag in MAIN_JMA_REPORT_PARSE_FLAGS
        )
        p2p_on = p2p is not None and p2p.isChecked()
        if not (main_any and p2p_on):
            return
        if prefer == "p2p":
            for flag in MAIN_JMA_REPORT_PARSE_FLAGS:
                other = getattr(win, f"{flag}_cb", None)
                if other is not None and other.isChecked():
                    other.setChecked(False)
        elif p2p is not None:
            p2p.setChecked(False)
    finally:
        win._jma_report_mutex_sync = False
def on_weather_source_mutex_changed(win, active_attr: str, specs: List[Tuple[str, str]]):
    """勾选一个气象源时自动关闭其余气象源；并维护「气象意向」供主源切换恢复。"""
    if getattr(win, "_weather_mutex_sync", False):
        return
    cb = getattr(win, active_attr, None)
    if cb is None:
        return
    if cb.isChecked():
        win._weather_wanted = True
        win._weather_mutex_sync = True
        try:
            for cb_attr, _flag in specs:
                if cb_attr == active_attr:
                    continue
                other = getattr(win, cb_attr, None)
                if other is not None and other.isChecked():
                    other.setChecked(False)
        finally:
            win._weather_mutex_sync = False
        return
    # 用户在主源面板主动取消：清除意向（主源切换过程中的清空除外）
    if getattr(win, "_weather_provider_sync", False):
        return
    any_on = any(
        (other := getattr(win, cb_attr, None)) is not None and other.isChecked()
        for cb_attr, _flag in specs
    )
    if not any_on:
        win._weather_wanted = False
