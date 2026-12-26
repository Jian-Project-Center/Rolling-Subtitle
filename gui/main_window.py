#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""主窗口：GUI 壳与委托入口。"""

import sys
import os
import asyncio
import threading
import time
from PyQt5.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QMenu, QApplication,
    QSystemTrayIcon, QAction,
)
from PyQt5.QtCore import Qt, QTimer, pyqtSignal, QPoint, QEvent
from PyQt5.QtGui import QResizeEvent, QMoveEvent, QMouseEvent
from typing import Dict, Any, Optional, Union, List, Tuple, Set

# 添加项目根目录到路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import (
    Config,
    JIAN_MASTER_KEY,
    WHEWS_MASTER_KEY,
    DATA_PROVIDER_WHEWS,
    DATA_PROVIDER_JIAN,
    DATA_PROVIDER_CAPQHT,
    CAPQHT_MASTER_KEY,
)
from data_sources import WebSocketManager, HTTPPollingManager
from utils.message_processor import (
    MessageProcessor,
    warning_shock_validity_max_seconds,
    warning_shock_validity_remaining_seconds,
)
from utils.logger import get_logger
from utils import timezone_utils
from utils.geo_utils import should_accept_message
from utils.audio_alert import play_jma_eew_alert_sound, play_nhk_news_bell
from utils.tts_alert import trigger_alert_feedback
from utils.desktop_notify import set_tray_icon_provider, show_event_notification
from utils.official_notice import OfficialNoticeController, type_label as notice_type_label

from .scrolling_text import ScrollingText, ScrollingTextCPU
from .message_manager import MessageQueue, MessageBuffer, MessageItem
from .alert import AlertController
from .qt_light_theme import LIGHT_SCROLLBAR_QSS

logger = get_logger()

