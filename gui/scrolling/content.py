#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""滚动字幕：文案更新、气象图标异步加载、预警闪烁与热配置。"""
from __future__ import annotations

import ssl
import threading
import time
import urllib.request
from collections import OrderedDict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PyQt5.QtCore import Qt, QTimer, QThread
from PyQt5.QtGui import QColor, QPixmap, QImage, QSurfaceFormat, QFont, QFontMetrics
from PyQt5.QtWidgets import QApplication

from utils.logger import get_logger
from gui.scrolling.fonts import resolve_font_family

logger = get_logger()


def show_loading_message(widget):
    """显示加载提示消息（供 ScrollingText / ScrollingTextCPU 共用）"""
    try:
        loading_text = "正在加载数据，请稍后......"
        loading_color = '#01FF00'
        widget.set_loading(True)
        widget.update_text(loading_text, loading_color, None, force=True)
        logger.info("显示加载提示：正在加载数据，请稍后......")
    except Exception as e:
        logger.error(f"显示加载提示失败: {e}")

def set_loading(widget, loading: bool):
    """设置加载状态（供 ScrollingText / ScrollingTextCPU 共用）"""
    with widget._loading_lock:
        widget._is_loading = loading

def is_loading(widget):
    """检查是否正在加载（供 ScrollingText / ScrollingTextCPU 共用）"""
    with widget._loading_lock:
        return widget._is_loading

def _get_color_for_message_type(widget, message_type: Optional[str], parsed_data: Optional[Dict[str, Any]] = None):
    """根据消息类型获取文本颜色（供 ScrollingText / ScrollingTextCPU 共用）"""
    try:
        if message_type == 'weather':
            if parsed_data:
                from utils.message_processor import MessageProcessor
                processor = MessageProcessor()
                color_str = processor.get_message_color('weather', parsed_data)
                return widget._get_validated_color(color_str, message_type)
            if widget.current_color.isValid() and widget.current_color.name().upper() != widget.config.gui_config.bg_color.upper():
                return widget.current_color
            return widget._get_validated_color('#FFF500', message_type)
        elif message_type == 'report':
            if parsed_data and parsed_data.get('is_tsunami'):
                from utils.message_processor import MessageProcessor
                processor = MessageProcessor()
                color_str = processor.get_message_color('report', parsed_data)
                return widget._get_validated_color(color_str, message_type)
            return widget._get_validated_color(widget.config.message_config.report_color, message_type)
        elif message_type == 'warning':
            return widget._get_validated_color(widget.config.message_config.warning_color, message_type)
        elif message_type == 'custom_text':
            color_str = getattr(widget.config.message_config, 'custom_text_color', None) or '#01FF00'
            return widget._get_validated_color(color_str, message_type)
        else:
            return widget._get_validated_color('#01FF00', message_type)
    except Exception as e:
        logger.error(f"获取消息颜色失败: {e}", exc_info=True)
        if message_type == 'weather':
            if widget.current_color.isValid() and widget.current_color.name().upper() != widget.config.gui_config.bg_color.upper():
                return widget.current_color
            return widget._get_validated_color('#FFF500', message_type)
        elif message_type == 'report':
            return widget._get_validated_color(widget.config.message_config.report_color, message_type)
        elif message_type == 'warning':
            return widget._get_validated_color(widget.config.message_config.warning_color, message_type)
        elif message_type == 'custom_text':
            return widget._get_validated_color(getattr(widget.config.message_config, 'custom_text_color', None) or '#01FF00', message_type)
        return widget._get_validated_color('#01FF00', message_type)

