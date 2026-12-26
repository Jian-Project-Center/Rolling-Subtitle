#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""滚动字幕：正文字体解析与文本/角标绘制。"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from PyQt5.QtCore import Qt, QRectF
from PyQt5.QtGui import (
    QPainter, QFont, QColor, QPixmap, QFontMetrics, QFontDatabase, QImage,
)

from utils.logger import get_logger
from gui.scrolling.fonts import resolve_font_family

logger = get_logger()


def _contains_cjk(widget, text: str):
    """判断文本是否包含中日韩统一表意文字（CJK）字符。"""
    for ch in text or "":
        cp = ord(ch)
        if (0x4E00 <= cp <= 0x9FFF) or (0x3400 <= cp <= 0x4DBF) or (0xF900 <= cp <= 0xFAFF):
            return True
    return False

def _font_supports_text(widget, font: QFont, text: str):
    """检查字体是否包含文本中全部 CJK 码位（via inFontUcs4）。"""
    if not text:
        return True
    fm = QFontMetrics(font)
    for ch in text:
        cp = ord(ch)
        if (0x4E00 <= cp <= 0x9FFF) or (0x3400 <= cp <= 0x4DBF) or (0xF900 <= cp <= 0xFAFF):
            if not fm.inFontUcs4(cp):
                return False
    return True

def _resolve_render_font_for_text(widget, text: str):
    """为含中文的文本选择整句可用的绘制字体（必要时回退微软雅黑/宋体）。"""
    base = QFont(widget.font)
    if not widget._contains_cjk(text):
        return base
    if widget._font_supports_text(base, text):
        return base
    fallback_family = resolve_font_family("微软雅黑", base.pointSize())
    fallback = QFont(base)
    fallback.setFamily(fallback_family)
    if widget._font_supports_text(fallback, text):
        logger.info(f"文本含中文且当前字体不支持，已整句回退到: {fallback.family()}")
        return fallback
    fallback2 = QFont(base)
    fallback2.setFamily("SimSun")
    logger.info(f"文本含中文且字体支持不足，已整句回退到: {fallback2.family()}")
    return fallback2

def _clear_lead_badge_if_not_alert_hint_content(widget):
    """
    左侧红条仅服务于 AlertController 的「分段提示期」正文。
    其它任意字幕（含速报/气象/海啸等）不得保留红条，避免模拟预警后轮播提前 return 未清状态。
    """
    try:
        if getattr(widget, "_text_segment_paint", None):
            return
        if widget.current_message_type != "warning":
            widget.set_lead_earthquake_badge_flashing(False)
    except Exception:
        pass

def _get_lead_badge_width(widget):
    """左侧「地震预警」红条宽度；未启用时返回 0。"""
    if not getattr(widget, "_lead_badge_enabled", False):
        return 0
    try:
        bf = QFont(widget.font)
        bf.setBold(True)
        fm = QFontMetrics(bf)
        return max(fm.horizontalAdvance("地震预警") + 28, 88)
    except Exception:
        return 120

def _paint_content(widget, painter: QPainter):
    """统一的绘制逻辑（供 paintGL / paintEvent 调用）。使用浮点坐标与原生 drawText，避免取整卡顿与位图插值模糊/闪烁。"""
    try:
        painter.setRenderHint(QPainter.Antialiasing)
        base_bg = QColor(widget.config.gui_config.bg_color)
        lead_w = widget._get_lead_badge_width()

        if lead_w > 0:
            widget._paint_window_background(painter, base_bg)
            bright = QColor(widget._lead_badge_flash_color)  # 左侧红条亮色
            if not bright.isValid():
                bright = QColor("#FF0000")
            dim = QColor(widget._lead_badge_dim_color)
            if not dim.isValid():
                dim = QColor("#7A0000")
            strip = bright if widget._lead_badge_on else dim
            painter.fillRect(0, 0, lead_w, widget.height(), strip)
            bf = QFont(widget.font)
            bf.setBold(True)
            painter.setFont(bf)
            painter.setPen(QColor("#FFFFFF"))
            painter.setRenderHint(QPainter.TextAntialiasing)
            painter.drawText(
                QRectF(0, 0, lead_w, widget.height()),
                Qt.AlignCenter | Qt.TextSingleLine,
                "地震预警",
            )
            widget._draw_background_watermark(painter, base_bg)
        else:
            widget._paint_window_background(painter, base_bg)
            widget._draw_background_watermark(painter, base_bg)

        if not widget.current_text:
            return  # 没有文本时只绘制背景与水印

        center_y = widget.height() / 2.0
        base_x = widget.x_position + lead_w
        text_x = base_x
        image_x = base_x
        if widget.current_image:
            if getattr(widget, '_image_after_text', False):
                text_x = base_x
                image_x = base_x + widget._cached_text_width + 10
            else:
                image_x = base_x
                text_x = base_x + widget._cached_image_width

        if lead_w > 0:
            painter.save()
            cr = QRectF(
                float(lead_w),
                0.0,
                max(1.0, float(widget.width() - lead_w)),
                float(widget.height()),
            )
            painter.setClipRect(cr)

        painter.setFont(widget._render_font)
        painter.setRenderHint(QPainter.TextAntialiasing)
        seg_paint = getattr(widget, "_text_segment_paint", None)
        if seg_paint:
            x_draw = text_x
            for piece, qcol, _adv in seg_paint:
                painter.setPen(qcol)
                if x_draw + _adv > 0 and x_draw < widget.width():
                    painter.drawText(
                        QRectF(x_draw, 0, float(_adv + 2), float(widget.height())),
                        Qt.AlignLeft | Qt.AlignVCenter | Qt.TextSingleLine,
                        piece,
                    )
                x_draw += float(_adv)
        else:
            painter.setPen(widget.current_color)
            if text_x < widget.width() and text_x + widget._cached_text_width > 0:
                text_rect = QRectF(text_x, 0, widget._cached_text_width, widget.height())
                painter.drawText(text_rect, Qt.AlignLeft | Qt.AlignVCenter | Qt.TextSingleLine, widget.current_text)
        if widget.current_image:
            pm = widget.current_image
            w, h = pm.width(), pm.height()
            image_y = center_y - h / 2.0
            painter.drawPixmap(QRectF(image_x, image_y, w, h), pm, QRectF(0, 0, w, h))

        if lead_w > 0:
            painter.restore()
    except Exception as e:
        logger.error(f"绘制失败: {e}")
        import traceback
        logger.exception("详细错误信息:")

