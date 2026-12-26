#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""滚动字幕：定时器、屏幕刷新与位移步进。"""
from __future__ import annotations

from typing import Any

from PyQt5.QtWidgets import QApplication, QWidget
from PyQt5.QtCore import QTimer, QElapsedTimer

from utils.logger import get_logger

logger = get_logger()


def _screen_refresh_hz(widget):
    """
    读取窗口所在屏刷新率；Windows/部分驱动上 refreshRate() 可能为 0，
    依次回退到 windowHandle → 控件中心命中屏 → primaryScreen → 任意有效屏。
    """
    candidates = []
    try:
        handle = widget.windowHandle()
        if handle is not None and handle.screen() is not None:
            candidates.append(handle.screen())
    except Exception:
        pass
    try:
        app = QApplication.instance()
        if app is not None:
            try:
                center = widget.mapToGlobal(widget.rect().center())
                hit = app.screenAt(center)
                if hit is not None:
                    candidates.append(hit)
            except Exception:
                pass
            try:
                primary = app.primaryScreen()
                if primary is not None:
                    candidates.append(primary)
            except Exception:
                pass
            try:
                for s in app.screens() or []:
                    if s is not None:
                        candidates.append(s)
            except Exception:
                pass
    except Exception:
        pass
    seen = set()
    for screen in candidates:
        try:
            sid = id(screen)
            if sid in seen:
                continue
            seen.add(sid)
            hz = float(screen.refreshRate() or 0.0)
            if hz >= 20.0:
                return hz
        except Exception:
            continue
    return 0.0

def _compute_timer_interval(widget):
    """
    按配置目标帧率与当前屏刷新率取较低者，避免副屏高刷时定时器仍按主屏/过高 FPS 空转。
    下限约 60fps（16ms），与既有逻辑一致。
    """
    target_fps = max(1, int(getattr(widget.config.gui_config, "target_fps", 30) or 30))
    screen_hz = widget._screen_refresh_hz()
    if screen_hz >= 20.0:
        # 不超过显示器刷新；仍尊重用户目标 fps
        effective = min(target_fps, int(round(screen_hz)))
    else:
        effective = target_fps
    effective = max(1, effective)
    return max(16, int(1000 / effective))

def _sync_timer_to_screen(widget, *, force_log: bool = False):
    """根据当前屏刷新率与目标 fps 更新定时器间隔。"""
    new_interval = widget._compute_timer_interval()
    old = getattr(widget, "_timer_interval", None)
    widget._timer_interval = new_interval
    try:
        if widget.timer.isActive() and widget.timer.interval() != new_interval:
            widget.timer.setInterval(new_interval)
        elif not widget.timer.isActive():
            pass
        if force_log or old != new_interval:
            hz = widget._screen_refresh_hz()
            logger.info(
                f"滚动定时器已按当前屏同步: interval={new_interval}ms "
                f"(target_fps={getattr(widget.config.gui_config, 'target_fps', 30)}, screen_hz≈{hz:.1f})"
            )
    except RuntimeError:
        pass

def _bind_screen_change_handler(widget):
    """监听窗口所在屏变化（分辨率/刷新率/DPI），只重建一次缓存而非每帧抖动。"""
    try:
        handle = widget.windowHandle()
        if handle is None:
            # 尚未有原生窗口时稍后再试
            QTimer.singleShot(200, widget._bind_screen_change_handler)
            return
        if getattr(widget, "_screen_change_bound_handle", None) is handle:
            return
        old = getattr(widget, "_screen_change_bound_handle", None)
        if old is not None:
            try:
                old.screenChanged.disconnect(widget._on_window_screen_changed)
            except Exception:
                pass
        handle.screenChanged.connect(widget._on_window_screen_changed)
        widget._screen_change_bound_handle = handle
        widget._on_window_screen_changed(handle.screen())
    except Exception as e:
        logger.debug(f"绑定 screenChanged 失败（可忽略）: {e}")

