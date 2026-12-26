#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""主窗生命周期：延迟启动、配置变更、数据源启动、关闭。"""
from __future__ import annotations

import asyncio
import os
import sys
import threading
import time
from typing import Any, Optional

from PyQt5.QtWidgets import QApplication, QSystemTrayIcon
from PyQt5.QtCore import QTimer, Qt

from utils.logger import get_logger
from utils.desktop_notify import set_tray_icon_provider
from data_sources import WebSocketManager, HTTPPollingManager
from gui.message_manager import MessageItem
from gui.qt_light_theme import show_info, show_warning, show_critical

logger = get_logger()

def delayed_startup(win):
    """延迟启动后台任务"""
    try:
        # 自定义文本模式：向 report_buffer 注入一条合成消息，非预警时显示
        if getattr(win.config.message_config, 'use_custom_text', False):
            custom_text = win.config.message_config.custom_text or '系统运行中，等待最新地震信息...'
            custom_color = getattr(win.config.message_config, 'custom_text_color', None) or '#01FF00'
            custom_msg = MessageItem(
                text=custom_text,
                color=custom_color,
                timestamp=time.time(),
                message_type='custom_text',
                source='__custom_text__',
            )
            win.report_buffer.add(custom_msg)
            logger.info("已注入自定义文本到 report_buffer（自定义文本模式）")
        win._start_message_processing()
        win._start_data_sources()
        try:
            from utils.performance_presets import _data_source_snapshot
            win._data_source_hot_snapshot = (
                _data_source_snapshot(win.config),
                (
                    (getattr(win.config.ws_config, "whews_token", "") or "").strip(),
                    (getattr(win.config.ws_config, "whews_endpoint_mode", "") or "").strip().lower(),
                    tuple(sorted((win.config.http_poll_intervals or {}).items())),
                ),
            )
        except Exception:
            win._data_source_hot_snapshot = None
        logger.info("后台任务已启动")
        # 预弹一次右键菜单（离屏并立即隐藏），消化首次 popup 的初始化，避免用户第一次右键时卡顿
        QTimer.singleShot(300, win._warm_up_context_menu)
        # 仅预热字体列表，不预创建 SettingsWindow（整窗常占数十～上百 MB）
        QTimer.singleShot(2500, win._warm_up_settings_assets)
        # 更新说明弹窗（每个版本仅展示一次）
        QTimer.singleShot(800, win._show_changelog_if_needed)
        win._setup_system_tray()
        set_tray_icon_provider(lambda: win._tray_icon)
        # 官方通知：启动后稍晚拉取，再每 15 秒轮询
        QTimer.singleShot(1200, win._poll_official_notices)
        win._notice_poll_timer.start()
        # 启动峰值过后压缩工作集，降低任务管理器常驻读数
        QTimer.singleShot(5000, win._trim_working_set_idle)
    except Exception as e:
        logger.error(f"延迟启动后台任务失败: {e}")


def on_config_changed(win):
    """配置变更回调（支持热修改）"""
    try:
        logger.info("检测到配置变更，开始应用热修改...")
        
        # 更新窗口大小（但不再强制重新居中，避免每次保存设置都把窗口拉回初始位置）
        new_width = win.config.gui_config.window_width
        new_height = win.config.gui_config.window_height
        current_width = win.width()
        current_height = win.height()
        
        if current_width != new_width or current_height != new_height:
            win.resize(new_width, new_height)
            logger.info(f"窗口大小已更新: {current_width}x{current_height} -> {new_width}x{new_height}")
        
        # 更新窗口不透明度
        current_opacity = win.windowOpacity()
        new_opacity = win.config.gui_config.opacity
        if abs(current_opacity - new_opacity) > 0.01:  # 避免浮点数精度问题
            win.setWindowOpacity(new_opacity)
            logger.info(f"窗口不透明度已更新: {current_opacity:.2f} -> {new_opacity:.2f}")

        win._apply_window_chrome()
        
        # 更新背景颜色（限定 QMainWindow，勿裸写 background-color）
        new_bg_color = win.config.gui_config.bg_color
        win.setStyleSheet(f"QMainWindow {{ background-color: {new_bg_color}; }}")
        logger.info(f"背景颜色已更新: {new_bg_color}")

        # 日志配置热更新（启动清日志仍仅启动时生效）
        try:
            logger.set_log_config(win.config.log_config)
        except Exception as e_log:
            logger.debug(f"热更新日志配置失败（可忽略）: {e_log}")

        # 渲染后端热切换（CPU ↔ OpenGL）
        win._hot_reload_render_backend()
        
        # 更新滚动文本组件的配置（包括字体大小、VSync、目标帧率、滚动速度、消息颜色等）
        if win.scrolling_text:
            logger.debug("开始更新滚动文本组件配置...")
            # 如果当前有显示的消息，确保消息类型已传递（用于颜色热修改）
            if win._current_displaying_message and win._current_displaying_message.message_type:
                # 如果scrolling_text没有消息类型，从当前显示的消息中获取
                if not win.scrolling_text.current_message_type:
                    win.scrolling_text.current_message_type = win._current_displaying_message.message_type
                    logger.debug(f"从当前显示消息中获取消息类型: {win._current_displaying_message.message_type}")
            
            try:
                win.scrolling_text.apply_config_changes()
                logger.info("滚动文本组件配置已更新（字体大小、VSync、目标帧率、滚动速度、消息颜色等）")
            except Exception as e:
                logger.error(f"更新滚动文本组件配置时出错: {e}")
                import traceback
                logger.exception("详细错误信息:")
        else:
            logger.warning("滚动文本组件不存在，跳过配置更新")
        
        # 自定义文本模式 / 内容热更新
        win._hot_reload_custom_text_mode()

        # 数据源连接热重载（WebSocket / HTTP）
        win._hot_reload_data_sources()
        
        logger.info("配置热修改应用完成")
        
    except Exception as e:
        logger.error(f"应用配置热修改失败: {e}")
        import traceback
        logger.exception("详细错误信息:")


