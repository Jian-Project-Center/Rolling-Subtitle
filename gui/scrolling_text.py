#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
滚动文本组件
使用QPainter实现高性能滚动，自动处理刷新，解决窗口静止时卡顿问题
"""

from PyQt5.QtWidgets import QOpenGLWidget, QWidget, QApplication
from PyQt5.QtCore import QTimer, Qt, QRectF, pyqtSignal, QElapsedTimer, QThread, QObject
from PyQt5.QtGui import QPainter, QFont, QColor, QPixmap, QImage, QFontMetrics, QSurfaceFormat, QOpenGLContext
from collections import OrderedDict
from typing import Optional, Dict, Tuple, Any, List
from pathlib import Path
import math
import threading
import time
import urllib.request
import ssl

from utils.logger import get_logger

logger = get_logger()


class _AsyncRasterBridge(QObject):
    """
    工作线程 → 主线程投递栅格结果（QueuedConnection）。
    避免在工作线程创建 QPixmap，也比跨线程 QTimer.singleShot 更稳。
    """
    commit_image = pyqtSignal(object, str, object)  # QImage, cache_key, task_id|None
    show_cached = pyqtSignal(str, int)  # cache_key, task_id
    commit_bg = pyqtSignal(int, object, object)  # generation, key, QImage|None
    load_failed = pyqtSignal()  # 清除 loading 状态


from gui.scrolling.fonts import resolve_font_family as _resolve_font_family

class _ScrollingTextMixin:
    """滚动文本逻辑混入（与 QOpenGLWidget 或 QWidget 组合使用）"""
    scroll_completed = pyqtSignal()

    def _init_scrolling(self, config):
        """初始化滚动组件状态（由 ScrollingText / ScrollingTextCPU 的 __init__ 调用）"""
        self.config = config
        self.x_position = 0.0
        self.current_text = ""
        self.current_color = QColor('#01FF00')
        # 阶段一/二：预警正文与提示语分段异色绘制 [(文本, QColor, advance宽度)]
        self._text_segment_paint: Optional[List[Tuple[str, QColor, int]]] = None
        self.current_message_type = None
        self.current_parsed_data = None
        self.current_image_path = None
        self.current_image = None
        self.current_text_image = None
        self._watermark_45_pixmap: Optional[QPixmap] = None
        self._watermark_45_cache_key: Optional[Tuple] = None
        self._watermark_pending_key: Optional[Tuple] = None
        self._watermark_pending_build: Optional[Tuple] = None
        self._watermark_debounce_timer = QTimer(self)
        self._watermark_debounce_timer.setSingleShot(True)
        self._watermark_debounce_timer.setInterval(120)
        self._watermark_debounce_timer.timeout.connect(self._rebuild_watermark_deferred)
        self._screen_change_bound_handle = None
        self._last_screen_name: Optional[str] = None
        self._last_screen_hz: float = 0.0
        self._last_dpr_q: int = 100
        font_family = getattr(config.gui_config, 'font_family', None) or "SimSun"
        resolved_family = _resolve_font_family(font_family, config.gui_config.font_size)
        self.font = QFont(resolved_family, config.gui_config.font_size)
        self.font.setBold(getattr(config.gui_config, 'font_bold', False))
        self.font.setItalic(getattr(config.gui_config, 'font_italic', False))
        self.font.setStyleStrategy(QFont.PreferAntialias)
        if hasattr(QFont, 'PreferNoHinting'):
            self.font.setHintingPreference(QFont.PreferNoHinting)
        elif hasattr(QFont, 'HintingPreference') and hasattr(QFont.HintingPreference, 'PreferNoHinting'):
            self.font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
        logger.info(f"使用字体: {self.font.family()}, 大小: {config.gui_config.font_size}pt, 加粗: {self.font.bold()}, 倾斜: {self.font.italic()}")
        # 实际绘制字体：默认与 self.font 一致；若当前字体不支持中文则整句回退，避免时间与正文显示成两套字形
        self._render_font = QFont(self.font)
        self._image_cache: Dict[str, QPixmap] = {}
        self._image_cache_lock = threading.Lock()
        gc = config.gui_config
        self._image_cache_max = max(4, int(getattr(gc, "image_cache_max", 16) or 16))
        self._text_texture_cache: OrderedDict[Tuple[str, str, int], QPixmap] = OrderedDict()
        self._text_texture_cache_lock = threading.Lock()
        self._text_texture_cache_max = max(4, int(getattr(gc, "text_texture_cache_max", 10) or 10))
        self._pil_font_cache: Dict[int, Any] = {}
        self._pil_font_cache_lock = threading.Lock()
        self._current_load_task_id = 0
        self._cached_text_width = 0
        self._cached_image_width = 0
        self._image_after_text = False  # 为 True 时图片绘制在文字之后（如 CMT 沙滩球在消息末尾）
        self._last_scroll_time = time.time()
        self._elapsed = QElapsedTimer()
        self._elapsed.start()
        self._is_loading = False
        self._loading_lock = threading.Lock()
        self._is_scrolling = False
        self._scrolling_lock = threading.Lock()
        # 自定义背景缓存：(resolved_path, w, h, blur_radius) -> QPixmap；构建在后台线程完成
        self._bg_pixmap_cache: Optional[QPixmap] = None
        self._bg_pixmap_cache_key: Optional[Tuple] = None
        self._bg_load_generation = 0
        self._bg_pending_key: Optional[Tuple] = None
        self._bg_loading_key: Optional[Tuple] = None
        self._bg_debounce_timer = QTimer(self)
        self._bg_debounce_timer.setSingleShot(True)
        # 略加长防抖：跨屏 DPI/尺寸抖动时合并多次 resize，避免后台线程堆积
        self._bg_debounce_timer.setInterval(150)
        self._bg_debounce_timer.timeout.connect(self._start_pending_background_load)

        # 跨线程栅格投递（图片 / 背景）
        self._raster_bridge = _AsyncRasterBridge(self)
        self._raster_bridge.commit_image.connect(self._commit_loaded_qimage)
        self._raster_bridge.show_cached.connect(self._update_image_display_from_cache)
        self._raster_bridge.commit_bg.connect(self._commit_background_qimage)
        self._raster_bridge.load_failed.connect(lambda: self.set_loading(False))

        # 有感/强有感红屏背景闪烁状态（整栏背景交替）
        self._alert_flash_enabled = False
        self._alert_flash_on = False
        self._alert_flash_color = QColor('#FF0000')
        self._alert_flash_timer = QTimer(self)
        self._alert_flash_timer.setTimerType(Qt.PreciseTimer)
        self._alert_flash_timer.timeout.connect(self._on_alert_flash_timeout)

        # 左侧固定「地震预警」红底白字条闪烁（与整栏红闪互斥）
        self._lead_badge_enabled = False
        self._lead_badge_on = False
        self._lead_badge_flash_color = QColor("#FF0000")
        self._lead_badge_dim_color = QColor("#8B0000")
        self._lead_badge_timer = QTimer(self)
        self._lead_badge_timer.setTimerType(Qt.PreciseTimer)
        self._lead_badge_timer.timeout.connect(self._on_lead_badge_timeout)

        self.timer = QTimer(self)
        # 滚动流畅优先：PreciseTimer 保证帧间隔稳定；占用由性能档的 target_fps/缓存等控制
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self._scroll)
        self._timer_interval = self._compute_timer_interval()
        self.timer.start(self._timer_interval)
        logger.info(
            f"定时器间隔设置为: {self._timer_interval}ms (PreciseTimer, "
            f"目标帧率: {max(1, int(config.gui_config.target_fps or 30))}fps, "
            f"VSync: {'开启' if config.gui_config.vsync_enabled else '关闭'})"
        )
        self.setStyleSheet(f"background-color: {config.gui_config.bg_color};")
        # 启动后尽快预取背景，避免首帧才开始防抖等待
        QTimer.singleShot(0, self._prefetch_background_if_needed)
        QTimer.singleShot(0, self._bind_screen_change_handler)

    # ---- scrolling 子模块委托（P5） ----
    @staticmethod
    def _quantize_dim(value: int, step: int = 8) -> int:
        from gui.scrolling.paint_background import _quantize_dim
        return _quantize_dim(value, step)

    def _device_pixel_ratio_q(self) -> int:
        from gui.scrolling.paint_background import _device_pixel_ratio_q
        return _device_pixel_ratio_q(self)

    def _cache_wh(self) -> Tuple[int, int]:
        from gui.scrolling.paint_background import _cache_wh
        return _cache_wh(self)

    def _image_cache_height(self) -> int:
        from gui.scrolling.paint_background import _image_cache_height
        return _image_cache_height(self)

    def _prefetch_background_if_needed(self) -> None:
        from gui.scrolling.paint_background import _prefetch_background_if_needed
        return _prefetch_background_if_needed(self)

    def _build_watermark_45_pixmap(self, w: int, h: int, watermark_text: str, wm_font: QFont, wm_color: QColor) -> QPixmap:
        from gui.scrolling.paint_background import _build_watermark_45_pixmap
        return _build_watermark_45_pixmap(self, w, h, watermark_text, wm_font, wm_color)

    def _resolve_background_image_file(self) -> str:
        from gui.scrolling.paint_background import _resolve_background_image_file
        return _resolve_background_image_file(self)

    def _invalidate_background_cache(self, clear_pixmap: bool = True) -> None:
        from gui.scrolling.paint_background import _invalidate_background_cache
        return _invalidate_background_cache(self, clear_pixmap)

    @staticmethod
    def _build_background_qimage(w: int, h: int, path: str, blur_radius: int) -> Optional[QImage]:
        from gui.scrolling.paint_background import _build_background_qimage
        return _build_background_qimage(w, h, path, blur_radius)

    def _schedule_background_load(self, key: Tuple) -> None:
        from gui.scrolling.paint_background import _schedule_background_load
        return _schedule_background_load(self, key)

    def _start_pending_background_load(self) -> None:
        from gui.scrolling.paint_background import _start_pending_background_load
        return _start_pending_background_load(self)

    def _load_background_async(self, generation: int, key: Tuple) -> None:
        from gui.scrolling.paint_background import _load_background_async
        return _load_background_async(self, generation, key)

    def _current_background_key(self) -> Optional[Tuple]:
        from gui.scrolling.paint_background import _current_background_key
        return _current_background_key(self)

    @staticmethod
    def _bg_keys_compatible(a: Optional[Tuple], b: Optional[Tuple]) -> bool:
        from gui.scrolling.paint_background import _bg_keys_compatible
        return _bg_keys_compatible(a, b)

    def _commit_background_qimage(
        self,
        generation: int,
        key: Tuple,
        image: Optional[QImage],
    ) -> None:
        from gui.scrolling.paint_background import _commit_background_qimage
        return _commit_background_qimage(self, generation, key, image)

    def _get_cached_background_pixmap(self) -> Optional[QPixmap]:
        from gui.scrolling.paint_background import _get_cached_background_pixmap
        return _get_cached_background_pixmap(self)

    def _paint_window_background(self, painter: QPainter, base_bg: QColor) -> None:
        from gui.scrolling.paint_background import _paint_window_background
        return _paint_window_background(self, painter, base_bg)

    def _draw_background_watermark(self, painter: QPainter, bg_color: QColor) -> None:
        from gui.scrolling.paint_background import _draw_background_watermark
        return _draw_background_watermark(self, painter, bg_color)

    def _rebuild_watermark_deferred(self) -> None:
        from gui.scrolling.paint_background import _rebuild_watermark_deferred
        return _rebuild_watermark_deferred(self)

    def _contains_cjk(self, text: str) -> bool:
        from gui.scrolling.paint_text import _contains_cjk
        return _contains_cjk(self, text)

    def _font_supports_text(self, font: QFont, text: str) -> bool:
        from gui.scrolling.paint_text import _font_supports_text
        return _font_supports_text(self, font, text)

    def _resolve_render_font_for_text(self, text: str) -> QFont:
        from gui.scrolling.paint_text import _resolve_render_font_for_text
        return _resolve_render_font_for_text(self, text)

    def _clear_lead_badge_if_not_alert_hint_content(self) -> None:
        from gui.scrolling.paint_text import _clear_lead_badge_if_not_alert_hint_content
        return _clear_lead_badge_if_not_alert_hint_content(self)

    def _get_lead_badge_width(self) -> int:
        from gui.scrolling.paint_text import _get_lead_badge_width
        return _get_lead_badge_width(self)

    def _paint_content(self, painter: QPainter):
        from gui.scrolling.paint_text import _paint_content
        return _paint_content(self, painter)

    def _render_text_to_image(self, text: str, color: QColor) -> Optional[QPixmap]:
        from gui.scrolling.paint_text import _render_text_to_image
        return _render_text_to_image(self, text, color)

    def _screen_refresh_hz(self) -> float:
        from gui.scrolling.scroll_state import _screen_refresh_hz
        return _screen_refresh_hz(self)

    def _compute_timer_interval(self) -> int:
        from gui.scrolling.scroll_state import _compute_timer_interval
        return _compute_timer_interval(self)

    def _sync_timer_to_screen(self, *, force_log: bool = False) -> None:
        from gui.scrolling.scroll_state import _sync_timer_to_screen
        return _sync_timer_to_screen(self, force_log=force_log)

    def _bind_screen_change_handler(self) -> None:
        from gui.scrolling.scroll_state import _bind_screen_change_handler
        return _bind_screen_change_handler(self)

    def _on_window_screen_changed(self, screen) -> None:
        from gui.scrolling.scroll_state import _on_window_screen_changed
        return _on_window_screen_changed(self, screen)

    def is_scrolling(self) -> bool:
        from gui.scrolling.scroll_state import is_scrolling
        return is_scrolling(self)

    def _ensure_timer_stopped(self):
        from gui.scrolling.scroll_state import _ensure_timer_stopped
        return _ensure_timer_stopped(self)

    def _ensure_timer_running(self):
        from gui.scrolling.scroll_state import _ensure_timer_running
        return _ensure_timer_running(self)

    def showEvent(self, event):
        from gui.scrolling.scroll_state import showEvent
        return showEvent(self, event)

    def hideEvent(self, event):
        from gui.scrolling.scroll_state import hideEvent
        return hideEvent(self, event)

    def _scroll(self, *, force_immediate_paint: bool = False):
        from gui.scrolling.scroll_state import _scroll
        return _scroll(self, force_immediate_paint=force_immediate_paint)

    def show_loading_message(self):
        from gui.scrolling.content import show_loading_message
        return show_loading_message(self)

    def set_loading(self, loading: bool):
        from gui.scrolling.content import set_loading
        return set_loading(self, loading)

    def is_loading(self) -> bool:
        from gui.scrolling.content import is_loading
        return is_loading(self)

    def _get_color_for_message_type(self, message_type: Optional[str], parsed_data: Optional[Dict[str, Any]] = None) -> QColor:
        from gui.scrolling.content import _get_color_for_message_type
        return _get_color_for_message_type(self, message_type, parsed_data)

    def _get_validated_color(self, color_str: str, message_type: Optional[str] = None) -> QColor:
        from gui.scrolling.content import _get_validated_color
        return _get_validated_color(self, color_str, message_type)

    def _on_alert_flash_timeout(self):
        from gui.scrolling.content import _on_alert_flash_timeout
        return _on_alert_flash_timeout(self)

    def _on_lead_badge_timeout(self):
        from gui.scrolling.content import _on_lead_badge_timeout
        return _on_lead_badge_timeout(self)

    def set_lead_earthquake_badge_flashing(
        self,
        enabled: bool,
        interval_ms: int = 400,
        flash_color: str = "#FF0000",
    ) -> None:
        from gui.scrolling.content import set_lead_earthquake_badge_flashing
        return set_lead_earthquake_badge_flashing(self, enabled, interval_ms, flash_color)

    def set_alert_flashing(self, enabled: bool, color: str = '#FF0000', interval_ms: int = 400):
        from gui.scrolling.content import set_alert_flashing
        return set_alert_flashing(self, enabled, color, interval_ms)

    def apply_config_changes(self):
        from gui.scrolling.content import apply_config_changes
        return apply_config_changes(self)

    def reset_position(self):
        from gui.scrolling.content import reset_position
        return reset_position(self)

    def _is_image_url(self, image_path: str) -> bool:
        from gui.scrolling.content import _is_image_url
        return _is_image_url(self, image_path)

    def _fetch_image_bytes_from_url(self, url: str, timeout: int = 12, max_retries: int = 3, retry_delay: float = 2.0) -> Optional[bytes]:
        from gui.scrolling.content import _fetch_image_bytes_from_url
        return _fetch_image_bytes_from_url(self, url, timeout, max_retries, retry_delay)

    @staticmethod
    def _scale_qimage_to_height(image: QImage, target_height: int) -> QImage:
        from gui.scrolling.content import _scale_qimage_to_height
        return _scale_qimage_to_height(image, target_height)

    def _put_pixmap_in_image_cache(self, cache_key: str, pixmap: QPixmap) -> None:
        from gui.scrolling.content import _put_pixmap_in_image_cache
        return _put_pixmap_in_image_cache(self, cache_key, pixmap)

    def _commit_loaded_qimage(
        self,
        image: QImage,
        cache_key: str,
        task_id: Optional[int] = None,
    ) -> None:
        from gui.scrolling.content import _commit_loaded_qimage
        return _commit_loaded_qimage(self, image, cache_key, task_id)

    def _update_image_display_from_cache(self, cache_key: str, task_id: int) -> None:
        from gui.scrolling.content import _update_image_display_from_cache
        return _update_image_display_from_cache(self, cache_key, task_id)

    def preload_image_url(self, url: str) -> None:
        from gui.scrolling.content import preload_image_url
        return preload_image_url(self, url)

    def _do_preload_url(self, url: str, window_height: int) -> None:
        from gui.scrolling.content import _do_preload_url
        return _do_preload_url(self, url, window_height)

    def _load_image_async(self, image_path: str, task_id: int, window_height: Optional[int] = None):
        from gui.scrolling.content import _load_image_async
        return _load_image_async(self, image_path, task_id, window_height)

    def _update_image_display(self, pixmap: QPixmap, task_id: int):
        from gui.scrolling.content import _update_image_display
        return _update_image_display(self, pixmap, task_id)

    def update_text(self, text: str, color: str, image_path: Optional[str] = None, force: bool = False, message_type: Optional[str] = None, parsed_data: Optional[Dict[str, Any]] = None, fallback_image_path: Optional[str] = None, image_after_text: bool = False, text_color_segments: Optional[List[Tuple[str, str]]] = None):
        from gui.scrolling.content import update_text
        return update_text(self, text, color, image_path, force, message_type, parsed_data, fallback_image_path, image_after_text, text_color_segments)


class ScrollingText(QOpenGLWidget, _ScrollingTextMixin):
    """滚动文本组件（GPU/OpenGL 渲染）"""
    
    def __init__(self, config):
        """初始化 OpenGL 硬件加速滚动组件并配置 VSync/抗锯齿。"""
        fmt = QSurfaceFormat()
        swap_interval = 1 if config.gui_config.vsync_enabled else 0
        fmt.setSwapInterval(swap_interval)
        fmt.setRenderableType(QSurfaceFormat.OpenGL)
        fmt.setProfile(QSurfaceFormat.CompatibilityProfile)
        fmt.setVersion(2, 1)
        # 2D 滚动字幕不需要深度/模板缓冲，可明显降低显存占用
        fmt.setDepthBufferSize(0)
        fmt.setStencilBufferSize(0)
        try:
            msaa = int(getattr(config.gui_config, "opengl_msaa_samples", 0) or 0)
        except (TypeError, ValueError):
            msaa = 0
        if msaa not in (0, 2, 4, 8):
            msaa = 0
        fmt.setSamples(msaa)
        fmt.setSwapBehavior(QSurfaceFormat.DoubleBuffer)
        fmt.setOption(QSurfaceFormat.DeprecatedFunctions, False)
        super().__init__()
        self.setFormat(fmt)
        self._init_scrolling(config)
        logger.info(
            f"滚动组件使用 QOpenGLWidget 硬件加速"
            f"（VSync: {'开启' if config.gui_config.vsync_enabled else '关闭'}, MSAA: {msaa}x）"
        ) 
    def initializeGL(self):
        """OpenGL初始化（QOpenGLWidget要求），并校验垂直同步与硬件加速是否生效"""
        try:
            context = QOpenGLContext.currentContext()
            if context:
                surface = context.surface()
                if surface:
                    fmt = surface.format()
                    vsync_status = "开启" if fmt.swapInterval() > 0 else "关闭"
                    logger.info(f"OpenGL 上下文已就绪 | 垂直同步: {vsync_status} | 渲染类型: OpenGL（硬件加速）")
                else:
                    logger.warning("无法获取 OpenGL 表面，渲染可能降级")
            else:
                logger.warning("无法获取 OpenGL 上下文，将使用软件渲染")
        except Exception as e:
            logger.error(f"OpenGL 初始化失败: {e}")
            import traceback
            logger.exception("详细错误信息:")
    
    def resizeGL(self, width: int, height: int):
        """OpenGL窗口大小改变时调用（QOpenGLWidget要求）"""
        # OpenGL 视口会随 resizeGL 自动更新，此处无需手动设置
        pass
    
    def paintGL(self):
        """OpenGL绘制方法（QOpenGLWidget要求，替代paintEvent）"""
        painter = QPainter(self)
        self._paint_content(painter)


class ScrollingTextCPU(_ScrollingTextMixin, QWidget):
    """滚动文本组件（CPU/软件 渲染）"""
    
    def __init__(self, config):
        """初始化 CPU 软件渲染滚动组件（低配/无 OpenGL 时使用）。"""
        super().__init__()
        # 由本控件完全负责绘制，避免系统/样式清屏导致窗口不显示
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)
        self.setAutoFillBackground(False)
        self._init_scrolling(config)
        logger.info("滚动组件使用 QWidget 软件渲染（CPU）")

    def paintEvent(self, event):
        """软件绘制（QWidget）"""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        self._paint_content(painter)