def _get_validated_color(widget, color_str: str, message_type: Optional[str] = None):
    """验证并修正颜色（供 ScrollingText / ScrollingTextCPU 共用）"""
    try:
        color = QColor(color_str)
        if not color.isValid():
            color = QColor('#01FF00')
        bg_color_str = widget.config.gui_config.bg_color
        bg_color = QColor(bg_color_str)
        if color.rgb() == bg_color.rgb():
            if message_type == 'report':
                color = QColor(widget.config.message_config.report_color)
            elif message_type == 'warning':
                color = QColor(widget.config.message_config.warning_color)
            elif message_type == 'weather':
                color = QColor('#FFF500')
            elif message_type == 'custom_text':
                color = QColor(getattr(widget.config.message_config, 'custom_text_color', None) or '#01FF00')
            else:
                color = QColor('#01FF00')
            if color.rgb() == bg_color.rgb():
                color = QColor('#FFFFFF') if bg_color_str.upper() in ('BLACK', '#000000', 'BLACK') else QColor('#FFFF00')
        return color
    except Exception as e:
        logger.error(f"验证颜色失败: {e}", exc_info=True)
        return QColor('#FFFFFF')

def _on_alert_flash_timeout(widget):
    """红色背景闪烁计时器回调，仅切换背景开关并请求重绘。"""
    try:
        if not widget._alert_flash_enabled:
            return
        widget._alert_flash_on = not widget._alert_flash_on
        widget.update()
    except Exception as e:
        logger.debug(f"更新红屏闪烁状态失败: {e}")

def _on_lead_badge_timeout(widget):
    """左侧「地震预警」红条明暗交替闪烁。"""
    try:
        if not widget._lead_badge_enabled:
            return
        widget._lead_badge_on = not widget._lead_badge_on
        widget.update()
        try:
            widget.repaint()
        except Exception:
            pass
    except Exception as e:
        logger.debug(f"更新地震预警条闪烁状态失败: {e}")

def set_lead_earthquake_badge_flashing(widget, enabled: bool, interval_ms: int = 400, flash_color: str = "#FF0000",):
    """
    启用/关闭左侧固定「地震预警」红底白字闪烁条（与整栏 set_alert_flashing 互斥）。

    启用时主滚动内容从红条右侧开始，不遮挡红条。
    """
    try:
        widget._lead_badge_enabled = bool(enabled)
        if not widget._lead_badge_enabled:
            widget._lead_badge_on = False
            if widget._lead_badge_timer.isActive():
                widget._lead_badge_timer.stop()
            widget.update()
            return

        c = QColor(flash_color or "#FF0000")
        if not c.isValid():
            c = QColor("#FF0000")
        widget._lead_badge_flash_color = c
        # 暗相与亮红拉开差距，否则两态都像「整红条」看不出在闪
        dim = QColor("#120000")
        dim.setAlpha(255)
        widget._lead_badge_dim_color = dim

        if widget._alert_flash_enabled:
            widget._alert_flash_enabled = False
            widget._alert_flash_on = False
            if widget._alert_flash_timer.isActive():
                widget._alert_flash_timer.stop()

        interval = max(50, min(2000, int(interval_ms or 400)))
        widget._lead_badge_timer.setInterval(interval)
        widget._lead_badge_on = True
        widget._lead_badge_timer.stop()
        widget._lead_badge_timer.start()
        widget.update()
        try:
            widget.repaint()
        except Exception:
            pass
    except Exception as e:
        logger.error(f"设置地震预警条闪烁失败: {e}")

def set_alert_flashing(widget, enabled: bool, color: str = '#FF0000', interval_ms: int = 400):
    """
    启用/关闭红色背景闪烁（仅背景闪烁，文字颜色不变）。

    Args:
        enabled: 是否启用闪烁
        color: 背景闪烁使用的颜色
        interval_ms: 闪烁间隔（毫秒）
    """
    try:
        if enabled and getattr(widget, "_lead_badge_enabled", False):
            widget.set_lead_earthquake_badge_flashing(False)
        widget._alert_flash_enabled = bool(enabled)
        if not widget._alert_flash_enabled:
            widget._alert_flash_on = False
            if widget._alert_flash_timer.isActive():
                widget._alert_flash_timer.stop()
            widget.update()
            return

        c = QColor(color)
        if not c.isValid():
            c = QColor('#FF0000')
        widget._alert_flash_color = c

        interval = max(50, min(2000, int(interval_ms or 400)))
        widget._alert_flash_timer.setInterval(interval)
        if not widget._alert_flash_timer.isActive():
            widget._alert_flash_on = True
            widget._alert_flash_timer.start()
        widget.update()
    except Exception as e:
        logger.error(f"设置红屏闪烁失败: {e}")