def start_data_sources(win):
    """启动数据源连接"""
    try:
        # 显示加载提示
        if win.scrolling_text:
            win.scrolling_text.show_loading_message()
            win.current_display_type = "loading"
            win._current_displaying_message = None
        
        # 启动WebSocket管理器
        ws_manager = WebSocketManager(win.on_message_received)
        win.ws_manager = ws_manager  # 保存引用，用于发送消息
        
        # 在单独线程中运行WebSocket连接
        def ws_thread():
            """独立线程中运行 asyncio 事件循环，管理全部 WebSocket 连接。"""
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            win._ws_loop = loop
            try:
                loop.run_until_complete(ws_manager.start_all_connections())
            except Exception as e:
                logger.error(f"WebSocket连接失败: {e}")
            finally:
                try:
                    pending = asyncio.all_tasks(loop)
                    for task in pending:
                        task.cancel()
                    if pending:
                        loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))
                except Exception:
                    pass
                loop.close()
                win._ws_loop = None
        
        thread = threading.Thread(target=ws_thread, daemon=True, name="WebSocketThread")
        win._ws_thread = thread
        thread.start()
        logger.debug("WebSocket连接线程已启动")
        
        # 启动HTTP轮询管理器
        http_manager = HTTPPollingManager(win.on_message_received)
        http_manager.start_all_connections()
        win.data_sources['http_polling'] = http_manager
        logger.debug("HTTP轮询管理器已启动")
        
    except Exception as e:
        logger.error(f"启动数据源失败: {e}")
    

def close_event(win, event):
    """窗口关闭事件"""
    try:
        if (
            getattr(win.config.gui_config, "minimize_to_tray", False)
            and win._tray_icon is not None
            and not getattr(win, "_force_quit", False)
        ):
            event.ignore()
            win.hide()
            win._tray_icon.showMessage(
                "地震情报实况栏",
                "程序已最小化到系统托盘，仍在后台接收地震信息。",
                QSystemTrayIcon.Information,
                3000,
            )
            return
        win.running = False
        win._resize_save_timer.stop()
        win._move_save_timer.stop()
        try:
            win._end_nc_caption_drag()
            win._stop_nc_scroll_timer()
        except Exception:
            pass
        win._persist_window_geometry_to_config()
        try:
            win.config.remove_config_callback(win._on_config_changed)
        except Exception as e_cb:
            logger.debug(f"移除配置回调失败（可忽略）: {e_cb}")
        try:
            if win.alert_controller is not None:
                win.alert_controller.dispose()
        except Exception as e_alert:
            logger.debug(f"关闭时释放 AlertController 失败（可忽略）: {e_alert}")

        if win.scrolling_text and hasattr(win.scrolling_text, 'timer') and win.scrolling_text.timer:
            try:
                win.scrolling_text.timer.stop()
            except Exception:
                pass
        
        # 停止 WebSocket 管理器
        if win.ws_manager is not None:
            try:
                if win._ws_loop is not None and win._ws_loop.is_running():
                    fut = asyncio.run_coroutine_threadsafe(
                        win.ws_manager.stop_all(), win._ws_loop
                    )
                    try:
                        fut.result(timeout=3)
                    except Exception as e_ws:
                        logger.debug(f"等待 WebSocket 停止超时或失败（可忽略）: {e_ws}")
                else:
                    win.ws_manager._running = False
            except Exception as e:
                logger.error(f"停止 WebSocket 管理器失败: {e}")
        
        # 停止HTTP轮询管理器
        if 'http_polling' in win.data_sources:
            try:
                win.data_sources['http_polling'].stop_all()
            except Exception as e:
                logger.error(f"停止HTTP轮询管理器失败: {e}")
        
        logger.info("程序正在关闭...")
        event.accept()
    except Exception as e:
        logger.error(f"关闭窗口时出错: {e}")
        event.accept()
    

