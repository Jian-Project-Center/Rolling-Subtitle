#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""显示设置标签页。"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton,
    QCheckBox, QRadioButton, QButtonGroup, QGroupBox, QLineEdit, QSpinBox,
    QDoubleSpinBox, QSlider, QComboBox, QPlainTextEdit, QFileDialog,
    QSizePolicy, QColorDialog, QFrame,
)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor, QFont, QFontDatabase, QPixmap

from utils.logger import get_logger
from gui.qt_light_theme import show_info, show_warning, show_critical

logger = get_logger()


def _ui():
    from gui.settings import window as w
    return w


from utils.performance_presets import (
    PERFORMANCE_MODE_CUSTOM,
    PERFORMANCE_MODE_EXTREME,
    PERFORMANCE_MODE_HIGH,
    PERFORMANCE_MODE_MEDIUM,
    PERFORMANCE_MODE_LABELS,
    PERFORMANCE_MODES,
    performance_mode_budget_hint,
)

def build(win) -> None:
    """创建「显示」标签页：滚动/窗口/过滤/渲染/预警与自定义文本等。"""
    w = _ui()
    _FittingScrollArea = w._FittingScrollArea
    _prepare_scroll_body = w._prepare_scroll_body
    _prep_groupbox = w._prep_groupbox
    _prep_card_block = w._prep_card_block
    _set_widget_style = w._set_widget_style
    _make_settings_tab_shell = w._make_settings_tab_shell
    _add_tab_save_row = w._add_tab_save_row
    _apply_group_layout = w._apply_group_layout
    COLOR_PAGE_BG = w.COLOR_PAGE_BG
    COLOR_CARD_BG = w.COLOR_CARD_BG
    COLOR_INPUT_BG = w.COLOR_INPUT_BG
    COLOR_TEXT = w.COLOR_TEXT
    COLOR_TEXT_SECONDARY = w.COLOR_TEXT_SECONDARY
    COLOR_BORDER = w.COLOR_BORDER
    COLOR_ACCENT = w.COLOR_ACCENT
    MARGIN_TAB = w.MARGIN_TAB
    SPACING_TAB = w.SPACING_TAB
    SPACING_BLOCK = w.SPACING_BLOCK
    GROUP_MARGINS = w.GROUP_MARGINS
    GROUP_SPACING = w.GROUP_SPACING
    STYLE_HINT = w.STYLE_HINT
    STYLE_LABEL = w.STYLE_LABEL
    STYLE_VALUE = w.STYLE_VALUE
    STYLE_RADIO = w.STYLE_RADIO
    STYLE_CHECKBOX = w.STYLE_CHECKBOX
    STYLE_CHECKBOX_SMALL = w.STYLE_CHECKBOX_SMALL
    STYLE_CHECKBOX_SOURCE = w.STYLE_CHECKBOX_SOURCE
    STYLE_SECTION_TITLE = w.STYLE_SECTION_TITLE
    STYLE_CARD_SUBHEAD = w.STYLE_CARD_SUBHEAD
    STYLE_SLIDER = w.STYLE_SLIDER
    STYLE_SPINBOX = w.STYLE_SPINBOX
    STYLE_COMBOBOX = w.STYLE_COMBOBOX
    STYLE_LINEEDIT = w.STYLE_LINEEDIT
    STYLE_PLAINTEXT = w.STYLE_PLAINTEXT
    STYLE_SAVE_BTN = w.STYLE_SAVE_BTN
    STYLE_SECONDARY_BTN = w.STYLE_SECONDARY_BTN
    STYLE_SELECT_ALL_BTN = w.STYLE_SELECT_ALL_BTN
    STYLE_AUDIO_COMPACT_BTN = w.STYLE_AUDIO_COMPACT_BTN
    STYLE_AUDIO_FILE_BTN = w.STYLE_AUDIO_FILE_BTN
    STYLE_GROUPBOX = w.STYLE_GROUPBOX
    _get_deduplicated_font_list = w._get_deduplicated_font_list
    _font_base_name = w._font_base_name
    from gui.qt_light_theme import apply_light_palette

    scroll_area, scrollable_widget, main_layout = _make_settings_tab_shell()

    # ---------- 1. 基本显示 ----------
    group_basic = QGroupBox("基本显示")
    _prep_groupbox(group_basic)
    block1 = _prep_card_block()
    block1_layout = QGridLayout(block1)
    block1_layout.setContentsMargins(0, 0, 0, 0)
    block1_layout.setHorizontalSpacing(8)
    block1_layout.setVerticalSpacing(8)
    
    # 滚动速度
    speed_label = QLabel("滚动速度:")
    _set_widget_style(speed_label, STYLE_LABEL)
    speed_label.setMinimumWidth(80)
    speed_slider = QSlider(Qt.Horizontal)
    speed_slider.setMinimum(1)
    speed_slider.setMaximum(200)
    speed_slider.setValue(int(win.config.gui_config.text_speed * 10))
    _set_widget_style(speed_slider, STYLE_SLIDER)
    speed_slider.setMinimumWidth(80)
    speed_slider.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    speed_label_value = QLabel(f"{win.config.gui_config.text_speed:.1f}")
    _set_widget_style(speed_label_value, STYLE_VALUE)
    speed_slider.valueChanged.connect(lambda v: speed_label_value.setText(f"{v / 10.0:.1f}"))
    block1_layout.addWidget(speed_label, 1, 0)
    block1_layout.addWidget(speed_slider, 1, 1)
    block1_layout.addWidget(speed_label_value, 1, 2)
    block1_layout.setColumnStretch(1, 1)
    
    # 显示时区：下拉与说明分行，避免窄宽度下换行被 GroupBox 底边裁切
    from utils.timezone_names_zh import get_tz_options, iana_to_display
    timezone_options = get_tz_options()
    timezone_label = QLabel("显示时区:")
    _set_widget_style(timezone_label, STYLE_LABEL)
    timezone_label.setMinimumWidth(80)
    timezone_combo = QComboBox()
    timezone_combo.setEditable(False)
    for display, iana_id in timezone_options:
        timezone_combo.addItem(display, iana_id)
    current_tz = getattr(win.config.gui_config, 'timezone', 'Asia/Shanghai')
    idx = timezone_combo.findData(current_tz)
    if idx < 0:
        idx = timezone_combo.findText(iana_to_display(current_tz))
    if idx < 0:
        idx = timezone_combo.findText("UTC+8 北京")
    timezone_combo.setCurrentIndex(max(0, idx))
    _set_widget_style(timezone_combo, STYLE_COMBOBOX)
    timezone_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    timezone_combo.setMinimumContentsLength(6)
    timezone_combo.setMinimumWidth(140)
    timezone_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    timezone_hint = QLabel("修改后立即生效。")
    _set_widget_style(timezone_hint, STYLE_HINT)
    timezone_hint.setWordWrap(True)
    timezone_hint.setMinimumWidth(0)
    timezone_hint.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
    block1_layout.addWidget(timezone_label, 2, 0)
    block1_layout.addWidget(timezone_combo, 2, 1, 1, 3)
    block1_layout.addWidget(timezone_hint, 3, 1, 1, 3)
    group_basic_layout = QVBoxLayout(group_basic)
    group_basic_layout.setContentsMargins(*GROUP_MARGINS)
    group_basic_layout.setSpacing(4)
    group_basic_layout.addWidget(block1)
    main_layout.addWidget(group_basic)
    main_layout.addSpacing(SPACING_BLOCK)
    
    # ---------- 2. 窗口 ----------
    group_window = QGroupBox("窗口")
    _prep_groupbox(group_window)
    block2 = _prep_card_block()
    block2_layout = QVBoxLayout(block2)
    block2_layout.setContentsMargins(0, 0, 0, 0)
    block2_layout.setSpacing(6)
    size_row = QHBoxLayout()
    size_row.setSpacing(10)
    width_label = QLabel("窗口宽度:")
    _set_widget_style(width_label, STYLE_LABEL)
    width_spin = QSpinBox()
    width_spin.setMinimum(200)
    width_spin.setMaximum(20000)  # 不受分辨率限制，允许超出屏幕
    width_spin.setValue(min(20000, max(200, int(win.config.gui_config.window_width))))
    _set_widget_style(width_spin, STYLE_SPINBOX)
    height_label = QLabel("窗口高度:")
    _set_widget_style(height_label, STYLE_LABEL)
    height_spin = QSpinBox()
    height_spin.setMinimum(50)
    height_spin.setMaximum(5000)  # 不受分辨率限制，允许超出屏幕
    height_spin.setValue(min(5000, max(50, int(win.config.gui_config.window_height))))
    _set_widget_style(height_spin, STYLE_SPINBOX)
    size_row.addWidget(width_label)
    size_row.addWidget(width_spin)
    size_row.addWidget(height_label)
    size_row.addWidget(height_spin)
    size_row.addStretch()
    block2_layout.addLayout(size_row)
    opacity_row = _prep_card_block()
    opacity_row_layout = QHBoxLayout(opacity_row)
    opacity_row_layout.setContentsMargins(0, 0, 0, 0)
    opacity_row_layout.setSpacing(8)
    opacity_label = QLabel("窗口不透明度:")
    _set_widget_style(opacity_label, STYLE_LABEL)
    opacity_label.setMinimumWidth(100)
    opacity_label.setToolTip("1.0 = 完全不透明；数值越小窗口越透明")
    opacity_row_layout.addWidget(opacity_label)
    opacity_slider = QSlider(Qt.Horizontal)
    opacity_slider.setMinimum(1)
    opacity_slider.setMaximum(10)
    opacity_slider.setValue(int(win.config.gui_config.opacity * 10))
    _set_widget_style(opacity_slider, STYLE_SLIDER)
    opacity_slider.setMinimumWidth(80)
    opacity_slider.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    opacity_slider.setToolTip("1.0 = 完全不透明；数值越小窗口越透明")
    opacity_label_value = QLabel(f"{win.config.gui_config.opacity:.1f}")
    _set_widget_style(opacity_label_value, STYLE_VALUE)
    opacity_slider.valueChanged.connect(lambda v: opacity_label_value.setText(f"{v / 10.0:.1f}"))
    opacity_row_layout.addWidget(opacity_slider, 1)
    opacity_row_layout.addWidget(opacity_label_value)
    block2_layout.addWidget(opacity_row)
    always_on_top_cb = QCheckBox("窗口置顶")
    always_on_top_cb.setChecked(getattr(win.config.gui_config, 'always_on_top', False))
    _set_widget_style(always_on_top_cb, STYLE_CHECKBOX)
    always_on_top_cb.setToolTip("开启后主窗口始终置于其他窗口之上")
    block2_layout.addWidget(always_on_top_cb)
    borderless_cb = QCheckBox("无边框模式")
    borderless_cb.setChecked(getattr(win.config.gui_config, "borderless", False))
    _set_widget_style(borderless_cb, STYLE_CHECKBOX)
    borderless_cb.setToolTip("隐藏系统标题栏与边框；左键拖拽可移动窗口，右键打开菜单")
    block2_layout.addWidget(borderless_cb)
    minimize_tray_cb = QCheckBox("关闭窗口时最小化到系统托盘")
    minimize_tray_cb.setChecked(getattr(win.config.gui_config, 'minimize_to_tray', False))
    _set_widget_style(minimize_tray_cb, STYLE_CHECKBOX)
    block2_layout.addWidget(minimize_tray_cb)
    toast_notify_cb = QCheckBox("预警时显示系统通知")
    toast_notify_cb.setChecked(getattr(win.config.gui_config, 'toast_notifications_enabled', False))
    _set_widget_style(toast_notify_cb, STYLE_CHECKBOX)
    block2_layout.addWidget(toast_notify_cb)

    group_window_layout = QVBoxLayout(group_window)
    group_window_layout.setContentsMargins(*GROUP_MARGINS)
    group_window_layout.addWidget(block2)
    main_layout.addWidget(group_window)
    main_layout.addSpacing(SPACING_BLOCK)

    mc = win.config.message_config
    group_filter = QGroupBox("消息过滤")
    _prep_groupbox(group_filter)
    gf_layout = QVBoxLayout(group_filter)
    gf_layout.setContentsMargins(*GROUP_MARGINS)
    gf_layout.setSpacing(8)

    # 速报最低震级 / 关注区域过滤已移除

    weather_region_cb = QCheckBox("气象地区过滤")
    weather_region_cb.setChecked(bool(getattr(mc, 'weather_region_filter_enabled', False)))
    _set_widget_style(weather_region_cb, STYLE_CHECKBOX)
    weather_region_cb.setToolTip(
        "开启后仅显示标题/描述中包含所填地区名的气象预警。\n"
        "多个地区用逗号、顿号或空格分隔，如：阳江,江门 或 海淀区、朝阳区。"
    )
    gf_layout.addWidget(weather_region_cb)

    weather_region_row = QHBoxLayout()
    weather_region_row.setContentsMargins(18, 0, 0, 0)
    weather_region_row.setSpacing(6)
    weather_region_label = QLabel("关注地区：")
    _set_widget_style(weather_region_label, STYLE_LABEL)
    weather_region_edit = QLineEdit()
    weather_region_edit.setPlaceholderText("例如：阳江市,海淀区（留空则不过滤）")
    weather_region_edit.setText(getattr(mc, 'weather_region_filter', '') or '')
    _set_widget_style(weather_region_edit, STYLE_LINEEDIT)
    weather_region_edit.setMinimumWidth(0)
    weather_region_edit.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    weather_region_row.addWidget(weather_region_label)
    weather_region_row.addWidget(weather_region_edit, 1)
    gf_layout.addLayout(weather_region_row)

    weather_level_row = QHBoxLayout()
    weather_level_row.setContentsMargins(18, 0, 0, 0)
    weather_level_row.setSpacing(6)
    weather_level_label = QLabel("气象等级过滤：")
    _set_widget_style(weather_level_label, STYLE_LABEL)
    weather_level_combo = QComboBox()
    _set_widget_style(weather_level_combo, STYLE_COMBOBOX)
    weather_level_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    weather_level_combo.setMinimumContentsLength(8)
    weather_level_combo.setMinimumWidth(160)
    weather_level_combo.setMaximumWidth(220)
    weather_level_combo.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
    weather_level_combo.setToolTip(
        "不过滤：显示全部等级；\n"
        "黄色预警及以上：黄/橙/红；\n"
        "橙色预警及以上：橙/红；\n"
        "红色预警：仅红色。\n"
        "启用过滤后，无法识别等级的预警将被丢弃。"
    )
    _wl_options = (
        ("none", "不过滤"),
        ("yellow_up", "黄色预警及以上"),
        ("orange_up", "橙色预警及以上"),
        ("red", "红色预警"),
    )
    for _val, _label in _wl_options:
        weather_level_combo.addItem(_label, _val)
    _wl_cur = (getattr(mc, 'weather_level_filter', 'none') or 'none').strip().lower()
    _wl_idx = weather_level_combo.findData(_wl_cur)
    weather_level_combo.setCurrentIndex(_wl_idx if _wl_idx >= 0 else 0)
    weather_level_row.addWidget(weather_level_label)
    weather_level_row.addWidget(weather_level_combo)
    weather_level_row.addStretch(1)
    gf_layout.addLayout(weather_level_row)

    main_layout.addWidget(group_filter)
    main_layout.addSpacing(SPACING_BLOCK)

    # ---------- 3. 性能与渲染 ----------
    group_render = QGroupBox("性能与渲染")
    _prep_groupbox(group_render)
    block3 = _prep_card_block()
    block3_layout = QVBoxLayout(block3)
    block3_layout.setContentsMargins(0, 0, 0, 0)
    block3_layout.setSpacing(6)
    preset_row = QHBoxLayout()
    preset_label = QLabel("性能模式:")
    _set_widget_style(preset_label, STYLE_LABEL)
    performance_mode_combo = QComboBox()
    _set_widget_style(performance_mode_combo, STYLE_COMBOBOX)
    performance_mode_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    performance_mode_combo.setMinimumContentsLength(6)
    performance_mode_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    for mode_id in PERFORMANCE_MODES:
        performance_mode_combo.addItem(PERFORMANCE_MODE_LABELS[mode_id], mode_id)
    current_mode = getattr(win.config.gui_config, "performance_mode", "high") or "high"
    mode_index = performance_mode_combo.findData(current_mode)
    if mode_index < 0:
        mode_index = performance_mode_combo.findData(PERFORMANCE_MODE_HIGH)
    performance_mode_combo.setCurrentIndex(max(0, mode_index))
    performance_mode_combo.setToolTip(
        "低性能：约 CPU≤2%、RSS≤100MB，30fps CPU 渲染；\n"
        "中性能：约 CPU≤3%、RSS≤160MB，30fps CPU 渲染；\n"
        "高性能：约 CPU≤4%、RSS≤210MB，60fps OpenGL（软件默认）；\n"
        "极致：约 CPU≤5%、RSS≤220MB，60fps OpenGL。\n"
        "优先保证滚动刷新流畅不卡顿。"
    )
    apply_preset_btn = QPushButton("应用性能模式")
    _set_widget_style(apply_preset_btn, STYLE_SECONDARY_BTN)
    apply_preset_btn.setToolTip("按所选模式批量调整渲染、数据源与告警等设置")
    apply_preset_btn.clicked.connect(win._apply_performance_preset)
    preset_row.addWidget(preset_label)
    preset_row.addWidget(performance_mode_combo, 1)
    preset_row.addWidget(apply_preset_btn)
    block3_layout.addLayout(preset_row)
    preset_hint = QLabel("切换后立即应用对应性能与显示设置。")
    preset_hint.setWordWrap(True)
    _set_widget_style(preset_hint, STYLE_HINT)
    block3_layout.addWidget(preset_hint)
    render_row = QHBoxLayout()
    cpu_radio = QRadioButton("CPU 渲染（软件）")
    opengl_radio = QRadioButton("GPU 渲染（OpenGL）")
    _set_widget_style(cpu_radio, STYLE_LABEL)
    _set_widget_style(opengl_radio, STYLE_LABEL)
    backend = getattr(win.config.gui_config, 'render_backend', None) or ("opengl" if win.config.gui_config.use_gpu_rendering else "cpu")
    if backend == "opengl":
        opengl_radio.setChecked(True)
    else:
        cpu_radio.setChecked(True)
    cpu_radio.setToolTip("兼容性更好，修改后立即热切换生效")
    opengl_radio.setToolTip("硬件加速（OpenGL），修改后立即热切换生效")
    render_row.addWidget(cpu_radio)
    render_row.addWidget(opengl_radio)
    render_row.addStretch()
    block3_layout.addLayout(render_row)
    perf_row = QWidget()
    perf_row_layout = QHBoxLayout(perf_row)
    perf_row_layout.setContentsMargins(0, 0, 0, 0)
    perf_row_layout.setSpacing(12)
    vsync_checkbox = QCheckBox("启用垂直同步")
    vsync_checkbox.setChecked(win.config.gui_config.vsync_enabled)
    _set_widget_style(vsync_checkbox, STYLE_CHECKBOX)
    fps_label = QLabel("目标帧率:")
    _set_widget_style(fps_label, STYLE_LABEL)
    fps_spin = QSpinBox()
    fps_spin.setMinimum(1)
    fps_spin.setMaximum(240)
    fps_spin.setValue(int(win.config.gui_config.target_fps))
    fps_spin.setToolTip("1–240 fps。开启 VSync 时实际帧率跟随显示器。")
    _set_widget_style(fps_spin, STYLE_SPINBOX)
    # 目标帧率子组：标签 + 输入框 + 单位，内部紧凑 8px
    fps_group = QWidget()
    fps_group_layout = QHBoxLayout(fps_group)
    fps_group_layout.setContentsMargins(0, 0, 0, 0)
    fps_group_layout.setSpacing(8)
    fps_group_layout.addWidget(fps_label)
    fps_group_layout.addWidget(fps_spin)
    fps_group_layout.addWidget(QLabel("fps"))
    perf_row_layout.addWidget(vsync_checkbox)
    perf_row_layout.addWidget(fps_group)
    perf_row_layout.addStretch()
    block3_layout.addWidget(perf_row)
    group_render_layout = QVBoxLayout(group_render)
    group_render_layout.setContentsMargins(*GROUP_MARGINS)
    group_render_layout.addWidget(block3)
    main_layout.addWidget(group_render)
    main_layout.addSpacing(SPACING_BLOCK)

    # ---------- 预警/消息更新 ----------
    group_alert = QGroupBox("预警/消息更新")
    _prep_groupbox(group_alert)
    block_alert_update = _prep_card_block()
    block_alert_update_layout = QVBoxLayout(block_alert_update)
    block_alert_update_layout.setContentsMargins(0, 0, 0, 0)
    block_alert_update_layout.setSpacing(6)
    win.show_one_alert_per_received_checkbox = QCheckBox("收到预警更新报立即切换")
    win.show_one_alert_per_received_checkbox.setChecked(
        getattr(win.config.message_config, 'show_one_alert_per_received', False)
    )
    win.show_one_alert_per_received_checkbox.setToolTip(
        "开启后，收到预警更新报时立即切换并显示最新内容；关闭时仅后台替换，不打断当前滚动。默认关闭。"
    )
    _set_widget_style(win.show_one_alert_per_received_checkbox, STYLE_CHECKBOX)
    block_alert_update_layout.addWidget(win.show_one_alert_per_received_checkbox)
    win.force_single_line_checkbox = QCheckBox("强制单行")
    win.force_single_line_checkbox.setChecked(
        getattr(win.config.message_config, 'force_single_line', True)
    )
    win.force_single_line_checkbox.setToolTip(
        "开启后，将数据源中的换行符替换为空格，保证滚动字幕始终单行显示。关闭则保留多行（由数据源决定）。"
    )
    _set_widget_style(win.force_single_line_checkbox, STYLE_CHECKBOX)
    block_alert_update_layout.addWidget(win.force_single_line_checkbox)
    mc = win.config.message_config
    win.custom_text_return_after_warning_checkbox = QCheckBox("预警后限时显示速报（beta）")
    win.custom_text_return_after_warning_checkbox.setChecked(
        getattr(win.config.message_config, 'custom_text_return_after_warning', False)
    )
    win.custom_text_return_after_warning_checkbox.setToolTip(
        "仅在「数据源」为「自定义文本」时生效。开启后：默认显示自定义文本；有预警时优先显示预警；预警结束且有速报或在无预警时直接收到速报时，将限时显示速报，超时（默认 5 分钟，可在配置中调整）后自动恢复为仅显示自定义文本。"
    )
    _set_widget_style(win.custom_text_return_after_warning_checkbox, STYLE_CHECKBOX)
    block_alert_update_layout.addWidget(win.custom_text_return_after_warning_checkbox)
    custom_text_return_row = QHBoxLayout()
    custom_text_return_row.setSpacing(8)
    custom_text_return_label = QLabel("速报最多显示（分钟）:")
    _set_widget_style(custom_text_return_label, STYLE_LABEL)
    custom_text_return_minutes_spin = QSpinBox()
    custom_text_return_minutes_spin.setRange(1, 60)
    return_sec = getattr(mc, 'custom_text_return_seconds', 300) or 300
    current_return_min = max(1, min(60, return_sec // 60))
    custom_text_return_minutes_spin.setValue(current_return_min)
    _set_widget_style(custom_text_return_minutes_spin, STYLE_SPINBOX)
    custom_text_return_minutes_spin.setToolTip("默认 5 分钟；越大则速报展示越久再切回自定义文本。")
    return_after_checked = getattr(win.config.message_config, 'custom_text_return_after_warning', False)
    custom_text_return_minutes_spin.setEnabled(return_after_checked)
    win.custom_text_return_after_warning_checkbox.toggled.connect(
        lambda checked: win._on_custom_text_return_after_warning_toggled(checked, custom_text_return_minutes_spin)
    )
    custom_text_return_row.addWidget(custom_text_return_label)
    custom_text_return_row.addWidget(custom_text_return_minutes_spin)
    custom_text_return_row.addStretch()
    block_alert_update_layout.addLayout(custom_text_return_row)
    warning_min_display_row = QHBoxLayout()
    warning_min_display_row.setSpacing(8)
    min_display_label = QLabel("预警最少展示时长（分钟）:")
    _set_widget_style(min_display_label, STYLE_LABEL)
    warning_min_display_spin = QSpinBox()
    warning_min_display_spin.setRange(1, 15)
    current_min = max(1, int(getattr(mc, 'warning_min_display_seconds', 300)) // 60)
    warning_min_display_spin.setValue(min(15, current_min))
    _set_widget_style(warning_min_display_spin, STYLE_SPINBOX)
    warning_min_display_spin.setToolTip(
        "发震有效期已过后的短宽限（分钟），且实际宽限不会超过该源的发震有效期窗口。"
        "不会单独把预警拖到超过发震有效期很久。默认 5 分钟。"
    )
    warning_min_display_row.addWidget(min_display_label)
    warning_min_display_row.addWidget(warning_min_display_spin)
    warning_min_display_row.addStretch()
    block_alert_update_layout.addLayout(warning_min_display_row)
    win.disable_warning_expiry_test_cb = QCheckBox("关闭预警有效期（测试用）")
    win.disable_warning_expiry_test_cb.setChecked(
        bool(getattr(mc, "disable_warning_expiry_for_test", False))
    )
    win.disable_warning_expiry_test_cb.setToolTip(
        "开启后不过滤过期预警，便于用历史数据测试显示效果。"
    )
    _set_widget_style(win.disable_warning_expiry_test_cb, STYLE_CHECKBOX)
    block_alert_update_layout.addWidget(win.disable_warning_expiry_test_cb)
    alert_hint = QLabel("保存后立即生效。")
    _set_widget_style(alert_hint, STYLE_HINT)
    block_alert_update_layout.addWidget(alert_hint)
    group_alert_layout = QVBoxLayout(group_alert)
    group_alert_layout.setContentsMargins(*GROUP_MARGINS)
    group_alert_layout.addWidget(block_alert_update)
    main_layout.addWidget(group_alert)
    main_layout.addSpacing(SPACING_BLOCK)

    # ---------- 自动更新 ----------
    group_auto_update = QGroupBox("自动更新")
    _prep_groupbox(group_auto_update)
    block_auto_update = _prep_card_block()
    block_auto_update_layout = QVBoxLayout(block_auto_update)
    block_auto_update_layout.setContentsMargins(0, 0, 0, 0)
    block_auto_update_layout.setSpacing(6)
    auto_update_startup_cb = QCheckBox("启动时检查更新")
    auto_update_startup_cb.setChecked(
        getattr(win.config.gui_config, 'auto_update_check_on_startup', True)
    )
    _set_widget_style(auto_update_startup_cb, STYLE_CHECKBOX)
    block_auto_update_layout.addWidget(auto_update_startup_cb)
    check_update_btn = QPushButton("检查更新")
    check_update_btn.clicked.connect(win._on_auto_update_check_clicked)
    block_auto_update_layout.addWidget(check_update_btn)
    group_auto_update_layout = QVBoxLayout(group_auto_update)
    group_auto_update_layout.setContentsMargins(*GROUP_MARGINS)
    group_auto_update_layout.addWidget(block_auto_update)
    main_layout.addWidget(group_auto_update)
    main_layout.addSpacing(SPACING_BLOCK)

    # ---------- 5. 非预警时显示 ----------
    group_mode = QGroupBox("非预警时显示")
    _prep_groupbox(group_mode)
    gm_layout = QVBoxLayout(group_mode)
    gm_layout.setContentsMargins(*GROUP_MARGINS)
    gm_layout.setSpacing(GROUP_SPACING)
    win.report_mode_group = QButtonGroup(scrollable_widget)
    win.radio_report = QRadioButton("地震速报")
    win.radio_custom_text = QRadioButton("自定义文本")
    win.report_mode_group.addButton(win.radio_report)
    win.report_mode_group.addButton(win.radio_custom_text)
    use_custom = getattr(win.config.message_config, 'use_custom_text', False)
    win.radio_report.setChecked(not use_custom)
    win.radio_custom_text.setChecked(use_custom)
    _set_widget_style(win.radio_report, STYLE_LABEL + " padding: 2px 0;")
    _set_widget_style(win.radio_custom_text, STYLE_LABEL + " padding: 2px 0;")
    gm_layout.addWidget(win.radio_report)
    gm_layout.addWidget(win.radio_custom_text)
    mode_hint = QLabel("切换后立即生效；自定义文本在下方编辑。")
    _set_widget_style(mode_hint, STYLE_HINT)
    mode_hint.setWordWrap(True)
    gm_layout.addWidget(mode_hint)
    main_layout.addWidget(group_mode)
    main_layout.addSpacing(SPACING_BLOCK)

    # ---------- 6. 自定义文本 ----------
    group_custom = QGroupBox("自定义文本")
    _prep_groupbox(group_custom)
    block5 = _prep_card_block()
    block5_layout = QVBoxLayout(block5)
    block5_layout.setContentsMargins(0, 0, 0, 0)
    block5_layout.setSpacing(6)
    custom_hint = QLabel("选择「自定义文本」后，非预警时显示此处内容。")
    _set_widget_style(custom_hint, STYLE_HINT)
    custom_hint.setWordWrap(True)
    custom_hint.setMaximumWidth(360)
    block5_layout.addWidget(custom_hint)
    win.custom_text_edit = QPlainTextEdit()
    win.custom_text_edit.setPlaceholderText("输入要滚动显示的自定义文本...")
    win.custom_text_edit.setMinimumHeight(100)
    win.custom_text_edit.setMaximumWidth(360)
    win.custom_text_edit.setPlainText(win.config.message_config.custom_text or "")
    block5_layout.addWidget(win.custom_text_edit)
    group_custom_layout = QVBoxLayout(group_custom)
    group_custom_layout.setContentsMargins(*GROUP_MARGINS)
    group_custom_layout.addWidget(block5)
    main_layout.addWidget(group_custom)


    win.display_vars.update({
        'speed': speed_slider,
        'width': width_spin,
        'height': height_spin,
        'opacity': opacity_slider,
        'vsync_enabled': vsync_checkbox,
        'target_fps': fps_spin,
        'timezone': timezone_combo,
        'always_on_top': always_on_top_cb,
        'borderless': borderless_cb,
        'minimize_to_tray': minimize_tray_cb,
        'toast_notifications_enabled': toast_notify_cb,
        'weather_region_filter_enabled': weather_region_cb,
        'weather_region_filter': weather_region_edit,
        'weather_level_filter': weather_level_combo,
        'auto_update_check_on_startup': auto_update_startup_cb,
        'warning_min_display_seconds': warning_min_display_spin,
        'custom_text_return_seconds': custom_text_return_minutes_spin,
    })

    win.render_vars = {'cpu_radio': cpu_radio, 'opengl_radio': opengl_radio}
    win.performance_vars = {
        'performance_mode_combo': performance_mode_combo,
        'apply_preset_btn': apply_preset_btn,
    }
    
    main_layout.addStretch()
    _add_tab_save_row(main_layout, win._save_appearance_settings)
    scroll_area.setWidget(scrollable_widget)
    win.notebook.addTab(scroll_area, "显示")