def apply_config_changes(widget):
    """应用配置变更（热修改），供 ScrollingText / ScrollingTextCPU 共用。OpenGL 仅在有 format/setFormat 时更新 VSync。"""
    try:
        logger.debug("开始应用滚动文本组件配置热修改...")
        new_text_speed = widget.config.gui_config.text_speed
        logger.info(f"滚动速度已更新（配置热修改）: {new_text_speed:.1f}")
        new_font_size = widget.config.gui_config.font_size
        new_font_family = getattr(widget.config.gui_config, 'font_family', None) or "SimSun"
        new_font_bold = getattr(widget.config.gui_config, 'font_bold', False)
        new_font_italic = getattr(widget.config.gui_config, 'font_italic', False)
        font_changed = (
            widget.font.pointSize() != new_font_size
            or widget.font.family() != new_font_family
            or widget.font.bold() != new_font_bold
            or widget.font.italic() != new_font_italic
        )
        if font_changed:
            logger.debug(f"字体热更新: 请求字体「{new_font_family}」")
            resolved_family = resolve_font_family(new_font_family, new_font_size)
            widget.font.setPointSize(new_font_size)
            widget.font.setFamily(resolved_family)
            widget.font.setBold(new_font_bold)
            widget.font.setItalic(new_font_italic)
            widget.font.setStyleStrategy(QFont.PreferAntialias)
            logger.info(f"字体已更新: {widget.font.family()}, {widget.font.pointSize()}pt, 加粗: {widget.font.bold()}, 倾斜: {widget.font.italic()}")
            with widget._text_texture_cache_lock:
                widget._text_texture_cache.clear()
            with widget._pil_font_cache_lock:
                widget._pil_font_cache.clear()
            if widget.current_text:
                widget._render_font = widget._resolve_render_font_for_text(widget.current_text)
                widget._cached_text_width = QFontMetrics(widget._render_font).horizontalAdvance(widget.current_text)
        # 仅 OpenGL 控件有 format/setFormat，ScrollingTextCPU 跳过
        if hasattr(widget, 'setFormat') and callable(getattr(widget, 'format', None)):
            try:
                fmt = widget.format()
                new_vsync = 1 if widget.config.gui_config.vsync_enabled else 0
                if fmt.swapInterval() != new_vsync:
                    fmt.setSwapInterval(new_vsync)
                    widget.setFormat(fmt)
                    logger.info(f"VSync已更新: {'开启' if new_vsync == 1 else '关闭'}")
            except Exception as e:
                logger.debug(f"更新 VSync 失败（非 OpenGL 控件可忽略）: {e}")
        widget._sync_timer_to_screen(force_log=True)
        gc = widget.config.gui_config
        widget._image_cache_max = max(4, int(getattr(gc, "image_cache_max", 16) or 16))
        widget._text_texture_cache_max = max(
            4, int(getattr(gc, "text_texture_cache_max", 10) or 10)
        )
        # 水印相关配置变更：作废缓存，由绘制路径防抖重建
        widget._watermark_45_cache_key = None
        widget._watermark_pending_key = None
        widget._watermark_pending_build = None
        new_bg_color = widget.config.gui_config.bg_color
        widget.setStyleSheet(f"background-color: {new_bg_color};")
        # 背景变更：作废进行中加载；有新路径时保留旧图作过渡，避免闪纯色
        new_bg_path = widget._resolve_background_image_file()
        if not new_bg_path:
            widget._invalidate_background_cache(clear_pixmap=True)
        else:
            old_key = widget._bg_pixmap_cache_key
            widget._invalidate_background_cache(clear_pixmap=False)
            if old_key is not None and old_key[0] != new_bg_path:
                widget._bg_pixmap_cache = None
                widget._bg_pixmap_cache_key = None
        widget.update()
        if widget.current_text and widget.current_message_type:
            old_color = widget.current_color.name().upper()
            if widget.current_message_type == 'weather':
                new_color_obj = widget.current_color
            else:
                new_color_obj = widget._get_color_for_message_type(widget.current_message_type, None)
            new_color_str = new_color_obj.name().upper()
            color_updated = (old_color != new_color_str)
            if color_updated:
                widget.current_color = new_color_obj
            widget.current_text_image = None
            with widget._text_texture_cache_lock:
                widget._text_texture_cache.clear()
            with widget._pil_font_cache_lock:
                widget._pil_font_cache.clear()
            if widget.current_text:
                widget._render_font = widget._resolve_render_font_for_text(widget.current_text)
                widget._cached_text_width = QFontMetrics(widget._render_font).horizontalAdvance(widget.current_text)
                widget.update()
        logger.debug("滚动文本组件配置热修改应用完成")
    except Exception as e:
        logger.error(f"应用滚动文本组件配置热修改失败: {e}")
        import traceback
        logger.exception("详细错误信息:")
    widget._last_scroll_time = time.time()
    widget.update()

