#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""滚动字幕：背景图缓存、毛玻璃与水印绘制。"""
from __future__ import annotations

import math
import threading
from typing import Any, Optional, Tuple

from PyQt5.QtCore import Qt, QRectF
from PyQt5.QtGui import QPainter, QFont, QColor, QPixmap, QImage, QFontMetrics

from utils.logger import get_logger

logger = get_logger()


def _quantize_dim(value: int, step: int = 8):
    """将宽/高量化到 step 的倍数，吸收主副屏 DPI 切换时的 ±1~数 px 抖动。"""
    v = max(1, int(value))
    s = max(1, int(step))
    return max(s, ((v + s // 2) // s) * s)

def _device_pixel_ratio_q(widget):
    """设备像素比 ×100（整数，便于作缓存键）。"""
    try:
        dpr = float(widget.devicePixelRatioF()) if hasattr(widget, "devicePixelRatioF") else float(widget.devicePixelRatio())
        if dpr <= 0:
            dpr = 1.0
        return max(50, min(400, int(round(dpr * 100))))
    except Exception:
        return 100

def _cache_wh(widget):
    """背景/水印缓存用的量化宽高。"""
    return widget._quantize_dim(widget.width()), widget._quantize_dim(widget.height())

def _image_cache_height(widget):
    """图标缓存用高度（量化，减轻跨屏高度抖动产生多份解码）。"""
    h = widget.height() if widget.height() > 10 else int(getattr(widget.config.gui_config, "window_height", 100) or 100)
    return widget._quantize_dim(h, step=8)

def _prefetch_background_if_needed(widget):
    """主线程：若配置了背景图则尽早排队异步构建。"""
    try:
        path = widget._resolve_background_image_file()
        if not path:
            return
        wq, hq = widget._cache_wh()
        if widget.width() <= 1:
            wq = widget._quantize_dim(int(getattr(widget.config.gui_config, "window_width", 800) or 800))
        if widget.height() <= 1:
            hq = widget._quantize_dim(int(getattr(widget.config.gui_config, "window_height", 100) or 100))
        blur = int(getattr(widget.config.gui_config, "background_blur_radius", 0) or 0)
        widget._bg_pending_key = (path, wq, hq, blur, widget._device_pixel_ratio_q())
        widget._start_pending_background_load()
    except Exception as e:
        logger.debug(f"预取背景图失败（可忽略）: {e}")

def _build_watermark_45_pixmap(widget, w: int, h: int, watermark_text: str, wm_font: QFont, wm_color: QColor):
    """
    将 45° 斜向整面平铺的水印预渲染到一张 Pixmap 上，避免每帧在 QPainter 上做大量 drawText。
    """
    if w <= 0 or h <= 0 or not watermark_text:
        pix = QPixmap(1, 1)
        pix.fill(Qt.transparent)
        return pix
    pixmap = QPixmap(w, h)
    pixmap.fill(Qt.transparent)
    p = QPainter(pixmap)
    try:
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.setFont(wm_font)
        p.setPen(wm_color)
        cx, cy = w / 2.0, h / 2.0
        p.translate(cx, cy)
        p.rotate(-45)
        diag = (w * w + h * h) ** 0.5
        fm = QFontMetrics(wm_font)
        tw = fm.horizontalAdvance(watermark_text)
        th = fm.height()
        step_x = max(tw + 80, 120)
        step_y = max(int(th * 2.2), 60)
        n = int(diag / min(step_x, step_y)) + 2
        for i in range(-n, n + 1):
            for j in range(-n, n + 1):
                x, y = i * step_x, j * step_y
                wr = QRectF(x - tw / 2 - 20, y - th / 2, tw + 40, th + 4)
                p.drawText(wr, Qt.AlignCenter | Qt.TextSingleLine, watermark_text)
    finally:
        p.end()
    return pixmap

def _resolve_background_image_file(widget):
    """解析配置中的背景图路径（内置 / AppData / 绝对路径）。"""
    from utils.builtin_backgrounds import resolve_background_image_file
    raw = str(getattr(widget.config.gui_config, "background_image_path", "") or "").strip()
    return resolve_background_image_file(raw)

def _invalidate_background_cache(widget, clear_pixmap: bool = True):
    """作废进行中的背景加载；可选清空已缓存 pixmap。"""
    widget._bg_load_generation += 1
    widget._bg_pending_key = None
    widget._bg_loading_key = None
    try:
        if widget._bg_debounce_timer.isActive():
            widget._bg_debounce_timer.stop()
    except RuntimeError:
        pass
    if clear_pixmap:
        widget._bg_pixmap_cache = None
        widget._bg_pixmap_cache_key = None

def _build_background_qimage(w: int, h: int, path: str, blur_radius: int):
    """加载、裁剪缩放并可选模糊背景图（可在工作线程调用，仅返回 QImage）。"""
    if w <= 0 or h <= 0 or not path:
        return None
    try:
        from utils.safe_image import load_qimage_capped

        src = load_qimage_capped(path)
        if src is None or src.isNull():
            return None
        # Cover 裁剪：保持比例铺满
        scaled = src.scaled(w, h, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        if scaled.width() > w or scaled.height() > h:
            x = max(0, (scaled.width() - w) // 2)
            y = max(0, (scaled.height() - h) // 2)
            scaled = scaled.copy(x, y, w, h)
        if blur_radius > 0:
            try:
                from PIL import Image, ImageFilter
                img = scaled.convertToFormat(QImage.Format_RGBA8888)
                ptr = img.bits()
                nbytes = img.byteCount() if hasattr(img, "byteCount") else img.sizeInBytes()
                ptr.setsize(nbytes)
                pil = Image.frombytes(
                    "RGBA", (img.width(), img.height()), bytes(ptr)
                )
                pil = pil.filter(ImageFilter.GaussianBlur(radius=max(1, blur_radius)))
                data = pil.tobytes("raw", "RGBA")
                out = QImage(data, pil.width, pil.height, QImage.Format_RGBA8888)
                return out.copy()
            except Exception as e_blur:
                logger.debug(f"背景模糊失败，使用原图: {e_blur}")
        return scaled.copy()
    except Exception as e:
        logger.warning(f"加载背景图失败: {e}")
        return None

def _schedule_background_load(widget, key: Tuple):
    """防抖后异步构建背景（避免拖拽改尺寸/跨屏 DPI 抖动时连续同步模糊卡顿）。"""
    if widget._bg_loading_key == key:
        return
    if widget._bg_pending_key == key and widget._bg_debounce_timer.isActive():
        return
    widget._bg_pending_key = key
    try:
        widget._bg_debounce_timer.start()
    except RuntimeError:
        widget._start_pending_background_load()

def _start_pending_background_load(widget):
    """主线程：启动后台线程构建当前待加载背景 key（同时仅允许一路加载）。"""
    key = widget._bg_pending_key
    if not key:
        return
    if widget._bg_pixmap_cache is not None and widget._bg_pixmap_cache_key == key:
        widget._bg_pending_key = None
        return
    if widget._bg_loading_key == key:
        return
    # 已有一路加载在跑：只保留最新 pending，等当前完成后在 commit 里再排
    if widget._bg_loading_key is not None:
        return
    path, w, h, blur = key[0], key[1], key[2], key[3]
    if w <= 0 or h <= 0 or not path:
        widget._bg_pending_key = None
        return
    gen = widget._bg_load_generation
    widget._bg_loading_key = key
    widget._bg_pending_key = None
    logger.debug(
        f"异步加载背景图: {path}, {w}x{h}, blur={blur}, "
        f"dpr_q={key[4] if len(key) > 4 else '?'}"
    )
    threading.Thread(
        target=widget._load_background_async,
        args=(gen, key),
        daemon=True,
        name="BackgroundLoader",
    ).start()

def _load_background_async(widget, generation: int, key: Tuple):
    """工作线程：解码/缩放/模糊背景，经信号回主线程提交。"""
    try:
        path, w, h, blur = key[0], int(key[1]), int(key[2]), int(key[3])
        image = widget._build_background_qimage(w, h, path, blur)
        img_copy = image.copy() if image is not None and not image.isNull() else None
        widget._raster_bridge.commit_bg.emit(generation, key, img_copy)
    except Exception as e:
        logger.warning(f"异步加载背景图失败: {e}")
        widget._raster_bridge.commit_bg.emit(generation, key, None)

def _current_background_key(widget):
    path = widget._resolve_background_image_file()
    wq, hq = widget._cache_wh()
    if not path or wq <= 0 or hq <= 0:
        return None
    blur = int(getattr(widget.config.gui_config, "background_blur_radius", 0) or 0)
    return (path, wq, hq, blur, widget._device_pixel_ratio_q())

def _bg_keys_compatible(a: Optional[Tuple], b: Optional[Tuple]):
    """量化键相同或仅差极小尺寸时视为可复用（拉伸绘制即可）。"""
    if not a or not b or len(a) < 4 or len(b) < 4:
        return False
    if a[0] != b[0] or int(a[3]) != int(b[3]):
        return False
    if len(a) > 4 and len(b) > 4 and a[4] != b[4]:
        return False
    return abs(int(a[1]) - int(b[1])) <= 8 and abs(int(a[2]) - int(b[2])) <= 8

def _commit_background_qimage(widget, generation: int, key: Tuple, image: Optional[QImage],):
    """主线程：接收后台背景 QImage，写入 QPixmap 缓存并刷新。"""
    if generation != widget._bg_load_generation:
        if widget._bg_loading_key == key:
            widget._bg_loading_key = None
        if widget._bg_pending_key and widget._bg_loading_key is None:
            widget._start_pending_background_load()
        return
    if widget._bg_loading_key == key:
        widget._bg_loading_key = None

    current_key = widget._current_background_key()
    if current_key != key and not widget._bg_keys_compatible(current_key, key):
        if widget._bg_pending_key is None and current_key:
            widget._schedule_background_load(current_key)
        elif widget._bg_pending_key is not None:
            widget._start_pending_background_load()
        return
    if image is None or image.isNull():
        if widget._bg_pending_key is not None:
            widget._start_pending_background_load()
        return
    try:
        pix = QPixmap.fromImage(image)
        if pix.isNull():
            return
        widget._bg_pixmap_cache = pix
        widget._bg_pixmap_cache_key = current_key or key
        widget.update()
        logger.debug(
            f"背景图异步就绪: {widget._bg_pixmap_cache_key[0]}, "
            f"{widget._bg_pixmap_cache_key[1]}x{widget._bg_pixmap_cache_key[2]}"
        )
    except Exception as e:
        logger.warning(f"提交背景图到主线程失败: {e}")
    if widget._bg_pending_key is not None and widget._bg_loading_key is None:
        widget._start_pending_background_load()

def _get_cached_background_pixmap(widget):
    """
    取缓存背景；未命中时异步构建，不在绘制路径同步加载/模糊。
    同路径旧缓存可先拉伸绘制，避免等待期间闪回纯色。
    """
    path = widget._resolve_background_image_file()
    if not path:
        if widget._bg_pixmap_cache is not None or widget._bg_pixmap_cache_key is not None:
            widget._invalidate_background_cache(clear_pixmap=True)
        return None
    key = widget._current_background_key()
    if key is None:
        return widget._bg_pixmap_cache
    if widget._bg_pixmap_cache is not None and (
        widget._bg_pixmap_cache_key == key
        or widget._bg_keys_compatible(widget._bg_pixmap_cache_key, key)
    ):
        return widget._bg_pixmap_cache
    widget._schedule_background_load(key)
    if (
        widget._bg_pixmap_cache is not None
        and widget._bg_pixmap_cache_key is not None
        and widget._bg_pixmap_cache_key[0] == path
        and not widget._bg_pixmap_cache.isNull()
    ):
        return widget._bg_pixmap_cache
    return None

def _paint_window_background(widget, painter: QPainter, base_bg: QColor):
    """绘制纯色或自定义背景（含毛玻璃遮罩与预警闪烁叠色）。"""
    rect = widget.rect()
    bg_pix = widget._get_cached_background_pixmap()
    if bg_pix is not None and not bg_pix.isNull():
        if bg_pix.width() == rect.width() and bg_pix.height() == rect.height():
            painter.drawPixmap(0, 0, bg_pix)
        else:
            # 异步新尺寸未就绪时，拉伸旧缓存，避免闪纯色
            painter.drawPixmap(rect, bg_pix)
        # 半透明遮罩（液态玻璃可读性）
        try:
            ov = float(getattr(widget.config.gui_config, "background_overlay_opacity", 0.35) or 0.0)
        except (TypeError, ValueError):
            ov = 0.35
        ov = max(0.0, min(0.9, ov))
        if ov > 0.001:
            overlay = QColor(0, 0, 0)
            overlay.setAlphaF(ov)
            painter.fillRect(rect, overlay)
        # 预警闪烁：叠半透明色，不盖死背景图
        if getattr(widget, "_alert_flash_enabled", False) and getattr(widget, "_alert_flash_on", False):
            flash = QColor(widget._alert_flash_color)
            if flash.isValid():
                flash.setAlpha(110)
                painter.fillRect(rect, flash)
    else:
        if getattr(widget, "_alert_flash_enabled", False):
            bg_color = widget._alert_flash_color if widget._alert_flash_on else base_bg
        else:
            bg_color = base_bg
        painter.fillRect(rect, bg_color)

def _draw_background_watermark(widget, painter: QPainter, bg_color: QColor):
    """
    绘制背景水印：支持横向与斜向 45 度，以及四角单行水印。
    横向/四角：每帧一次 drawText；
    斜向 45 度：预渲染整面平铺到 QPixmap 并缓存；尺寸变化时防抖重建，绘制路径不分配大图。
    """
    try:
        watermark_text = (getattr(widget.config.gui_config, 'watermark_text', '') or '').strip()
        if not watermark_text:
            return
        position = getattr(widget.config.gui_config, 'watermark_position', 'diagonal') or 'diagonal'

        base_color = QColor('#FFFFFF')
        if bg_color.isValid():
            lum = 0.299 * bg_color.red() + 0.587 * bg_color.green() + 0.114 * bg_color.blue()
            if lum > 180:
                base_color = QColor(0, 0, 0)
            else:
                base_color = QColor(255, 255, 255)
        watermark_color = QColor(base_color)
        watermark_color.setAlpha(80)

        wm_family = getattr(widget.config.gui_config, 'watermark_font_family', '') or ''
        wm_size = int(getattr(widget.config.gui_config, 'watermark_font_size', 0) or 0)
        base_size = getattr(widget.config.gui_config, 'font_size', 40)
        target_pt = wm_size if wm_size > 0 else max(8, int(base_size * 0.7))
        if wm_family:
            font = QFont(wm_family, target_pt)
        else:
            font = QFont(widget.font)
            font.setPointSize(target_pt)

        w = max(1, widget.width())
        h = max(1, widget.height())
        wq, hq = widget._cache_wh()

        if position == "diagonal":
            key = (
                wq,
                hq,
                watermark_text,
                watermark_color.name(),
                font.family(),
                font.pointSize(),
                widget._device_pixel_ratio_q(),
            )
            pix = None
            if (
                widget._watermark_45_cache_key == key
                and widget._watermark_45_pixmap is not None
                and not widget._watermark_45_pixmap.isNull()
            ):
                pix = widget._watermark_45_pixmap
            else:
                # 不在 paint 路径同步重建整屏 pixmap（副屏 DPI 抖动会瞬间打满内存）
                widget._watermark_pending_key = key
                widget._watermark_pending_build = (
                    watermark_text,
                    QFont(font),
                    QColor(watermark_color),
                    wq,
                    hq,
                )
                try:
                    if not widget._watermark_debounce_timer.isActive():
                        widget._watermark_debounce_timer.start()
                except RuntimeError:
                    widget._rebuild_watermark_deferred()
                if (
                    widget._watermark_45_pixmap is not None
                    and not widget._watermark_45_pixmap.isNull()
                ):
                    pix = widget._watermark_45_pixmap
            if pix is None or pix.isNull():
                return
            painter.save()
            if pix.width() == w and pix.height() == h:
                painter.drawPixmap(0, 0, pix)
            else:
                painter.drawPixmap(widget.rect(), pix)
            painter.restore()
            return

        painter.save()
        painter.setPen(watermark_color)
        painter.setFont(font)
        metrics = QFontMetrics(font)
        text_w = metrics.horizontalAdvance(watermark_text) if hasattr(metrics, 'horizontalAdvance') else metrics.width(watermark_text)
        text_h = metrics.height()
        margin = max(8, int(min(w, h) * 0.02))

        if position == "top_left":
            rect = QRectF(margin, margin, text_w + 4, text_h + 4)
        elif position == "top_right":
            rect = QRectF(w - text_w - margin - 4, margin, text_w + 4, text_h + 4)
        elif position == "bottom_left":
            rect = QRectF(margin, h - text_h - margin - 4, text_w + 4, text_h + 4)
        elif position == "bottom_right":
            rect = QRectF(w - text_w - margin - 4, h - text_h - margin - 4, text_w + 4, text_h + 4)
        else:
            rect = widget.rect()

        painter.drawText(rect, Qt.AlignCenter, watermark_text)
        painter.restore()
    except Exception as e:
        logger.debug(f"绘制背景水印失败: {e}")

def _rebuild_watermark_deferred(widget):
    """防抖后重建斜向水印（主线程，避开 paint 热路径）。"""
    try:
        key = getattr(widget, "_watermark_pending_key", None)
        build = getattr(widget, "_watermark_pending_build", None)
        if not key or not build:
            return
        watermark_text, font, watermark_color, wq, hq = build
        # 若等待期间又变了目标键，丢弃本次（定时器会再次触发或下帧重排）
        if key != widget._watermark_pending_key:
            return
        pix = widget._build_watermark_45_pixmap(
            int(wq), int(hq), watermark_text, font, watermark_color
        )
        widget._watermark_45_pixmap = pix
        widget._watermark_45_cache_key = key
        widget._watermark_pending_build = None
        widget.update()
    except Exception as e:
        logger.debug(f"延迟重建水印失败: {e}")
