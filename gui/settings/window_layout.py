#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""设置窗：UI 搭建、尺寸约束与布局微调。"""
from __future__ import annotations

from PyQt5.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QTabWidget,
    QLabel,
    QLineEdit,
    QSizePolicy,
)
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QColor, QPalette

from utils.logger import get_logger
from utils.screen_geometry import available_geometry_for
from gui.qt_light_theme import apply_light_palette, light_dialog_stylesheet, LIGHT_SCROLLBAR_QSS
from gui.settings.ui_chrome import (
    SETTINGS_DEFAULT_WIDTH,
    SETTINGS_MAX_WIDTH,
    SETTINGS_MIN_WIDTH,
    COLOR_PAGE_BG,
    COLOR_CARD_BG,
    COLOR_INPUT_BG,
    COLOR_TEXT,
    STYLE_TAB_WIDGET,
    STYLE_CLEAR_CHILD_BG,
    _ContentWidthTabBar,
    _FittingScrollArea,
    _begin_defer_widget_styles,
    _is_deferring_widget_styles,
    _flush_deferred_widget_styles,
    _set_widget_style,
)

logger = get_logger()

def apply_window_chrome(win):
    """应用设置窗调色板与样式表（宜在控件树建完后再调用，避免布局插入时反复 polish）。"""
    apply_light_palette(win, COLOR_PAGE_BG, COLOR_TEXT)
    pal = win.palette()
    card = QColor(COLOR_CARD_BG)
    input_bg = QColor(COLOR_INPUT_BG)
    pal.setColor(QPalette.Window, QColor(COLOR_PAGE_BG))
    pal.setColor(QPalette.Base, input_bg)
    pal.setColor(QPalette.AlternateBase, card)
    pal.setColor(QPalette.Button, card)
    pal.setColor(QPalette.Light, card)
    pal.setColor(QPalette.Midlight, card)
    win.setPalette(pal)
    win.setAttribute(Qt.WA_StyledBackground, True)
    _set_widget_style(win, 
        f"QDialog {{ background-color: {COLOR_PAGE_BG}; }}"
        + light_dialog_stylesheet(COLOR_PAGE_BG)
        + LIGHT_SCROLLBAR_QSS
        + STYLE_TAB_WIDGET
        + STYLE_CLEAR_CHILD_BG
        + "QCheckBox, QRadioButton { spacing: 8px; background-color: transparent; }"
    )
def setup_ui(win):
    """设置UI（只在初始化时调用一次）"""
    # 设置窗口属性
    win.setWindowTitle("设置")
    
    # 按父窗口（主字幕条）所在屏约束尺寸，避免副屏被主屏分辨率错误限制
    from utils.screen_geometry import available_geometry_for
    anchor = win.parent() if isinstance(win.parent(), QWidget) else win
    screen = available_geometry_for(widget=anchor)
    max_width = min(SETTINGS_MAX_WIDTH, screen.width() - 40)
    init_width = min(SETTINGS_DEFAULT_WIDTH, max_width)
    max_height = min(800, screen.height() - 100)
    
    win.setMinimumSize(SETTINGS_MIN_WIDTH, 300)
    win.setMaximumSize(max_width, screen.height() - 40)
    win.resize(init_width, max_height)
    # 使用非模态窗口，避免阻塞主界面事件循环
    win.setModal(False)

    # 构建期关闭重绘；子样式与窗口 chrome 放到控件建完后再套，减少布局 polish
    win.setUpdatesEnabled(False)
    _begin_defer_widget_styles()
    try:
        # 创建主布局
        main_layout = QVBoxLayout(win)
        main_layout.setContentsMargins(10, 8, 10, 10)
        main_layout.setSpacing(6)
        
        # 创建标签页（先换自定义 TabBar，再 addTab，宽度按字数计算）
        win.notebook = QTabWidget()
        win.notebook.setTabBar(_ContentWidthTabBar())
        win.notebook.setDocumentMode(True)
        tab_bar = win.notebook.tabBar()
        tab_bar.setExpanding(False)
        tab_bar.setUsesScrollButtons(True)
        tab_bar.setElideMode(Qt.ElideNone)
        main_layout.addWidget(win.notebook)
        
        # 跨 Tab 共享的控件引用（外观 / 显示拆页后仍统一保存）
        win.display_vars = {}
        win.render_vars = {}
        win.performance_vars = {}

        # 标签页顺序：外观、显示、音频、数据源、数据源状态、高级、关于
        # 先建「外观」，其余可延后，缩短首次可见耗时
        win._create_appearance_tab()
        if not win._defer_secondary_tabs:
            win._create_secondary_tabs()
        
        # 创建底部按钮区域
        win._create_bottom_buttons(main_layout)

        if not win._defer_secondary_tabs:
            # 抑制长文案/令牌框把布局最小宽度撑爆
            win._tighten_horizontal_hints()

        _flush_deferred_widget_styles()
        win._apply_window_chrome()
    finally:
        # 异常时也要结束暂缓，避免后续控件样式一直入队不生效
        if _is_deferring_widget_styles():
            _flush_deferred_widget_styles()
        win.setUpdatesEnabled(True)
    
    # 居中显示
    win._center_window()
    
    # 自定义数据源状态定时刷新（仅「高级」页可见时运行，切换离开或关闭时停止）
    win._custom_source_status_timer = QTimer(win)
    win._custom_source_status_timer.setInterval(2000)
    win._custom_source_status_timer.timeout.connect(win._update_custom_source_status)
    # 数据源页连接/解析状态定时刷新（外观/显示拆开后索引 +1）
    win._appearance_tab_index = 0
    win._display_tab_index = 1
    win._audio_tab_index = 2
    win._data_source_tab_index = 3
    win._data_source_status_tab_index = 4
    win._advanced_tab_index = 5
    win._status_refresh_timer = QTimer(win)
    win._status_refresh_timer.setInterval(2000)
    win._status_refresh_timer.timeout.connect(win._on_status_refresh_tick)
    win.notebook.currentChanged.connect(win._on_settings_tab_changed)
