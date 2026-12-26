#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""主窗：数据源 / 渲染 / 自定义文本热重载。"""
from __future__ import annotations

import asyncio
import time

from PyQt5.QtCore import Qt

from utils.logger import get_logger
from gui.message_manager import MessageItem
from gui.scrolling_text import ScrollingText, ScrollingTextCPU

logger = get_logger()

def hot_reload_data_sources(win) -> None:
    """按当前配置热启停 WebSocket / HTTP 数据源（仅在连接相关配置变化时执行）。"""
    try:
        from utils.performance_presets import _data_source_snapshot

        snapshot = _data_source_snapshot(win.config)
        # 附带鉴权相关字段，令牌/Key 变更也触发重载或热鉴权
        auth_part = (
            (getattr(win.config.ws_config, "whews_token", "") or "").strip(),
            (getattr(win.config.ws_config, "whews_endpoint_mode", "") or "").strip().lower(),
            (getattr(win.config.ws_config, "whews_cea_app_id", "") or "").strip(),
            (getattr(win.config.ws_config, "whews_cea_app_secret", "") or "").strip(),
            (getattr(win.config.ws_config, "jian_login_token", "") or "").strip(),
            (getattr(win.config.ws_config, "jian_refresh_token", "") or "").strip(),
            float(getattr(win.config.ws_config, "jian_refresh_expire_at", 0) or 0),
            (getattr(win.config.ws_config, "eqsc_login_token", "") or "").strip(),
            (getattr(win.config.ws_config, "eqsc_refresh_token", "") or "").strip(),
            float(getattr(win.config.ws_config, "eqsc_refresh_expire_at", 0) or 0),
            # 主/备切换必须触发热重载，否则状态页会残留双卡片
            (getattr(win.config.ws_config, "jian_endpoint_mode", "") or "").strip().lower(),
            tuple(sorted((win.config.http_poll_intervals or {}).items())),
        )
        full_snapshot = (snapshot, auth_part)
        if full_snapshot == getattr(win, "_data_source_hot_snapshot", None):
            return
        win._data_source_hot_snapshot = full_snapshot

        http_mgr = (win.data_sources or {}).get("http_polling")
        if http_mgr is not None and hasattr(http_mgr, "reload_connections"):
            http_mgr.reload_connections()

        if win.ws_manager is not None and win._ws_loop is not None and win._ws_loop.is_running():
            fut = asyncio.run_coroutine_threadsafe(
                win.ws_manager.reload_connections(), win._ws_loop
            )

            def _after_ws_reload(f):
                try:
                    f.result()
                    logger.info("数据源连接已按配置热重载")
                except Exception as e_ws:
                    logger.error(f"热重载 WebSocket 连接失败: {e_ws}")

            fut.add_done_callback(_after_ws_reload)
        else:
            logger.info("HTTP 数据源已按配置热重载")

        # 连接范围变化后清理缓冲：主提供者切换时整表清空，再由新源拉取
        prev_provider = getattr(win, "_active_data_provider", None)
        new_provider = win.config.get_active_data_provider()
        provider_switched = (
            prev_provider is not None and prev_provider != new_provider
        )
        win._purge_inactive_buffer_messages(force_clear_all=provider_switched)
        win._active_data_provider = new_provider
    except Exception as e:
        logger.error(f"热重载数据源失败: {e}", exc_info=True)