class MainWindow(QMainWindow):
    """地震情报实况栏主窗口"""
    
    # 定义信号：用于在主线程中更新设置窗口的气象预警图片
    weather_image_update = pyqtSignal(dict)
    # 数据源回调可能在 WebSocket/HTTP 线程中触发，经信号派发到主线程处理
    message_received_signal = pyqtSignal(str, object)
    # 官方通知拉取完成（后台线程 → 主线程）
    official_notice_updated = pyqtSignal()
    
    def __init__(self, config=None):
        """
        初始化主窗口：消息队列/缓冲区、滚动字幕、数据源与系统托盘等。

        Args:
            config: 配置对象，默认从 Config() 加载
        """
        super().__init__()
        self.config = config if config is not None else Config()
        self.message_processor = MessageProcessor()
        _mq = getattr(self.config.message_config, "message_queue_maxsize", 300)
        _mb = getattr(self.config.message_config, "message_buffer_max_size", 100)
        self.message_queue = MessageQueue(maxsize=_mq)
        self.message_buffer = MessageBuffer(max_size=_mb)
        # 分别存储预警和速报消息
        self.warning_buffer = MessageBuffer(max_size=_mb, use_priority=True)
        self.report_buffer = MessageBuffer(max_size=_mb, use_priority=True)
        self.scrolling_text: Optional[Union[ScrollingText, ScrollingTextCPU, Any]] = None
        self.data_sources: Dict[str, Any] = {}
        self.ws_manager: Optional[WebSocketManager] = None  # WebSocket管理器引用
        self._ws_thread: Optional[threading.Thread] = None
        self._ws_loop: Optional[asyncio.AbstractEventLoop] = None

        # 状态标志
        self.running = True
        self.initialized = False
        self.current_display_type = None
        self._switching_to_report = False
        # 主源聚合快照未入缓冲前不开始速报轮播，字幕保持加载提示
        self._jian_snapshot_seen = False
        self._report_order_ready = not self._should_wait_main_snapshot_order()
        # 当前正在显示的消息（用于检查更新）
        self._current_displaying_message: Optional[MessageItem] = None
        # 待更新的消息（如果当前显示的消息收到更新，等滚动完成后替换）
        self._pending_update_message: Optional[MessageItem] = None
        # 预警后限时显示速报再回自定义：到期时间戳（None 表示未在限时中）
        self._custom_text_return_at: Optional[float] = None
        self._post_warning_showing_report: bool = False
        # 记录当前生效的自定义文本模式，便于热切换时判断是否刚切换
        self._use_custom_text_active: bool = bool(
            getattr(self.config.message_config, "use_custom_text", False)
        )
        self._data_source_hot_snapshot = None  # 延迟在首次热重载时初始化
        # 记录当前主提供者，热切换时用于清空对方缓冲、禁止窜数据
        self._active_data_provider = self.config.get_active_data_provider()

        # 告警序列控制器（懒初始化：在 _setup_ui 创建 scrolling_text 后注入）
        self.alert_controller: Optional[AlertController] = None
        # 已取消的预警事件（跨源同源：CAPQHT jma 取消后抑制 wolfx_jma_eew 续报）
        self._cancelled_warning_events: Dict[str, float] = {}  # event_id -> 过期 monotonic
        self._cancelled_warning_ttl_sec = 600.0
        
        # 设置窗口引用
        self.settings_window = None
        
        # 右键菜单缓存（避免每次右键点击时重新创建）
        self.context_menu = None
        self._tray_icon: Optional[QSystemTrayIcon] = None
        # 本会话已成功解析过的设置页状态键
        self._parsed_status_keys: Set[str] = set()
        self._notice_popup_open = False
        self.official_notices = OfficialNoticeController(
            on_updated=lambda: self.official_notice_updated.emit()
        )
        self._notice_poll_timer = QTimer(self)
        self._notice_poll_timer.setInterval(15_000)
        self._notice_poll_timer.timeout.connect(self._poll_official_notices)
        
        # 窗口大小变更防抖：拖拽结束后再写入配置
        self._resize_save_timer = QTimer(self)
        self._resize_save_timer.setSingleShot(True)
        self._resize_save_timer.timeout.connect(self._save_window_size_to_config)
        self._move_save_timer = QTimer(self)
        self._move_save_timer.setSingleShot(True)
        self._move_save_timer.timeout.connect(self._save_window_position_to_config)
        # 系统标题栏：避免 DefWindowProc 模态循环卡住滚动；缩放时用 Win32 定时器补帧
        self._nc_caption_press = False
        self._nc_caption_dragging = False
        self._nc_caption_drag_offset = None  # type: Optional[QPoint]
        self._nc_caption_press_global = None  # type: Optional[QPoint]
        self._nc_scroll_timer_active = False
        self._nc_scroll_timer_hwnd = 0
        
        # 连接信号到槽函数
        self.weather_image_update.connect(self._update_settings_weather_image)
        self.message_received_signal.connect(self._process_message_received)
        self.official_notice_updated.connect(self._on_official_notice_updated)
        
        # 注册配置变更回调（支持热修改）
        self.config.add_config_callback(self._on_config_changed)
        
        # 初始化UI
        self._setup_ui()
        
        # 延迟启动后台任务
        QTimer.singleShot(100, self._delayed_startup)
        
        self.initialized = True
        logger.debug("主窗口初始化完成")
    
    def _delayed_startup(self):
        """实现见 gui.window_lifecycle。"""
        from gui.window_lifecycle import delayed_startup as _impl
        return _impl(self)
    def _trim_working_set_idle(self):
        """空闲时尝试压缩进程工作集（Windows）。"""
        try:
            from utils.memory_policy import trim_process_working_set
            if trim_process_working_set():
                logger.debug("已压缩进程工作集")
        except Exception as e:
            logger.debug(f"压缩工作集失败（可忽略）: {e}")

    def _setup_ui(self):
        """实现见 gui.window_ui_setup。"""
        from gui.window_ui_setup import setup_ui as _impl
        return _impl(self)
    def _apply_window_chrome(self):
        """实现见 gui.win_chrome。"""
        from gui.win_chrome import apply_window_chrome as _impl
        return _impl(self)
    def _win_user32(self):
        """懒加载 user32（非 Windows 返回 None）。"""
        if sys.platform != "win32":
            return None
        try:
            import ctypes
            return ctypes.windll.user32
        except Exception:
            return None

    def _start_nc_scroll_timer(self, hwnd: int) -> None:
        """实现见 gui.win_chrome。"""
        from gui.win_chrome import start_nc_scroll_timer as _impl
        return _impl(self, hwnd)
    def _stop_nc_scroll_timer(self) -> None:
        """实现见 gui.win_chrome。"""
        from gui.win_chrome import stop_nc_scroll_timer as _impl
        return _impl(self)
    def _tick_scroll_during_nc_modal(self) -> None:
        """实现见 gui.win_chrome。"""
        from gui.win_chrome import tick_scroll_during_nc_modal as _impl
        return _impl(self)
    def _end_nc_caption_drag(self) -> None:
        """实现见 gui.win_chrome。"""
        from gui.win_chrome import end_nc_caption_drag as _impl
        return _impl(self)
    def nativeEvent(self, eventType, message):
        """
        Windows：拦截标题栏左键，避免 DefWindowProc 进入模态拖动检测导致滚动停约 1 秒；
        边框缩放进入 SizeMove 模态时用 Win32 定时器继续滚字幕。
        """
        try:
            if sys.platform == "win32" and eventType in (
                b"windows_generic_MSG",
                "windows_generic_MSG"):
                handled = self._handle_windows_nc_message(message)
                if handled is not None:
                    return handled
        except Exception as e:
            logger.debug(f"nativeEvent NC 处理异常（可忽略）: {e}")
        return super().nativeEvent(eventType, message)

    def _handle_windows_nc_message(self, message):
        """实现见 gui.win_chrome。"""
        from gui.win_chrome import handle_windows_nc_message as _impl
        return _impl(self, message)
    def mousePressEvent(self, event):
        """无边框模式下左键按下开始拖拽。"""
        try:
            if (
                bool(getattr(self.config.gui_config, "borderless", False))
                and event.button() == Qt.LeftButton
            ):
                # Qt5: globalPos；优先系统拖拽
                handle = self.windowHandle()
                if handle is not None and hasattr(handle, "startSystemMove"):
                    try:
                        handle.startSystemMove()
                        event.accept()
                        return
                    except Exception:
                        pass
                self._drag_offset = event.globalPos() - self.frameGeometry().topLeft()
                event.accept()
                return
        except Exception:
            pass
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        """无边框模式下拖拽移动窗口。"""
        try:
            if (
                bool(getattr(self.config.gui_config, "borderless", False))
                and self._drag_offset is not None
                and (event.buttons() & Qt.LeftButton)
            ):
                self.move(event.globalPos() - self._drag_offset)
                event.accept()
                return
        except Exception:
            pass
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        """结束无边框拖拽。"""
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def eventFilter(self, obj, event):
        """转发滚动区鼠标事件，以支持无边框拖拽。"""
        try:
            if obj is getattr(self, "scrolling_text", None) and bool(
                getattr(self.config.gui_config, "borderless", False)
            ):
                et = event.type()
                if et == QEvent.MouseButtonPress and isinstance(event, QMouseEvent):
                    self.mousePressEvent(event)
                    return event.isAccepted()
                if et == QEvent.MouseMove and isinstance(event, QMouseEvent):
                    self.mouseMoveEvent(event)
                    return event.isAccepted()
                if et == QEvent.MouseButtonRelease and isinstance(event, QMouseEvent):
                    self.mouseReleaseEvent(event)
                    return False
        except Exception:
            pass
        return super().eventFilter(obj, event)

    def _center_window(self):
        """在主窗口当前所属屏（或主屏）内居中。"""
        try:
            from utils.screen_geometry import place_window
            place_window(self, -1, -1)
        except Exception as e:
            logger.error(f"窗口居中失败: {e}")
    
    def resizeEvent(self, event: QResizeEvent):
        """用户拖拽改变窗口大小时，防抖后将当前尺寸写入配置"""
        super().resizeEvent(event)
        if not self.initialized:
            return
        self._resize_save_timer.stop()
        self._resize_save_timer.start(400)
    
    def moveEvent(self, event: QMoveEvent):
        """窗口移动后防抖写入位置"""
        super().moveEvent(event)
        if not self.initialized:
            return
        self._move_save_timer.stop()
        self._move_save_timer.start(400)
    
    def _save_window_position_to_config(self):
        """将当前主窗口左上角坐标写入配置"""
        try:
            x = max(-32000, min(32000, self.x()))
            y = max(-32000, min(32000, self.y()))
            g = self.config.gui_config
            if getattr(g, "window_x", -1) == x and getattr(g, "window_y", -1) == y:
                return
            g.window_x = x
            g.window_y = y
            self.config.save_config()
            logger.debug(f"主窗口位置已写入配置: ({x}, {y})")
        except Exception as e:
            logger.error(f"保存窗口位置到配置失败: {e}")
    
    def _persist_window_geometry_to_config(self):
        """关闭前同步写入当前窗口位置与尺寸（单次保存）"""
        try:
            w = max(800, min(20000, self.width()))
            h = max(100, min(5000, self.height()))
            x = max(-32000, min(32000, self.x()))
            y = max(-32000, min(32000, self.y()))
            g = self.config.gui_config
            changed = (
                g.window_width != w
                or g.window_height != h
                or getattr(g, "window_x", -1) != x
                or getattr(g, "window_y", -1) != y
            )
            if not changed:
                return
            g.window_width = w
            g.window_height = h
            g.window_x = x
            g.window_y = y
            self.config.save_config()
            logger.debug(f"主窗口几何已写入配置: ({x},{y}) {w}x{h}")
        except Exception as e:
            logger.error(f"保存窗口几何到配置失败: {e}")
    
    def _save_window_size_to_config(self):
        """将当前主窗口大小写入配置并保存（不受系统分辨率限制，用户设置多少即保存多少，允许超出屏幕）"""
        try:
            w = max(800, min(20000, self.width()))
            h = max(100, min(5000, self.height()))
            if (self.config.gui_config.window_width, self.config.gui_config.window_height) == (w, h):
                return
            self.config.gui_config.window_width = w
            self.config.gui_config.window_height = h
            self.config.save_config()
            logger.debug(f"主窗口大小已写入配置: {w}x{h}")
        except Exception as e:
            logger.error(f"保存窗口大小到配置失败: {e}")
    
    def _create_context_menu(self):
        """实现见 gui.tray_menu。"""
        from gui.tray_menu import create_context_menu as _impl
        return _impl(self)
    def _warm_up_settings_assets(self):
        """空闲时仅预热字体/文本引擎，不预创建隐藏设置窗（省内存）。"""
        try:
            from .settings_window import prefetch_settings_assets
            prefetch_settings_assets()
        except Exception as e:
            logger.debug(f"设置页字体预热失败（可忽略）: {e}")

    def _warm_up_context_menu(self):
        """预弹右键菜单一次（离屏并立即隐藏），使首次 popup 的初始化在后台完成，避免用户第一次右键时卡顿"""
        try:
            if self.context_menu is None:
                return
            self.context_menu.popup(QPoint(-10000, -10000))
            QTimer.singleShot(0, self.context_menu.hide)
        except Exception as e:
            logger.debug(f"右键菜单预弹失败（可忽略）: {e}")

    def _setup_system_tray(self):
        """实现见 gui.tray_menu。"""
        from gui.tray_menu import setup_system_tray as _impl
        return _impl(self)
    def _show_from_tray(self):
        """从系统托盘恢复并激活主窗口。"""
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _on_tray_activated(self, reason):
        """托盘图标激活：双击时显示主窗口。"""
        if reason == QSystemTrayIcon.DoubleClick:
            self._show_from_tray()

    def _quit_application(self):
        """从托盘菜单退出应用程序。"""
        self._force_quit = True
        QApplication.instance().quit()
    
    def _show_context_menu(self, position, source_widget=None):
        """显示右键菜单（使用缓存的菜单对象，优化性能）
        
        Args:
            position: 点击位置（相对于 source_widget 的坐标）
            source_widget: 发出信号的控件，用于正确映射全局坐标；若为 None 则使用 self
        """
        # 确保菜单已创建（如果还没创建，立即创建）
        if self.context_menu is None:
            self._create_context_menu()
        
        # 使用发出信号的控件映射全局坐标，确保菜单位置正确
        widget = source_widget if source_widget is not None else self
        global_pos = widget.mapToGlobal(position)
        self.context_menu.popup(global_pos)
    
    def _update_settings_weather_image(self, weather_data: Dict[str, Any]):
        """更新设置窗口的气象预警图片（在主线程中执行）"""
        try:
            if self.settings_window and self.settings_window.isVisible():  # 仅在设置窗口可见时刷新气象图
                self.settings_window.update_weather_image(weather_data)
        except Exception as e:
            logger.error(f"更新设置窗口气象预警图片失败: {e}")
    
    def _on_config_changed(self):
        """实现见 gui.window_lifecycle。"""
        from gui.window_lifecycle import on_config_changed as _impl
        return _impl(self)
    def _hot_reload_data_sources(self) -> None:
        """实现见 gui.source_reload。"""
        from gui.source_reload import hot_reload_data_sources as _impl
        return _impl(self)
    @staticmethod
    def _is_global_buffer_source(source_name: str, parsed_data: Optional[Dict[str, Any]] = None) -> bool:
        """实现见 gui.message_pipeline。"""
        from gui.message_pipeline import is_global_buffer_source as _impl
        return _impl(source_name, parsed_data)
    def _purge_inactive_buffer_messages(self, *, force_clear_all: bool = False) -> None:
        """实现见 gui.message_pipeline。"""
        from gui.message_pipeline import purge_inactive_buffer_messages as _impl
        return _impl(self, force_clear_all=force_clear_all)
    def _hot_reload_render_backend(self) -> None:
        """实现见 gui.source_reload。"""
        from gui.source_reload import hot_reload_render_backend as _impl
        return _impl(self)
    def _hot_reload_custom_text_mode(self) -> None:
        """实现见 gui.source_reload。"""
        from gui.source_reload import hot_reload_custom_text_mode as _impl
        return _impl(self)
    def _poll_official_notices(self):
        """触发一次官方通知后台拉取。"""
        try:
            self.official_notices.start_fetch_async()
        except Exception as e:
            logger.debug(f"官方通知轮询启动失败: {e}")

    def _on_official_notice_updated(self):
        """拉取完成后：弹未读、刷新托盘提示。"""
        try:
            n = self.official_notices.unread_count()
            if self._tray_icon is not None:
                tip = "地震情报实况栏"
                if n > 0:
                    tip = f"地震情报实况栏（{n} 条未读通知）"
                self._tray_icon.setToolTip(tip)
            self._show_next_notice_popup()
        except Exception as e:
            logger.debug(f"处理官方通知更新失败: {e}")

    def _show_next_notice_popup(self):
        """实现见 gui.official_ui。"""
        from gui.official_ui import show_next_notice_popup as _impl
        return _impl(self)
    def _open_notice_center(self):
        """实现见 gui.official_ui。"""
        from gui.official_ui import open_notice_center as _impl
        return _impl(self)
    def _show_changelog_if_needed(self):
        """实现见 gui.official_ui。"""
        from gui.official_ui import show_changelog_if_needed as _impl
        return _impl(self)
    def _open_settings(self):
        """实现见 gui.window_lifecycle。"""
        from gui.window_lifecycle import open_settings as _impl
        return _impl(self)

    def _warning_display_segments(
        self, message: MessageItem
    ) -> Optional[List[Tuple[str, str]]]:
        """实现见 gui.display_cycle。"""
        from gui.display_cycle import _warning_display_segments as _impl
        return _impl(self, message)

    @staticmethod
    def _display_type_is_warning_or_test(t: Optional[str]) -> bool:
        """实现见 gui.display_cycle。"""
        from gui.display_cycle import _display_type_is_warning_or_test as _impl
        return _impl(t)

    @staticmethod
    def _display_mode_like_report_for_incoming_warning(t: Optional[str]) -> bool:
        """实现见 gui.display_cycle。"""
        from gui.display_cycle import _display_mode_like_report_for_incoming_warning as _impl
        return _impl(t)

    def _stop_alert_flash_sync(self) -> None:
        """实现见 gui.display_cycle。"""
        from gui.display_cycle import _stop_alert_flash_sync as _impl
        return _impl(self)

    def _assign_current_display_type(self, new_type: Optional[str]) -> None:
        """实现见 gui.display_cycle。"""
        from gui.display_cycle import assign_current_display_type as _impl
        return _impl(self, new_type)

    def _on_scroll_completed(self):
        """实现见 gui.display_cycle。"""
        from gui.display_cycle import on_scroll_completed as _impl
        return _impl(self)
    def _update_message_image_path(self, message: MessageItem, image_path: str):
        """实现见 gui.display_cycle。"""
        from gui.display_cycle import update_message_image_path as _impl
        return _impl(self, message, image_path)
    def _switch_to_warning_mode(self, message: MessageItem, force_interrupt: bool = False):
        """实现见 gui.display_cycle。"""
        from gui.display_cycle import switch_to_warning_mode as _impl
        return _impl(self, message, force_interrupt)
    def _start_limited_report_mode(self, from_warning: bool = False) -> None:
        """启动「预警后限时显示速报再回自定义」计时逻辑。仅在自定义文本模式且功能开启时生效。"""
        try:
            if not getattr(self.config.message_config, 'use_custom_text', False):
                return
            if not getattr(self.config.message_config, 'custom_text_return_after_warning', False):
                return
            sec = getattr(self.config.message_config, 'custom_text_return_seconds', 300)
            try:
                sec_int = int(sec)
            except (TypeError, ValueError):
                sec_int = 300
            sec_int = max(1, min(sec_int, 3600))
            self._custom_text_return_at = time.time() + sec_int
            self._post_warning_showing_report = from_warning
            logger.debug(f"[FSM] 预警后限时显示速报已启动 from_warning={from_warning}, sec={sec_int}")
        except Exception as e:
            logger.error(f"启动限时速报模式失败: {e}", exc_info=True)

    def _switch_to_custom_text_only(self, reason: str = "") -> None:
        """实现见 gui.window_lifecycle。"""
        from gui.window_lifecycle import switch_to_custom_text_only as _impl
        return _impl(self, reason)
    def _after_warning_buffer_emptied(self) -> None:
        """预警缓冲清空后切到速报或自定义，避免黑屏停住。"""
        if self._switching_to_report:
            self._switching_to_report = False
        if self.report_buffer.size() > 0:
            use_custom_text = getattr(self.config.message_config, 'use_custom_text', False)
            enable_limited = getattr(self.config.message_config, 'custom_text_return_after_warning', False)
            has_non_custom = any(m.source != '__custom_text__' for m in self.report_buffer.buffer)
            if use_custom_text and enable_limited and has_non_custom:
                self._start_limited_report_mode(from_warning=True)
                self._switch_to_report_mode()
            elif use_custom_text:
                self._switch_to_custom_text_only("no_report_after_warning")
            else:
                self._switch_to_report_mode()
            return
        # 速报也空：必须回落，否则字幕滚出视口后只剩黑底
        self._ensure_nonempty_display("warning_emptied_no_report")

    def _ensure_nonempty_display(self, reason: str = "") -> None:
        """预警/速报缓冲皆空时回落自定义文本或加载提示，避免黑屏。"""
        try:
            if self.warning_buffer.size() > 0 or self.report_buffer.size() > 0:
                return
            if getattr(self.config.message_config, "use_custom_text", False):
                self._switch_to_custom_text_only(reason or "empty_buffers")
                return
            if self.scrolling_text is not None and hasattr(
                self.scrolling_text, "show_loading_message"
            ):
                self.scrolling_text.show_loading_message()
                self._current_displaying_message = None
                self.current_display_type = "loading"
                logger.info(
                    f"缓冲为空，已回落加载提示以避免黑屏"
                    f"{f' ({reason})' if reason else ''}"
                )
        except Exception as e:
            logger.error(f"回落非空显示失败: {e}", exc_info=True)

    def _should_wait_main_snapshot_order(self) -> bool:
        """当前主源已启用且非自定义文本时，等其聚合快照入队后再按优先级开播。"""
        if getattr(self.config.message_config, "use_custom_text", False):
            return False
        provider = self.config.get_active_data_provider()
        if provider == DATA_PROVIDER_WHEWS:
            return bool(self.config.enabled_sources.get(WHEWS_MASTER_KEY, False))
        if provider == DATA_PROVIDER_JIAN:
            return bool(self.config.enabled_sources.get(JIAN_MASTER_KEY, False))
        if provider == DATA_PROVIDER_CAPQHT:
            return bool(self.config.enabled_sources.get(CAPQHT_MASTER_KEY, False))
        return False

    def _hold_loading_until_order_ready(self) -> None:
        """顺序未就绪：继续滚动加载提示，不切到已入队的低优先级源。"""
        if self.scrolling_text is None or not hasattr(self.scrolling_text, "show_loading_message"):
            return
        if self.current_display_type == "loading" and self.scrolling_text.is_scrolling():
            return
        self.scrolling_text.show_loading_message()
        self._current_displaying_message = None
        self.current_display_type = "loading"

    def _maybe_open_report_order(self) -> None:
        """主源快照消息已全部进入速报缓冲后，从优先级最高的一条开始轮播。"""
        if self._report_order_ready or not self._jian_snapshot_seen:
            return
        if self._should_wait_main_snapshot_order() and self.message_queue.qsize() > 0:
            return
        self._report_order_ready = True
        logger.info("轮播顺序已就绪，从优先级最高的一条开始")
        scrolling = self.scrolling_text is not None and self.scrolling_text.is_scrolling()
        if scrolling:
            return
        if self.current_display_type in (None, "loading"):
            self._on_scroll_completed()

    def _switch_to_report_mode(self):
        """实现见 gui.display_cycle。"""
        from gui.display_cycle import switch_to_report_mode as _impl
        return _impl(self)
    def _do_switch_to_report(self, current_msg: MessageItem):
        """实现见 gui.display_cycle。"""
        from gui.display_cycle import do_switch_to_report as _impl
        return _impl(self, current_msg)
    def _prune_cancelled_warning_events(self) -> None:
        """清理过期的已取消预警登记。"""
        now = time.monotonic()
        expired = [k for k, exp in self._cancelled_warning_events.items() if exp <= now]
        for k in expired:
            del self._cancelled_warning_events[k]

    def _remember_cancelled_warning(self, event_id: str) -> None:
        """登记取消事件，抑制同源融合通道后续续报再入队。"""
        eid = str(event_id or "").strip()
        if not eid:
            return
        self._prune_cancelled_warning_events()
        try:
            from utils.event_fusion import event_ids_match_for_fusion
        except Exception:
            event_ids_match_for_fusion = None  # type: ignore
        # 合并已登记的等价 id，避免表膨胀
        if event_ids_match_for_fusion is not None:
            for k in list(self._cancelled_warning_events.keys()):
                if event_ids_match_for_fusion(eid, k):
                    del self._cancelled_warning_events[k]
        self._cancelled_warning_events[eid] = (
            time.monotonic() + float(self._cancelled_warning_ttl_sec)
        )

    def _is_warning_event_cancelled(self, event_id: str) -> bool:
        """该 event_id（含跨源等价 id）是否仍在取消抑制窗内。"""
        eid = str(event_id or "").strip()
        if not eid:
            return False
        self._prune_cancelled_warning_events()
        if eid in self._cancelled_warning_events:
            return True
        try:
            from utils.event_fusion import event_ids_match_for_fusion
        except Exception:
            return False
        for k in self._cancelled_warning_events:
            if event_ids_match_for_fusion(eid, k):
                return True
        return False

    def _show_cancellation_notice(self, source_name: str, cancelled_message: Optional[MessageItem] = None):
        """实现见 gui.display_cycle。"""
        from gui.display_cycle import show_cancellation_notice as _impl
        return _impl(self, source_name, cancelled_message)
    def trigger_alert_simulation(
        self,
        place_name: str = "测试地点",
        magnitude: float = 5.0,
        epi_intensity: float = 7.0) -> bool:
        """实现见 gui.window_lifecycle。"""
        from gui.window_lifecycle import trigger_alert_simulation as _impl
        return _impl(self, place_name, magnitude, epi_intensity)
    def _should_process_data_source_message(self, source_name: str, parsed_data: Dict[str, Any]) -> bool:
        """实现见 gui.message_pipeline。"""
        from gui.message_gate import should_process_data_source_message as _impl
        return _impl(self, source_name, parsed_data)
    def on_message_received(self, source_name: str, parsed_data: Dict[str, Any]):
        """接收到消息时的回调（可能来自后台线程，经信号派发到主线程）"""
        self.message_received_signal.emit(source_name, parsed_data)

    def _process_message_received(self, source_name: str, parsed_data: Dict[str, Any]):
        """实现见 gui.message_pipeline。"""
        from gui.message_pipeline import process_message_received as _impl
        return _impl(self, source_name, parsed_data)
    def _start_deferred_report_image_render(self, msg_item: MessageItem):
        """实现见 gui.display_cycle。"""
        from gui.display_cycle import start_deferred_report_image_render as _impl
        return _impl(self, msg_item)
    def _start_message_processing(self):
        """实现见 gui.message_pipeline。"""
        from gui.message_pipeline import schedule_message_processing as _impl
        return _impl(self)
    def _start_data_sources(self):
        """实现见 gui.window_lifecycle。"""
        from gui.window_lifecycle import start_data_sources as _impl
        return _impl(self)
    def _clean_expired_warnings(self) -> bool:
        """实现见 gui.display_cycle。"""
        from gui.display_cycle import clean_expired_warnings as _impl
        return _impl(self)
    def _is_warning_still_valid(self, message: MessageItem) -> bool:
        """实现见 gui.display_cycle。"""
        from gui.display_cycle import is_warning_still_valid as _impl
        return _impl(self, message)
    def closeEvent(self, event):
        """实现见 gui.window_lifecycle。"""
        from gui.window_lifecycle import close_event as _impl
        return _impl(self, event)
    def send_websocket_message(self, url: str, message: str) -> bool:
        """实现见 gui.window_source_api。"""
        from gui.window_source_api import send_websocket_message as _impl
        return _impl(self, url, message)

    def get_data_source_status(self) -> Dict[str, str]:
        """实现见 gui.window_source_api。"""
        from gui.window_source_api import get_data_source_status as _impl
        return _impl(self)

    def get_parsed_status_keys(self) -> Set[str]:
        """实现见 gui.window_source_api。"""
        from gui.window_source_api import get_parsed_status_keys as _impl
        return _impl(self)

    def get_whews_cea_auth_status(self) -> Tuple[str, str]:
        """实现见 gui.window_source_api。"""
        from gui.window_source_api import get_whews_cea_auth_status as _impl
        return _impl(self)

    @staticmethod
    def _resolve_parse_status_keys(
        source_name: str,
        parsed_data: Optional[Dict[str, Any]]) -> List[str]:
        """实现见 gui.message_pipeline。"""
        from gui.message_pipeline import resolve_parse_status_keys as _impl
        return _impl(source_name, parsed_data)
    def _mark_source_parsed(
        self,
        source_name: str,
        parsed_data: Optional[Dict[str, Any]]) -> None:
        """实现见 gui.window_source_api。"""
        from gui.window_source_api import _mark_source_parsed as _impl
        return _impl(self, source_name, parsed_data)

    def get_data_source_health_snapshot(self) -> Dict[str, Dict[str, Any]]:
        """实现见 gui.window_source_api。"""
        from gui.window_source_api import get_data_source_health_snapshot as _impl
        return _impl(self)

    def send_wolfx_manual_query(self, command: str) -> bool:
        """实现见 gui.window_source_api。"""
        from gui.window_source_api import send_wolfx_manual_query as _impl
        return _impl(self, command)