def reset_position(widget):
    """重置文本位置到右侧（供 ScrollingText / ScrollingTextCPU 共用）"""
    w = float(widget.width() if widget.width() > 1 else widget.config.gui_config.window_width)
    widget.x_position = w - float(widget._get_lead_badge_width())

def _is_image_url(widget, image_path: str):
    """判断是否为远程图片 URL"""
    return isinstance(image_path, str) and image_path.startswith(('http://', 'https://'))

def _fetch_image_bytes_from_url(widget, url: str, timeout: int = 12, max_retries: int = 3, retry_delay: float = 2.0):
    """
    带重试的远程图片拉取：优先校验证书；仅在 SSL 失败时回退到不校验（兼容部分气象图源）。
    """
    if not url or not isinstance(url, str):
        return None
    from utils.safe_image import MAX_IMAGE_BYTES

    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    verify_ctx = ssl.create_default_context()
    insecure_ctx = ssl.create_default_context()
    insecure_ctx.check_hostname = False
    insecure_ctx.verify_mode = ssl.CERT_NONE

    last_exc: Optional[BaseException] = None
    for attempt in range(1, max_retries + 1):
        # 先严格校验，再对 SSL 错误回退 insecure（同一次尝试内）
        for use_insecure in (False, True):
            ctx = insecure_ctx if use_insecure else verify_ctx
            try:
                with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                    # 限制读取体积，避免超大图占满内存
                    chunks: List[bytes] = []
                    total = 0
                    while True:
                        chunk = resp.read(1024 * 256)
                        if not chunk:
                            break
                        total += len(chunk)
                        if total > MAX_IMAGE_BYTES:
                            logger.warning(
                                f"远程图片超过大小上限已中止: {url[:60]}... ({total} bytes)"
                            )
                            return None
                        chunks.append(chunk)
                    if use_insecure:
                        logger.debug(f"远程图片 SSL 回退为不校验: {url[:60]}...")
                    return b"".join(chunks)
            except ssl.SSLError as e:
                last_exc = e
                if not use_insecure:
                    continue  # 同一次 attempt 再试 insecure
                break
            except Exception as e:  # 超时、连接错误、HTTPError 等
                last_exc = e
                break
        logger.warning(
            f"从 URL 加载图片失败(第{attempt}次): {url[:60]}..., {type(last_exc).__name__}: {last_exc}"
        )
        if attempt < max_retries:
            try:
                time.sleep(retry_delay)
            except Exception:
                pass
    if last_exc is not None:
        logger.warning(
            f"从 URL 加载图片失败(已重试 {max_retries} 次): {url[:60]}..., {type(last_exc).__name__}: {last_exc}"
        )
    return None

