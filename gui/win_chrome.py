#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""主窗 Windows 非客户区拖动与窗体 chrome。"""
from __future__ import annotations

from PyQt5.QtCore import Qt, QPoint
from PyQt5.QtGui import QCursor
from utils.logger import get_logger
from gui.qt_light_theme import apply_light_palette

logger = get_logger()

def apply_window_chrome(win):
    """应用置顶 + 无边框窗口标志；标志变化后需 show() 才能生效。"""
    try:
        on_top = bool(getattr(win.config.gui_config, "always_on_top", False))
        borderless = bool(getattr(win.config.gui_config, "borderless", False))
        flags = win.windowFlags()
        # 保留窗口类型位，只调整置顶/无边框
        base = Qt.Window
        desired = base
        if borderless:
            desired |= Qt.FramelessWindowHint
        if on_top:
            desired |= Qt.WindowStaysOnTopHint
        # 保留最小化/关闭等常用 hint（若当前已有）
        for hint in (Qt.WindowMinimizeButtonHint, Qt.WindowMaximizeButtonHint, Qt.WindowCloseButtonHint, Qt.WindowSystemMenuHint, Qt.WindowTitleHint):
            if (flags & hint) and not borderless:
                desired |= hint
        if not borderless:
            desired |= Qt.WindowTitleHint | Qt.WindowSystemMenuHint | Qt.WindowMinimizeButtonHint | Qt.WindowCloseButtonHint
        # 比较关键标志是否变化
        cur_top = bool(flags & Qt.WindowStaysOnTopHint)
        cur_frame = bool(flags & Qt.FramelessWindowHint)
        if cur_top == on_top and cur_frame == borderless:
            return
        was_visible = win.isVisible()
        win.setWindowFlags(desired)
        if was_visible:
            win.show()
        logger.info(f"窗口外观已更新: borderless={borderless}, always_on_top={on_top}")
    except Exception as e:
        logger.error(f"应用窗口外观设置失败: {e}")

# Win32：标题栏/缩放模态循环相关消息（仅 Windows）
_WM_NCLBUTTONDOWN = 0x00A1
_WM_NCLBUTTONDBLCLK = 0x00A3
_WM_MOUSEMOVE = 0x0200
_WM_LBUTTONUP = 0x0202
_WM_ENTERSIZEMOVE = 0x0231
_WM_EXITSIZEMOVE = 0x0232
_WM_TIMER = 0x0113
_HTCAPTION = 2
_SM_CXDRAG = 68
_NC_SCROLL_TIMER_ID = 0x5343  # 'SC'