def hot_reload_render_backend(win) -> None:
    """热切换滚动字幕渲染后端（CPU / OpenGL）。"""
    backend = getattr(win.config.gui_config, "render_backend", None) or (
        "opengl" if win.config.gui_config.use_gpu_rendering else "cpu"
    )
    if backend == getattr(win, "_active_render_backend", None):
        return
    if win.scrolling_text is None:
        win._active_render_backend = backend
        return
    central = win.centralWidget()
    if central is None or central.layout() is None:
        return
    layout = central.layout()
    old = win.scrolling_text
    # 保存当前显示状态，切换后恢复
    prev_text = getattr(old, "current_text", "") or ""
    prev_color = getattr(old, "current_color", None)
    prev_type = getattr(old, "current_message_type", None)
    prev_image = getattr(old, "current_image_path", None)
    try:
        if hasattr(old, "timer") and old.timer is not None:
            old.timer.stop()
        try:
            old.scroll_completed.disconnect(win._on_scroll_completed)
        except Exception:
            pass
        if backend == "opengl":
            new_widget = ScrollingText(win.config)
        else:
            new_widget = ScrollingTextCPU(win.config)
        layout.replaceWidget(old, new_widget)
        old.setParent(None)
        old.deleteLater()
        win.scrolling_text = new_widget
        win._active_render_backend = backend
        new_widget.scroll_completed.connect(win._on_scroll_completed)
        new_widget.setContextMenuPolicy(Qt.CustomContextMenu)
        new_widget.customContextMenuRequested.connect(
            lambda pos, w=new_widget: win._show_context_menu(pos, w)
        )
        if win.alert_controller is not None:
            win.alert_controller._scrolling_text = new_widget
        if prev_text:
            new_widget.update_text(
                prev_text,
                prev_color,
                prev_image,
                force=True,
                message_type=prev_type,
            )
        logger.info(f"渲染后端已热切换为: {backend}")
    except Exception as e:
        logger.error(f"热切换渲染后端失败: {e}", exc_info=True)


def hot_reload_custom_text_mode(win) -> None:
    """热切换「地震速报 / 自定义文本」模式，并刷新自定义文本内容。"""
    use_custom = bool(getattr(win.config.message_config, "use_custom_text", False))
    was_custom = bool(getattr(win, "_use_custom_text_active", False))
    new_text = win.config.message_config.custom_text or "系统运行中，等待最新地震信息..."
    custom_color = getattr(win.config.message_config, "custom_text_color", None) or "#01FF00"
    custom_msg = win.report_buffer.find_by_source("__custom_text__")

    if use_custom:
        if custom_msg is None:
            custom_msg = MessageItem(
                text=new_text,
                color=custom_color,
                timestamp=time.time(),
                message_type="custom_text",
                source="__custom_text__",
            )
            win.report_buffer.add(custom_msg)
            logger.info("已热注入自定义文本到 report_buffer")
        else:
            custom_msg.text = new_text
            custom_msg.color = custom_color

        # 仅在刚切入自定义模式时强制切显示；已在该模式则只更新文案
        if not was_custom:
            if not win._display_type_is_warning_or_test(win.current_display_type):
                win._switch_to_custom_text_only("mode_switch_on")
        elif (
            win._current_displaying_message
            and win._current_displaying_message.source == "__custom_text__"
            and win.scrolling_text
        ):
            win.scrolling_text.update_text(
                new_text,
                custom_color,
                None,
                force=True,
                message_type="custom_text",
            )
            win._current_displaying_message.text = new_text
            win._current_displaying_message.color = custom_color
            logger.info("自定义文本已热更新到当前显示")
        win._use_custom_text_active = True
        return

    # 切回地震速报：移除合成自定义文本
    win._use_custom_text_active = False
    if not was_custom and custom_msg is None:
        return
    win._custom_text_return_at = None
    win._post_warning_showing_report = False
    with win.report_buffer._lock:
        win.report_buffer.buffer = [
            m for m in win.report_buffer.buffer if m.source != "__custom_text__"
        ]
        if win.report_buffer.current_index >= len(win.report_buffer.buffer):
            win.report_buffer.current_index = 0
    if (
        was_custom
        and win._current_displaying_message
        and win._current_displaying_message.source == "__custom_text__"
    ):
        next_msg = None
        if win.report_buffer.buffer:
            next_msg = win.report_buffer.get_next()
        if next_msg is not None and win.scrolling_text:
            win._current_displaying_message = next_msg
            win.current_display_type = next_msg.message_type
            win.scrolling_text.update_text(
                next_msg.text,
                next_msg.color,
                getattr(next_msg, "image_path", None),
                force=True,
                message_type=next_msg.message_type,
            )
        elif win.scrolling_text:
            win._current_displaying_message = None
            win.current_display_type = None
            win.scrolling_text.update_text(
                "系统运行中，等待最新地震信息...",
                "#01FF00",
                None,
                force=True,
                message_type="report",
            )
        logger.info("已热退出自定义文本模式，恢复地震速报显示")