def trigger_alert_simulation(win, place_name: str = "测试地点", magnitude: float = 5.0, epi_intensity: float = 7.0, ) -> bool:
    """
    模拟触发预警告警序列（供设置「模拟预警」使用）。
    使用固定震中坐标与给定 epiIntensity，不污染消息缓冲区。
    返回 True 表示已成功启动告警序列。
    """
    try:
        if win.alert_controller is None:
            logger.warning("AlertController 未初始化，无法模拟告警")
            return False
        ei = float(epi_intensity)
        lv = int(round(min(12.0, max(1.0, ei))))
        parsed = {
            "type": "warning",
            "source_type": "cea",
            "place_name": place_name,
            "magnitude": magnitude,
            "latitude": 30.0,
            "longitude": 104.0,
            "depth": 10.0,
            "event_id": f"test-{int(time.time() * 1000)}",
            "epiIntensity": ei,
            "shock_time": timezone_utils.now_display_str(),
            "_simulate": True,
        }
        text = f"【模拟】{place_name}附近发生{magnitude:.1f}级地震（最大烈度 {lv}）"
        color = win.config.message_config.warning_color

        trigger_alert_feedback(
            win.config,
            "warning",
            parsed,
            display_text=text,
        )

        if win.alert_controller.trigger(parsed, None, text, color, simulate=True):
            win.current_display_type = "test"
            logger.info(
                "模拟预警已触发: place=%s mag=%.1f epi=%.1f",
                place_name,
                magnitude,
                ei,
            )
            return True

        ac_enabled = bool(getattr(ac, "enabled", False))
        min_mag = float(getattr(ac, "min_magnitude", 3.0) or 0.0)
        if magnitude < min_mag:
            logger.warning(
                "模拟预警未触发: 震级 %.1f 低于最低阈值 %.1f",
                magnitude,
                min_mag,
            )
        elif not ac_enabled:
            logger.info("模拟预警: 告警序列未启用，已尝试播放音频反馈")
        else:
            logger.warning("模拟预警未触发: 不满足烈度/震级条件或序列被占用")
        return False
    except Exception as e:
        logger.error(f"模拟告警触发失败: {e}")
        return False


def switch_to_custom_text_only(win, reason: str = "") -> None:
    """强制切换为仅显示自定义文本（CustomOnly 状态）。"""
    try:
        win._stop_alert_flash_sync()
        custom_msg = win.report_buffer.find_by_source('__custom_text__')
        win._custom_text_return_at = None
        win._post_warning_showing_report = False
        if not custom_msg or not win.scrolling_text:
            logger.info(f"[FSM] 试图切换为仅显示自定义文本，但未找到自定义文本消息或滚动组件不存在，reason={reason}")
            return
        with win.report_buffer._lock:
            win.report_buffer.buffer = [m for m in win.report_buffer.buffer if m.source == '__custom_text__']
            win.report_buffer.current_index = 0
            if win.report_buffer.buffer:
                win.report_buffer._current_displaying_msg_id = id(win.report_buffer.buffer[0])
        success = win.scrolling_text.update_text(
            custom_msg.text,
            custom_msg.color,
            custom_msg.image_path,
            force=False,
            message_type=custom_msg.message_type,
            parsed_data=custom_msg.parsed_data,
            image_after_text=getattr(custom_msg, 'image_after_text', False)
        )
        if success:
            win._assign_current_display_type("report")
            win._current_displaying_message = custom_msg
            logger.info(f"[FSM] 已切换为仅显示自定义文本，reason={reason}")
        else:
            logger.warning(f"[FSM] 切换为仅显示自定义文本失败，reason={reason}")
    except Exception as e:
        logger.error(f"切换为仅显示自定义文本失败: {e}", exc_info=True)

def open_settings(win):
    """打开设置窗口。

    首次：只先建「外观」并立刻显示，其余 Tab 分帧补齐，避免卡住主字幕滚动。
    之后：复用同一实例（关闭仅隐藏），再次打开几乎无卡顿。
    """
    try:
        from .settings_window import SettingsWindow, prefetch_settings_assets

        # 若用户在空闲预热完成前就打开，先把字体/文本引擎成本消化掉
        prefetch_settings_assets()

        first_create = win.settings_window is None
        if first_create:
            win.settings_window = SettingsWindow(win, defer_secondary_tabs=True)
            # 不 DeleteOnClose：关闭后保留实例，避免每次重建整棵控件树卡顿
            win.settings_window.setAttribute(Qt.WA_DeleteOnClose, False)
            win.settings_window.show()
            win.settings_window.raise_()
            win.settings_window.activateWindow()
            win.settings_window.schedule_complete_secondary_tabs()
        else:
            w = win.settings_window
            if not getattr(w, "_secondary_tabs_ready", True):
                w.schedule_complete_secondary_tabs()
            else:
                w._reload_controls_from_config()
            w.show()
            w.raise_()
            w.activateWindow()
    except Exception as e:
        logger.error(f"打开设置窗口失败: {e}")


