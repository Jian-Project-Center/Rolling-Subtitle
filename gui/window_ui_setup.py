#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""主窗 UI 骨架搭建。"""
from __future__ import annotations

import os

from PyQt5.QtWidgets import QWidget, QVBoxLayout
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QIcon

from config import APP_VERSION
from utils.logger import get_logger
from gui.scrolling_text import ScrollingText, ScrollingTextCPU
from gui.alert.alert_controller import AlertController

logger = get_logger()

def setup_ui(win):
    """设置用户界面"""
    try:
        # 窗口基本属性
        win.setWindowTitle(f"地震情报实况栏 V{APP_VERSION}")
        
        # 设置窗口图标（用于窗口标题栏）
        try:
            from utils.resource_path import get_resource_path
            icon_path = get_resource_path("logo/icon.ico")
            if icon_path.exists():
                win.setWindowIcon(QIcon(str(icon_path)))
                logger.info(f"已设置窗口图标: {icon_path}")
            else:
                # 如果打包后找不到，尝试开发环境路径
                dev_icon_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'logo', 'icon.ico')
                if os.path.exists(dev_icon_path):
                    win.setWindowIcon(QIcon(dev_icon_path))
                    logger.info(f"已设置窗口图标（开发环境）: {dev_icon_path}")
        except Exception as e:
            logger.warning(f"设置窗口图标失败: {e}")
        
        win.setGeometry(100, 100, 
                       win.config.gui_config.window_width,
                       win.config.gui_config.window_height)
        
        # 设置窗口最小高度为100像素
        win.setMinimumHeight(100)
        
        # 设置窗口属性（不再强制置顶）
        # 移除透明背景属性，因为现在有窗口边框了
        # win.setAttribute(Qt.WA_TranslucentBackground)
        
        # 创建中央部件
        central_widget = QWidget()
        win.setCentralWidget(central_widget)
        
        # 创建布局
        layout = QVBoxLayout(central_widget)
        layout.setContentsMargins(0, 0, 0, 0)
        
        # 创建滚动文本组件（按 render_backend 选择 CPU / OpenGL）
        backend = getattr(win.config.gui_config, 'render_backend', None) or ("opengl" if win.config.gui_config.use_gpu_rendering else "cpu")  # 优先读显式配置，再回退到 GPU 开关
        win._active_render_backend = backend
        scroll_widget = None  # 布局中用于右键菜单的控件
        if backend == "opengl":
            win.scrolling_text = ScrollingText(win.config)
            scroll_widget = win.scrolling_text
            layout.addWidget(win.scrolling_text)
        else:
            win.scrolling_text = ScrollingTextCPU(win.config)
            scroll_widget = win.scrolling_text
            layout.addWidget(win.scrolling_text)
        win.scrolling_text.scroll_completed.connect(win._on_scroll_completed)

        try:
            win.alert_controller = AlertController(
                scrolling_text=win.scrolling_text,
                config=win.config,
                parent=win,
            )
        except Exception as e:
            logger.error(f"创建 AlertController 失败: {e}")
            win.alert_controller = None
        
        # 仅限定主窗口自身，避免无选择器 background 级联进设置等子对话框导致黑块
        win.setStyleSheet(
            f"QMainWindow {{ background-color: {win.config.gui_config.bg_color}; }}"
        )
        # 启动时同步不透明度（否则仅在保存触发 _on_config_changed 后才生效）
        try:
            startup_opacity = float(getattr(win.config.gui_config, "opacity", 1.0) or 1.0)
            startup_opacity = max(0.1, min(1.0, startup_opacity))
            win.setWindowOpacity(startup_opacity)
        except Exception as e_op:
            logger.debug(f"启动时应用窗口不透明度失败: {e_op}")
        win._drag_offset = None  # 无边框模式下拖拽偏移
        win._apply_window_chrome()
        
        # 窗口位置：已保存且仍落在某块屏上则恢复，否则在当前屏居中（支持副屏负坐标）
        g = win.config.gui_config
        wx, wy = getattr(g, "window_x", -1), getattr(g, "window_y", -1)
        try:
            from utils.screen_geometry import place_window
            place_window(win, wx, wy)
        except Exception as e_pos:
            logger.warning(f"恢复窗口位置失败，回退居中: {e_pos}")
            win._center_window()
        
        # 创建右键菜单（绑定到主窗口和滚动文本组件）
        win._create_context_menu()
        # 为滚动区域绑定右键菜单
        if scroll_widget is not None:
            scroll_widget.setContextMenuPolicy(Qt.CustomContextMenu)
            scroll_widget.customContextMenuRequested.connect(
                lambda pos: win._show_context_menu(pos, scroll_widget)
            )
            # 无边框拖拽：滚动区占满窗口，需转发鼠标事件
            scroll_widget.installEventFilter(win)
        
        logger.debug("用户界面初始化完成")
        
    except Exception as e:
        logger.error(f"用户界面初始化失败: {e}")
        raise