def handle_windows_nc_message(win, message):
    """解析 Win32 MSG；已处理返回 (True, 0)，未处理返回 None。"""
    import ctypes
    from ctypes import wintypes

    class MSG(ctypes.Structure):
        _fields_ = [
            ("hwnd", wintypes.HWND),
            ("message", wintypes.UINT),
            ("wParam", wintypes.WPARAM),
            ("lParam", wintypes.LPARAM),
            ("time", wintypes.DWORD),
            ("pt", wintypes.POINT),
        ]

    msg = MSG.from_address(int(message))
    m = int(msg.message)
    wp = int(msg.wParam)
    hwnd = int(msg.hwnd)

    # 边框缩放等仍会进系统 SizeMove 模态：用 Win32 定时器补帧（有/无边框均适用）
    if m == _WM_ENTERSIZEMOVE:
        win._start_nc_scroll_timer(hwnd or int(win.winId()))
        return None

    if m == _WM_EXITSIZEMOVE:
        win._stop_nc_scroll_timer()
        return None

    if m == _WM_TIMER and wp == _NC_SCROLL_TIMER_ID:
        win._tick_scroll_during_nc_modal()
        return True, 0

    # 无系统标题栏时不拦截拖动
    if bool(getattr(win.config.gui_config, "borderless", False)):
        return None

    if m == _WM_NCLBUTTONDBLCLK and wp == win._HTCAPTION:
        try:
            if win.isMaximized():
                win.showNormal()
            else:
                win.showMaximized()
        except Exception:
            pass
        return True, 0

    if m == _WM_NCLBUTTONDOWN and wp == win._HTCAPTION:
        user32 = win._win_user32()
        if user32 is None:
            return None
        try:
            if not win.isActiveWindow():
                win.activateWindow()
                win.raise_()
        except Exception:
            pass
        cursor = QCursor.pos()
        win._nc_caption_press = True
        win._nc_caption_dragging = False
        win._nc_caption_press_global = QPoint(cursor)
        win._nc_caption_drag_offset = cursor - win.frameGeometry().topLeft()
        try:
            user32.SetCapture(hwnd)
        except Exception:
            pass
        return True, 0

    if win._nc_caption_press and m in (_WM_MOUSEMOVE, _WM_LBUTTONUP):
        user32 = win._win_user32()
        pt = wintypes.POINT()
        try:
            if user32 is not None:
                user32.GetCursorPos(ctypes.byref(pt))
                cur = QPoint(int(pt.x), int(pt.y))
            else:
                cur = QCursor.pos()
        except Exception:
            cur = QCursor.pos()

        if m == _WM_LBUTTONUP:
            win._end_nc_caption_drag()
            return True, 0

        # MOUSEMOVE：超过系统拖拽阈值后再移动，避免单击误拖
        press = win._nc_caption_press_global or cur
        try:
            threshold = 4
            if user32 is not None:
                threshold = max(1, int(user32.GetSystemMetrics(_SM_CXDRAG)))
        except Exception:
            threshold = 4
        if not win._nc_caption_dragging:
            if abs(cur.x() - press.x()) <= threshold and abs(cur.y() - press.y()) <= threshold:
                return True, 0
            win._nc_caption_dragging = True
            try:
                if win.isMaximized():
                    win.showNormal()
                    fg = win.frameGeometry()
                    win._nc_caption_drag_offset = QPoint(
                        max(8, fg.width() // 2),
                        min(28, max(8, fg.height() // 3)),
                    )
            except Exception:
                pass
        offset = win._nc_caption_drag_offset
        if offset is not None:
            try:
                win.move(cur - offset)
            except Exception:
                pass
        return True, 0

    return None

def start_nc_scroll_timer(win, hwnd: int) -> None:
    """在系统模态 Size/Move 循环内用 SetTimer 推进滚动（QTimer 此时不派发）。"""
    user32 = win._win_user32()
    if user32 is None or not hwnd:
        return
    if win._nc_scroll_timer_active:
        return
    interval = 16
    try:
        st = win.scrolling_text
        if st is not None:
            interval = max(8, int(getattr(st, "_timer_interval", 16) or 16))
    except Exception:
        pass
    try:
        user32.SetTimer(int(hwnd), _NC_SCROLL_TIMER_ID, int(interval), None)
        win._nc_scroll_timer_active = True
        win._nc_scroll_timer_hwnd = int(hwnd)
    except Exception as e:
        logger.debug(f"启动 NC 滚动定时器失败（可忽略）: {e}")

def stop_nc_scroll_timer(win) -> None:
    """停止 Win32 NC 滚动补帧定时器。"""
    if not win._nc_scroll_timer_active:
        return
    user32 = win._win_user32()
    hwnd = win._nc_scroll_timer_hwnd
    win._nc_scroll_timer_active = False
    win._nc_scroll_timer_hwnd = 0
    if user32 is None or not hwnd:
        return
    try:
        user32.KillTimer(int(hwnd), _NC_SCROLL_TIMER_ID)
    except Exception:
        pass

def tick_scroll_during_nc_modal(win) -> None:
    """模态循环内强制推进并同步重绘一帧。"""
    st = getattr(win, "scrolling_text", None)
    if st is None:
        return
    try:
        st._scroll(force_immediate_paint=True)
    except Exception:
        pass

def end_nc_caption_drag(win) -> None:
    """结束自定义标题栏拖拽并释放捕获。"""
    win._nc_caption_press = False
    win._nc_caption_dragging = False
    win._nc_caption_drag_offset = None
    win._nc_caption_press_global = None
    user32 = win._win_user32()
    if user32 is not None:
        try:
            user32.ReleaseCapture()
        except Exception:
            pass