def _scale_qimage_to_height(image: QImage, target_height: int):
    """按目标高度等比缩放 QImage（可在工作线程调用）。"""
    if image.isNull() or target_height <= 0 or image.height() <= target_height:
        return image
    ratio = target_height / image.height()
    new_width = max(1, int(image.width() * ratio))
    return image.scaled(new_width, target_height, Qt.KeepAspectRatio, Qt.SmoothTransformation)

def _put_pixmap_in_image_cache(widget, cache_key: str, pixmap: QPixmap):
    """主线程写入图片缓存并按条数淘汰最旧项。"""
    with widget._image_cache_lock:
        widget._image_cache[cache_key] = pixmap
        max_img = int(getattr(widget, "_image_cache_max", 24) or 24)
        while len(widget._image_cache) > max_img:
            oldest_key = next(iter(widget._image_cache))
            del widget._image_cache[oldest_key]

def _commit_loaded_qimage(widget, image: QImage, cache_key: str, task_id: Optional[int] = None,):
    """主线程：QImage → QPixmap，写入缓存；若带 task_id 则刷新显示。"""
    try:
        if image is None or image.isNull():
            if task_id is not None:
                widget.set_loading(False)
            return
        pixmap = QPixmap.fromImage(image)
        if pixmap.isNull():
            if task_id is not None:
                widget.set_loading(False)
            return
        widget._put_pixmap_in_image_cache(cache_key, pixmap)
        if task_id is not None:
            widget._update_image_display(pixmap, task_id)
        else:
            logger.info(f"气象预警图片预加载完成: {cache_key[:80]}")
    except Exception as e:
        logger.warning(f"提交加载图片到主线程失败: {e}")
        if task_id is not None:
            widget.set_loading(False)

def _update_image_display_from_cache(widget, cache_key: str, task_id: int):
    """主线程：按 cache_key 取 QPixmap 并显示（避免工作线程触碰 QPixmap）。"""
    pixmap = None
    with widget._image_cache_lock:
        pixmap = widget._image_cache.get(cache_key)
    if pixmap is None:
        widget.set_loading(False)
        return
    widget._update_image_display(pixmap, task_id)

def preload_image_url(widget, url: str):
    """
    预加载远程图片 URL 到缓存（仅写入缓存，不刷新界面）。
    收到气象预警且图片为 NMC URL 时调用，轮播到该条时即可命中缓存并立即显示图标。
    """
    if not widget._is_image_url(url):
        return

    def start():
        """在主线程安全启动图片预加载后台线程。"""
        window_height = widget._image_cache_height()
        cache_key = f"{url}_{window_height}"
        with widget._image_cache_lock:
            if cache_key in widget._image_cache:
                return
            for offset in (-16, -8, 8, 16):
                h = window_height + offset
                if h > 0 and f"{url}_{h}" in widget._image_cache:
                    return
        logger.info(f"气象预警 NMC 图片预加载已启动: {url[:60]}...")
        threading.Thread(
            target=widget._do_preload_url,
            args=(url, window_height),
            daemon=True,
            name="PreloadImageUrl"
        ).start()

    app = QApplication.instance()
    if app and QThread.currentThread() == app.thread():
        start()
    else:
        QTimer.singleShot(0, start)

def _do_preload_url(widget, url: str, window_height: int):
    """后台线程：请求 URL，用 QImage 解码/缩放，回主线程写入 QPixmap 缓存。"""
    try:
        from utils.safe_image import load_qimage_from_bytes_capped

        data = widget._fetch_image_bytes_from_url(url, timeout=12, max_retries=3, retry_delay=2.0)
        if not data:
            logger.warning(f"气象预警图片预加载失败(已重试 3 次): {url}")
            return
        image = load_qimage_from_bytes_capped(data)
        if image is None or image.isNull():
            logger.warning(f"预加载图片数据解析失败: {url}")
            return
        target_height = int(window_height * 0.8)
        image = widget._scale_qimage_to_height(image, target_height)
        cache_key = f"{url}_{window_height}"
        img_copy = image.copy()
        widget._raster_bridge.commit_image.emit(img_copy, cache_key, None)
    except Exception as e:
        logger.warning(f"气象预警图片预加载失败: {url}, {e}")