def _on_window_screen_changed(widget, screen):
    """切换主/副屏：同步刷新率定时器，作废尺寸敏感缓存（保留旧图拉伸过渡）。"""
    try:
        name = ""
        hz = 0.0
        if screen is not None:
            try:
                name = str(screen.name() or "")
            except Exception:
                name = ""
            try:
                hz = float(screen.refreshRate() or 0.0)
            except Exception:
                hz = 0.0
        if hz < 20.0:
            hz = widget._screen_refresh_hz()
        dpr_q = widget._device_pixel_ratio_q()
        changed = (
            name != getattr(widget, "_last_screen_name", None)
            or abs(hz - getattr(widget, "_last_screen_hz", 0.0)) >= 0.5
            or dpr_q != getattr(widget, "_last_dpr_q", 100)
        )
        widget._last_screen_name = name
        widget._last_screen_hz = hz
        widget._last_dpr_q = dpr_q
        widget._sync_timer_to_screen(force_log=changed)
        if not changed:
            return
        logger.info(
            f"窗口已切换显示器: name={name or '?'}, refresh≈{hz:.1f}Hz, dpr={dpr_q / 100.0:.2f}"
        )
        # 作废背景加载队列，但保留旧 pixmap 拉伸，避免闪纯色与反复堆线程
        widget._invalidate_background_cache(clear_pixmap=False)
        widget._watermark_45_cache_key = None
        widget._watermark_pending_key = None
        widget._watermark_pending_build = None
        path = widget._resolve_background_image_file()
        if path:
            wq, hq = widget._cache_wh()
            blur = int(getattr(widget.config.gui_config, "background_blur_radius", 0) or 0)
            widget._schedule_background_load((path, wq, hq, blur, dpr_q))
        widget.update()
    except Exception as e:
        logger.debug(f"处理 screenChanged 失败: {e}")

def is_scrolling(widget):
    """检查是否正在滚动（供 ScrollingText / ScrollingTextCPU 共用）"""
    with widget._scrolling_lock:
        return widget._is_scrolling

def _ensure_timer_stopped(widget):
    """窗口不可见或无内容时停止定时器（供 ScrollingText / ScrollingTextCPU 共用）"""
    try:
        if widget.timer.isActive():
            widget.timer.stop()
            logger.debug("定时器已暂停（无内容或不可见）")
    except RuntimeError:
        pass

def _ensure_timer_running(widget):
    """有内容且可见时确保定时器运行（供 ScrollingText / ScrollingTextCPU 共用）"""
    try:
        if widget.current_text and widget.isVisible() and not widget.timer.isActive():
            widget.timer.start(widget._timer_interval)
            logger.debug("定时器已恢复运行")
    except RuntimeError:
        pass

def showEvent(widget, event):
    """窗口显示时恢复定时器（供 ScrollingText / ScrollingTextCPU 共用）"""
    QWidget.showEvent(widget, event)
    widget._bind_screen_change_handler()
    widget._sync_timer_to_screen()
    widget.update()  # 确保显示时至少重绘一次（解决 CPU 渲染窗口不显示）
    if widget.current_text:
        widget._ensure_timer_running()

def hideEvent(widget, event):
    """窗口隐藏/最小化时暂停定时器（供 ScrollingText / ScrollingTextCPU 共用）"""
    widget._ensure_timer_stopped()
    QWidget.hideEvent(widget, event)

def _scroll(widget, *, force_immediate_paint: bool = False):
    """滚动动画（由 QTimer 调用，供 ScrollingText / ScrollingTextCPU 共用）。

    force_immediate_paint: 系统标题栏缩放等进入 Win32 模态循环时，
    update() 不会被派发，需用 repaint() 同步刷新。
    """
    if not widget.isVisible():
        widget._ensure_timer_stopped()
        return
    if not widget.current_text:
        with widget._scrolling_lock:
            widget._is_scrolling = False
        widget._ensure_timer_stopped()
        return
    delta_time = widget._elapsed.elapsed() / 1000.0
    widget._elapsed.restart()
    if delta_time > 0.1:
        delta_time = 0.1
    pixels_per_second = widget.config.gui_config.text_speed * 60.0
    move_distance = -pixels_per_second * delta_time
    widget.x_position += move_distance
    total_width = 0
    if getattr(widget, '_image_after_text', False) and widget.current_image and widget.current_text:
        total_width = widget._cached_text_width + 10 + widget._cached_image_width
    else:
        if widget.current_image:
            total_width += widget._cached_image_width
        if widget.current_text:
            total_width += widget._cached_text_width
    lead_w = widget._get_lead_badge_width()
    # 宽度为 0 时也必须完成一轮，否则永远不 emit → 黑屏卡住
    if total_width <= 0 or widget.x_position + lead_w + total_width < 0:
        with widget._scrolling_lock:
            widget._is_scrolling = False
        widget.scroll_completed.emit()
        return
    getattr(widget, '_refresh_offscreen_image', lambda: None)()
    if force_immediate_paint:
        widget.repaint()
    else:
        widget.update()
