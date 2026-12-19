#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""设置窗：次要 Tab 分帧创建与页切换定时刷新。"""
from __future__ import annotations

from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import QEventLoop

from utils.logger import get_logger
from gui.settings.ui_chrome import (
    _begin_defer_widget_styles,
    _is_deferring_widget_styles,
    _flush_deferred_widget_styles,
)

logger = get_logger()

def yield_to_main_loop():
    """构建重控件时短暂让出事件循环，避免主字幕滚动定时器被饿死。"""
    try:
        from PyQt5.QtWidgets import QApplication
        from PyQt5.QtCore import QEventLoop
        app = QApplication.instance()
        if app is not None:
            # 排除用户输入，降低重入改控件风险；仍派发定时器/绘制
            app.processEvents(QEventLoop.ExcludeUserInputEvents, 16)
    except Exception:
        pass
def create_secondary_tabs(win):
    """创建除「外观」外的其余设置标签页（顺序须与索引常量一致）。"""
    win._create_display_tab()
    win._create_audio_tab()
    win._create_data_source_tab()
    win._create_data_source_status_tab()
    win._create_advanced_tab()
    win._create_about_tab()
def schedule_complete_secondary_tabs(win):
    """分帧补齐延后标签页，避免一次建完卡住主窗口滚动。"""
    if win._secondary_tabs_ready:
        return
    if getattr(win, "_secondary_tabs_pumping", False):
        return
    win._secondary_tab_builders = [
        win._create_display_tab,
        win._create_audio_tab,
        win._create_data_source_tab,
        win._create_data_source_status_tab,
        win._create_advanced_tab,
        win._create_about_tab,
    ]
    win._secondary_tab_build_index = 0
    win._secondary_tabs_pumping = True
    # 先让外观页完成首帧绘制，再开泵
    QTimer.singleShot(0, win._pump_one_secondary_tab)
def pump_one_secondary_tab(win):
    """每次事件循环只建一个次要 Tab。"""
    try:
        if win._secondary_tabs_ready:
            win._secondary_tabs_pumping = False
            return
        builders = getattr(win, "_secondary_tab_builders", None) or []
        idx = int(getattr(win, "_secondary_tab_build_index", 0) or 0)
        if idx >= len(builders):
            try:
                win._tighten_horizontal_hints()
            except Exception:
                pass
            win._wire_dirty_tracking()
            win._secondary_tabs_ready = True
            win._defer_secondary_tabs = False
            win._secondary_tabs_pumping = False
            return

        _begin_defer_widget_styles()
        try:
            builders[idx]()
        finally:
            if _is_deferring_widget_styles():
                _flush_deferred_widget_styles()
        win._secondary_tab_build_index = idx + 1
        # 16ms：给主窗口 PreciseTimer 滚动至少一帧的机会
        QTimer.singleShot(16, win._pump_one_secondary_tab)
    except RuntimeError:
        # 窗口已销毁
        win._secondary_tabs_pumping = False
    except Exception as e:
        logger.error(f"分帧创建设置页失败: {e}", exc_info=True)
        win._secondary_tabs_pumping = False
def on_settings_tab_changed(win, index: int):
    """切换标签页时：仅在「高级」页启动状态刷新定时器，离开时停止。"""
    if index in (win._data_source_tab_index, win._data_source_status_tab_index):
        if not win._status_refresh_timer.isActive():
            win._status_refresh_timer.start()
        if index == win._data_source_tab_index:
            win._update_parse_status_labels()
            win._sync_whews_cea_auth_status_label()
            win._sync_eqsc_auth_status_label()
        else:
            win._update_data_source_health_table()
    else:
        win._status_refresh_timer.stop()

    if index == win._advanced_tab_index:
        if not win._custom_source_status_timer.isActive():
            win._custom_source_status_timer.start()
        win._update_custom_source_status()
    else:
        win._custom_source_status_timer.stop()
def on_status_refresh_tick(win):
    """定时刷新数据源页状态。"""
    if not win.isVisible():
        return
    current_index = win.notebook.currentIndex()
    if current_index == win._data_source_tab_index:
        win._update_parse_status_labels()
        win._sync_whews_cea_auth_status_label()
        win._sync_eqsc_auth_status_label()
    elif current_index == win._data_source_status_tab_index:
        win._update_data_source_health_table()