def _load_image_async(widget, image_path: str, task_id: int, window_height: Optional[int] = None):
    """异步加载图片（支持本地路径或 http(s) URL）。工作线程仅用 QImage。"""
    try:
        logger.info(f"开始异步加载图片: {image_path}, task_id: {task_id}")

        is_url = widget._is_image_url(image_path)
        if is_url:
            img_path_resolved = image_path
        else:
            img_path = Path(image_path)
            if not img_path.exists():
                logger.error(f"图片文件不存在: {image_path}")
                widget._raster_bridge.load_failed.emit()
                return
            img_path_resolved = str(img_path.resolve())

        # window_height 由主线程传入，避免工作线程读取 QWidget.height()
        try:
            current_height = int(window_height or 0)
        except (TypeError, ValueError):
            current_height = 0
        if current_height <= 10:
            current_height = int(widget.config.gui_config.window_height or 100)
        cache_key = f"{img_path_resolved}_{current_height}"

        found_key = None
        with widget._image_cache_lock:
            if cache_key in widget._image_cache:
                found_key = cache_key
            else:
                for offset in range(-20, 21, 5):
                    test_height = current_height + offset
                    if test_height > 0:
                        test_key = f"{img_path_resolved}_{test_height}"
                        if test_key in widget._image_cache:
                            found_key = test_key
                            logger.debug(f"找到附近高度的缓存: {test_key} (当前高度: {current_height})")
                            break

        if found_key:
            logger.info(f"从缓存中获取图片: {found_key}, task_id: {task_id}, current_task_id: {widget._current_load_task_id}")
            widget._raster_bridge.show_cached.emit(found_key, task_id)
            return

        if is_url:
            from utils.safe_image import load_qimage_from_bytes_capped

            data = widget._fetch_image_bytes_from_url(image_path, timeout=12, max_retries=3, retry_delay=2.0)
            if not data:
                logger.error(f"从 URL 加载图片失败(已重试 3 次): {image_path}")
                widget._raster_bridge.load_failed.emit()
                return
            image = load_qimage_from_bytes_capped(data)
            if image is None or image.isNull():
                logger.error(f"图片数据加载失败: {image_path}")
                widget._raster_bridge.load_failed.emit()
                return
        else:
            from utils.safe_image import load_qimage_capped

            image = load_qimage_capped(image_path)
            if image is None or image.isNull():
                logger.error(f"图片加载失败: {image_path}")
                widget._raster_bridge.load_failed.emit()
                return

        logger.debug(f"图片加载成功: {image.width()}x{image.height()}")
        target_height = int(current_height * 0.8)
        image = widget._scale_qimage_to_height(image, target_height)
        logger.debug(f"图片已缩放: {image.width()}x{image.height()}")

        cache_key = f"{img_path_resolved}_{current_height}"
        img_copy = image.copy()
        widget._raster_bridge.commit_image.emit(img_copy, cache_key, task_id)

    except Exception as e:
        logger.error(f"异步加载图片失败: {e}")
        widget._raster_bridge.load_failed.emit()

def _update_image_display(widget, pixmap: QPixmap, task_id: int):
    """更新图片显示（在主线程中执行）"""
    logger.debug(f"尝试更新图片显示: task_id={task_id}, current_task_id={widget._current_load_task_id}")
    if task_id != widget._current_load_task_id:
        logger.warning(f"任务已过期，忽略图片显示更新: task_id={task_id}, current_task_id={widget._current_load_task_id}")
        widget.set_loading(False)
        return
    
    try:
        widget.current_image = pixmap
        widget._cached_image_width = pixmap.width() + 10
        widget.set_loading(False)
        widget.update()  # 触发重绘
        logger.info(f"✓ 气象预警图片已显示，宽度: {pixmap.width()}px, 高度: {pixmap.height()}px")
    except Exception as e:
        logger.error(f"更新图片显示失败: {e}")
        widget.set_loading(False)