def _render_text_to_image(widget, text: str, color: QColor):
    """
    将文本预渲染为图片（纹理缓存），供 ScrollingText / ScrollingTextCPU 共用。
    """
    if not text:
        return None
    cache_key = (text, color.name(), widget.config.gui_config.font_size)
    with widget._text_texture_cache_lock:
        if cache_key in widget._text_texture_cache:
            widget._text_texture_cache.move_to_end(cache_key)
            return widget._text_texture_cache[cache_key]
    try:
        from PIL import Image, ImageDraw, ImageFont
        font_size = widget.config.gui_config.font_size
        pil_font = None
        with widget._pil_font_cache_lock:
            if font_size in widget._pil_font_cache:
                pil_font = widget._pil_font_cache[font_size]
            else:
                try:
                    import platform
                    if platform.system() == "Windows":
                        simsun_fonts = [
                            ("C:/Windows/Fonts/simsun.ttc", 0),
                            ("C:/Windows/Fonts/simsun.ttc", 1),
                            ("C:/Windows/Fonts/simsun.ttf", 0),
                        ]
                        for font_path, font_index in simsun_fonts:
                            if Path(font_path).exists():
                                try:
                                    pil_font = ImageFont.truetype(font_path, font_size, index=font_index)
                                    break
                                except (OSError, IndexError):
                                    try:
                                        pil_font = ImageFont.truetype(font_path, font_size)
                                        break
                                    except Exception:
                                        continue
                                except Exception:
                                    continue
                    if pil_font is None:
                        pil_font = ImageFont.load_default()
                        logger.warning("PIL无法加载宋体，使用默认字体")
                except Exception as e:
                    logger.warning(f"加载PIL字体时出错: {e}，使用默认字体")
                    pil_font = ImageFont.load_default()
                widget._pil_font_cache[font_size] = pil_font
        if hasattr(pil_font, 'getbbox'):
            bbox = pil_font.getbbox(text)
        else:
            temp_img = Image.new('RGBA', (1, 1), (0, 0, 0, 0))
            temp_draw = ImageDraw.Draw(temp_img)
            bbox = temp_draw.textbbox((0, 0), text, font=pil_font)
        pad_h = max(20, int(font_size * 0.6))
        pad_v = max(20, int(font_size * 0.5))
        text_width = bbox[2] - bbox[0] + pad_h
        text_height = bbox[3] - bbox[1] + pad_v
        img = Image.new('RGBA', (text_width, text_height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        rgb = (color.red(), color.green(), color.blue())
        draw.text((pad_h // 2, pad_v // 2), text, fill=rgb, font=pil_font)
        img_bytes = img.tobytes("raw", "RGBA")
        qimg = QImage(img_bytes, text_width, text_height, QImage.Format_RGBA8888).copy()
        pixmap = QPixmap.fromImage(qimg)
        with widget._text_texture_cache_lock:
            widget._text_texture_cache[cache_key] = pixmap
            max_tex = int(getattr(widget, "_text_texture_cache_max", 12) or 12)
            while len(widget._text_texture_cache) > max_tex:
                widget._text_texture_cache.popitem(last=False)
        widget._cached_text_width = text_width
        return pixmap
    except ImportError:
        logger.warning("PIL库未安装，无法使用文本预渲染优化")
        return None
    except Exception as e:
        logger.error(f"文本预渲染失败: {e}")
        return None