def tighten_horizontal_hints(win):
    """让可换行文案与单行输入在水平方向可压缩，避免撑宽整个设置窗。"""
    for label in win.findChildren(QLabel):
        # Ignored：以父级实际宽度换行，杜绝「理想整行宽度」回传给对话框
        if label.wordWrap():
            label.setMinimumWidth(0)
            label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        else:
            # 关于页等超长单行（数据源名、URL）也允许收缩并改开换行
            fm = label.fontMetrics()
            try:
                tw = fm.horizontalAdvance(label.text())
            except AttributeError:
                tw = fm.width(label.text())
            if tw > SETTINGS_DEFAULT_WIDTH - 80:
                label.setWordWrap(True)
                label.setMinimumWidth(0)
                label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    for edit in win.findChildren(QLineEdit):
        edit.setMinimumWidth(0)
        edit.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    for area in win.findChildren(_FittingScrollArea):
        area.setMinimumWidth(0)
def adjust_window_to_screen(win):
    """调整窗口大小和位置，确保不超出当前所属屏（跟随主窗/父窗所在副屏）。"""
    from utils.screen_geometry import (
        available_geometry_for,
        clamp_top_left_to_screen,
        center_top_left_on_screen,
    )

    parent = win.parent() if isinstance(win.parent(), QWidget) else None
    screen = available_geometry_for(widget=parent or win)

    max_width = min(SETTINGS_MAX_WIDTH, screen.width() - 40)
    max_height = screen.height() - 40
    # 复用旧实例时重设宽高上限（旧代码曾允许接近全屏宽）
    win.setMinimumWidth(min(SETTINGS_MIN_WIDTH, max_width))
    win.setMaximumWidth(max_width)
    win.setMaximumHeight(max_height)

    window_width = win.width()
    window_height = win.height()

    # 超过上限，或明显宽于默认宽（历史超宽几何）→ 收到默认宽
    if window_width > max_width or window_width > SETTINGS_DEFAULT_WIDTH + 8:
        window_width = min(SETTINGS_DEFAULT_WIDTH, max_width)
        win.resize(window_width, window_height)

    if window_height > max_height:
        window_height = max_height
        win.resize(window_width, window_height)

    window_width = win.width()
    window_height = win.height()

    # 相对父窗口居中；无父则在当前屏居中（坐标含副屏偏移）
    if parent is not None:
        parent_geometry = parent.frameGeometry()
        x = parent_geometry.x() + (parent_geometry.width() - window_width) // 2
        y = parent_geometry.y() + (parent_geometry.height() - window_height) // 2
        x, y = clamp_top_left_to_screen(
            x, y, window_width, window_height, screen, margin=10
        )
    else:
        x, y = center_top_left_on_screen(window_width, window_height, screen)

    win.move(x, y)
def center_window(win):
    """窗口居中显示，确保不超出屏幕"""
    win._adjust_window_to_screen()