def update_text(widget, text: str, color: str, image_path: Optional[str] = None, force: bool = False, message_type: Optional[str] = None, parsed_data: Optional[Dict[str, Any]] = None, fallback_image_path: Optional[str] = None, image_after_text: bool = False, text_color_segments: Optional[List[Tuple[str, str]]] = None):
    """
    更新文本和颜色，可选显示图片（异步加载）

    Args:
        text: 文本内容
        color: 文本颜色
        image_path: 图片路径（可选）
        force: 是否强制更新（即使正在滚动），用于预警消息
        message_type: 消息类型（可选），用于配置热修改时重新获取颜色
        parsed_data: 解析后的数据字典（可选），用于气象预警颜色计算和热修改
        fallback_image_path: 兼容参数；气象预警优先本地 p00 图库，缺失再官方拉取
        image_after_text: True 时图片在文字后绘制（如 CMT 沙滩球在消息末尾）
        text_color_segments: 非空时按 (片段, #RRGGBB) 分段着色；``text`` 须与各片段拼接一致（用于告警阶段一/二）
    """
    # 如果正在滚动且不是强制更新，则忽略
    with widget._scrolling_lock:
        if widget._is_scrolling and not force:
            logger.debug(f"当前正在滚动，忽略新消息: {text} (force={force})")
            return False
    
    widget.set_loading(True)

    widget._text_segment_paint = None
    force_sl = getattr(widget.config.message_config, 'force_single_line', True)

    if text_color_segments:
        norm: List[Tuple[str, str]] = []
        for p, c in text_color_segments:
            s = (p or "")
            if force_sl:
                s = s.replace("\r\n", " ").replace("\n", " ").replace("\r", " ")
            norm.append((s, c or "#FFFFFF"))
        text = "".join(p for p, _ in norm).strip()
        widget.current_text = text
        widget.current_message_type = None
        widget.current_color = widget._get_validated_color("#FFFFFF", None)
        widget._render_font = widget._resolve_render_font_for_text(text)
        metrics = QFontMetrics(widget._render_font)
        widget._text_segment_paint = []
        total_adv = 0
        for piece, col in norm:
            if not piece:
                continue
            qc = widget._get_validated_color(col, None)
            adv = metrics.horizontalAdvance(piece)
            widget._text_segment_paint.append((piece, qc, adv))
            total_adv += adv
        widget._cached_text_width = total_adv
        logger.info(
            f"update_text: 分段着色 {len(widget._text_segment_paint)} 段, 总宽 {widget._cached_text_width}"
        )
    else:
        # 强制单行显示：仅当配置开启时将换行符替换为空格，否则保留原文
        text = (text or "").strip()
        if force_sl:
            text = text.replace("\r\n", " ").replace("\n", " ").replace("\r", " ")
        widget.current_text = text
        # 如果提供了message_type，优先从配置中获取颜色（确保使用最新配置）
        # 否则使用传入的color参数
        if message_type and message_type in ('report', 'warning', 'custom_text'):
            # 从配置中获取颜色（确保使用最新配置）
            config_color = widget._get_color_for_message_type(message_type, parsed_data)
            widget.current_color = config_color
            logger.info(f"update_text: 使用配置中的颜色 - 消息类型: {message_type}, 颜色: {config_color.name().upper()}")
        else:
            # 验证并设置颜色（确保颜色有效且不与背景颜色相同）
            widget.current_color = widget._get_validated_color(color, message_type)
        widget.current_message_type = message_type  # 存储消息类型
    widget.current_parsed_data = parsed_data  # 存储解析数据（用于热修改时重新计算气象预警颜色）
    widget.current_image_path = image_path
    widget._image_after_text = image_after_text

    # 调试日志
    logger.info(f"更新文本: {text}, 颜色: {color}, 图片路径: {image_path if image_path else '无'}, 窗口尺寸: {widget.width()}x{widget.height()}, 初始X位置: {widget.width() if widget.width() > 1 else widget.config.gui_config.window_width}")
    
    # 更新位置 - 从窗口右侧开始（左侧「地震预警」条占用 lead_w 时，内容仍从视口右缘入场）
    initial_x = float(widget.width() if widget.width() > 1 else widget.config.gui_config.window_width)
    lead_w = widget._get_lead_badge_width()
    widget.x_position = initial_x - float(lead_w)
    widget._last_scroll_time = time.time()
    logger.info(f"文本初始位置设置为: {widget.x_position}")
    
    # 清除旧图片
    widget.current_image = None
    widget.current_text_image = None
    widget._cached_image_width = 0
    
    # 设置滚动状态
    with widget._scrolling_lock:
        widget._is_scrolling = True
    
    # 生成新的任务ID
    widget._current_load_task_id += 1
    current_task_id = widget._current_load_task_id
    
    # 统一使用 QFontMetrics 计算文本宽度；分段着色时在分支内已算好宽度
    if not widget._text_segment_paint:
        widget._render_font = widget._resolve_render_font_for_text(text)
        metrics = QFontMetrics(widget._render_font)
        widget._cached_text_width = metrics.horizontalAdvance(text)
        logger.debug(f"文本宽度（QFontMetrics）: {widget._cached_text_width}")

    widget._clear_lead_badge_if_not_alert_hint_content()
    
    # 如果没有图片，取消加载状态
    if not image_path:
        widget.set_loading(False)
    else:
        # 先检查缓存，如果图片在缓存中，立即显示
        # 远程 URL 直接作为 cache key；本地路径使用 resolve 后的绝对路径
        try:
            if widget._is_image_url(image_path):
                img_path_resolved = image_path
            else:
                img_path = Path(image_path)
                try:
                    img_path_resolved = str(img_path.resolve())
                except (OSError, PermissionError) as e:
                    logger.debug(f"解析图片路径时出错（非阻塞）: {e}")
                    img_path_resolved = str(image_path)

            # 与预加载一致：高度量化，避免主副屏高度抖动产生多份缓存
            current_height = widget._image_cache_height()
            cache_key = f"{img_path_resolved}_{current_height}"
            
            # 尝试多个可能的高度（因为窗口高度可能变化）
            # 检查当前高度，以及附近的量化高度
            found_pixmap = None
            found_key = None
            with widget._image_cache_lock:
                # 先检查精确匹配
                if cache_key in widget._image_cache:
                    found_pixmap = widget._image_cache[cache_key]
                    found_key = cache_key
                else:
                    for offset in (-16, -8, 8, 16):
                        test_height = current_height + offset
                        if test_height > 0:
                            test_key = f"{img_path_resolved}_{test_height}"
                            if test_key in widget._image_cache:
                                found_pixmap = widget._image_cache[test_key]
                                found_key = test_key
                                logger.debug(f"找到附近高度的缓存: {test_key} (当前高度: {current_height})")
                                break
            
            if found_pixmap:
                logger.info(f"图片已在缓存中，立即显示: {found_key}")
                widget.current_image = found_pixmap
                widget._cached_image_width = found_pixmap.width() + 10
                widget.set_loading(False)
                widget._ensure_timer_running()
                widget._clear_lead_badge_if_not_alert_hint_content()
                widget.update()  # 触发重绘
                logger.info(f"✓ 气象预警图片已立即显示，宽度: {found_pixmap.width()}px, 高度: {found_pixmap.height()}px")
                return True
            else:
                logger.info(f"图片不在缓存中，开始异步加载: {image_path}")
        except Exception as e:
            logger.warning(f"检查图片缓存时出错: {e}")
        
        # 本地与远程统一异步加载（工作线程 QImage，主线程经信号转 QPixmap）
        load_height = widget._image_cache_height()
        logger.info(f"启动异步图片加载线程: {image_path}, task_id: {current_task_id}")
        thread = threading.Thread(
            target=widget._load_image_async,
            args=(image_path, current_task_id, load_height),
            daemon=True,
            name="ImageLoader"
        )
        thread.start()
    
    widget._ensure_timer_running()
    widget.update()  # 触发重绘
    return True
