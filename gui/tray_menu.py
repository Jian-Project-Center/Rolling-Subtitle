#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""主窗系统托盘与右键菜单。"""
from __future__ import annotations

from PyQt5.QtWidgets import QMenu, QAction, QSystemTrayIcon
from PyQt5.QtGui import QIcon
from PyQt5.QtCore import Qt

from utils.logger import get_logger
from utils.resource_path import get_resource_path

logger = get_logger()

def create_context_menu(win):
    """创建右键菜单（在初始化时立即创建，避免第一次点击时的延迟）"""
    win.setContextMenuPolicy(Qt.CustomContextMenu)
    if not getattr(win, '_context_menu_connected', False):
        win.customContextMenuRequested.connect(
            lambda pos: win._show_context_menu(pos, win)
        )
        win._context_menu_connected = True
    
    # 立即创建菜单对象，避免第一次点击时的延迟
    win.context_menu = QMenu(win)
    # 设置菜单样式（使用轻量级样式，确保白色背景）
    win.context_menu.setStyleSheet("""
        QMenu {
            background-color: white;
            color: black;
            border: 1px solid #ccc;
        }
        QMenu::item {
            padding: 5px 20px 5px 20px;
        }
        QMenu::item:selected {
            background-color: #e0e0e0;
        }
    """)
    
    # 设置菜单项
    settings_action = win.context_menu.addAction("设置")
    settings_action.triggered.connect(win._open_settings)
    notice_action = win.context_menu.addAction("通知中心")
    notice_action.triggered.connect(win._open_notice_center)

    # 退出菜单项（显式退出，不受「关闭窗口时最小化到托盘」影响）
    exit_action = win.context_menu.addAction("退出")
    exit_action.triggered.connect(win._quit_application)
    
    logger.debug("右键菜单已创建")
    

def setup_system_tray(win):
    """初始化系统托盘（可选最小化到托盘）。"""
    try:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        if win._tray_icon is not None:
            return
        icon = win.windowIcon()
        if icon.isNull():
            icon = QIcon()
        tray = QSystemTrayIcon(icon, win)
        tray.setToolTip("地震情报实况栏")
        menu = QMenu(win)
        menu.setStyleSheet("""
            QMenu {
                background-color: white;
                color: black;
                border: 1px solid #ccc;
            }
            QMenu::item {
                padding: 5px 20px 5px 20px;
            }
            QMenu::item:selected {
                background-color: #e0e0e0;
            }
        """)
        show_action = menu.addAction("显示窗口")
        show_action.triggered.connect(win._show_from_tray)
        settings_action = menu.addAction("设置")
        settings_action.triggered.connect(win._open_settings)
        notice_action = menu.addAction("通知中心")
        notice_action.triggered.connect(win._open_notice_center)
        quit_action = menu.addAction("退出")
        quit_action.triggered.connect(win._quit_application)
        tray.setContextMenu(menu)
        tray.activated.connect(win._on_tray_activated)
        tray.show()
        win._tray_icon = tray
    except Exception as e:
        logger.debug(f"系统托盘初始化失败: {e}")

