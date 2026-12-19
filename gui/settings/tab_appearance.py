#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""外观设置标签页。"""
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
from gui.color_manager import Color48Picker
from gui.image_crop_dialog import ImageCropDialog

def build(win) -> None:
    """创建「外观」标签页：字体、背景、水印、颜色。"""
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

    # ---------- 字体 ----------
    group_font = QGroupBox("字体")
    _prep_groupbox(group_font)

    # 字体、字体大小（第0行）；字体加粗、字体倾斜（第1行）—— 使用内部 QGridLayout 保证列对齐
    font_family_combo = QComboBox()
    font_family_combo.setEditable(False)
    for display_name, actual_family in _get_deduplicated_font_list():
        font_family_combo.addItem(display_name, actual_family)
    current_font = getattr(win.config.gui_config, 'font_family', None) or "SimSun"
    idx = font_family_combo.findData(current_font)
    if idx < 0:
        idx = font_family_combo.findText(_font_base_name(current_font))
    if idx >= 0:
        font_family_combo.setCurrentIndex(idx)
    else:
        font_family_combo.setCurrentIndex(0)
    _set_widget_style(font_family_combo, STYLE_COMBOBOX)
    font_family_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    font_family_combo.setMinimumContentsLength(4)
    font_family_combo.setMinimumWidth(100)
    font_family_combo.setMaximumWidth(160)
    font_family_combo.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
    font_family_label = QLabel("字体:")
    _set_widget_style(font_family_label, STYLE_LABEL)
    font_size_label = QLabel("字体大小:")
    _set_widget_style(font_size_label, STYLE_LABEL)
    font_size_combo = QComboBox()
    font_size_combo.setEditable(False)
    for i in range(10, 101, 2):
        font_size_combo.addItem(f"{i}px", i)
    current_fs = max(10, min(100, win.config.gui_config.font_size))
    idx_fs = font_size_combo.findData(current_fs)
    if idx_fs < 0:
        idx_fs = font_size_combo.findData((current_fs // 2) * 2)
    font_size_combo.setCurrentIndex(max(0, idx_fs))
    _set_widget_style(font_size_combo, STYLE_COMBOBOX)
    font_size_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    font_size_combo.setMinimumContentsLength(4)
    # 需容纳「100px」+ 下拉箭头，避免显示成「40p:」被裁切
    font_size_combo.setMinimumWidth(108)
    font_size_combo.setFixedWidth(108)
    font_bold_cb = QCheckBox("字体加粗")
    font_bold_cb.setChecked(getattr(win.config.gui_config, 'font_bold', False))
    _set_widget_style(font_bold_cb, STYLE_CHECKBOX)
    font_italic_cb = QCheckBox("字体倾斜")
    font_italic_cb.setChecked(getattr(win.config.gui_config, 'font_italic', False))
    _set_widget_style(font_italic_cb, STYLE_CHECKBOX)
    # 用 HBox 紧贴「标签 + 下拉」，避免 Grid 跨列把标签与选择框拉开
    font_block = _prep_card_block()
    font_block_layout = QVBoxLayout(font_block)
    font_block_layout.setContentsMargins(0, 0, 0, 0)
    font_block_layout.setSpacing(6)
    font_row = QHBoxLayout()
    font_row.setContentsMargins(0, 0, 0, 0)
    font_row.setSpacing(6)
    font_row.addWidget(font_family_label)
    font_row.addWidget(font_family_combo)
    font_row.addSpacing(12)
    font_row.addWidget(font_size_label)
    font_row.addWidget(font_size_combo)
    font_row.addStretch(1)
    font_block_layout.addLayout(font_row)
    style_row = QHBoxLayout()
    style_row.setContentsMargins(0, 0, 0, 0)
    style_row.setSpacing(16)
    style_row.addWidget(font_bold_cb)
    style_row.addWidget(font_italic_cb)
    style_row.addStretch(1)
    font_block_layout.addLayout(style_row)
    group_font_layout = QVBoxLayout(group_font)
    group_font_layout.setContentsMargins(*GROUP_MARGINS)
    group_font_layout.setSpacing(4)
    group_font_layout.addWidget(font_block)
    main_layout.addWidget(group_font)
    main_layout.addSpacing(SPACING_BLOCK)

    
    # ---------- 自定义背景 / 毛玻璃（独立分组，避免挤在「窗口」内被裁切） ----------
    from utils.builtin_backgrounds import (
        BUILTIN_BACKGROUNDS,
        builtin_display_name,
        is_builtin_background,
        make_builtin_path,
    )

    group_bg = QGroupBox("自定义背景")
    _prep_groupbox(group_bg)
    group_bg_layout = QVBoxLayout(group_bg)
    group_bg_layout.setContentsMargins(*GROUP_MARGINS)
    group_bg_layout.setSpacing(10)

    _bg_label_w = 112
    bg_preset_row = QHBoxLayout()
    bg_preset_row.setSpacing(8)
    bg_preset_label = QLabel("内置背景:")
    _set_widget_style(bg_preset_label, STYLE_LABEL)
    bg_preset_label.setFixedWidth(_bg_label_w)
    bg_preset_combo = QComboBox()
    _set_widget_style(bg_preset_combo, STYLE_COMBOBOX)
    # 按控件宽度伸缩，不按最长选项撑破右侧边框
    bg_preset_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    bg_preset_combo.setMinimumContentsLength(6)
    bg_preset_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    bg_preset_combo.addItem("纯色（无图片）", "")
    for _fname, _label in BUILTIN_BACKGROUNDS:
        bg_preset_combo.addItem(_label, make_builtin_path(_fname))
    bg_preset_combo.addItem("自定义图片", "__custom__")
    bg_preset_row.addWidget(bg_preset_label)
    bg_preset_row.addWidget(bg_preset_combo, 1)
    group_bg_layout.addLayout(bg_preset_row)

    bg_path_row = QHBoxLayout()
    bg_path_row.setSpacing(8)
    bg_path_label = QLabel("背景图片:")
    _set_widget_style(bg_path_label, STYLE_LABEL)
    bg_path_label.setFixedWidth(_bg_label_w)
    bg_path_edit = QLineEdit()
    bg_path_edit.setReadOnly(True)
    bg_path_edit.setPlaceholderText("未选择（使用纯色背景）")
    _set_widget_style(bg_path_edit, STYLE_LINEEDIT)
    bg_path_edit.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    _bg_cur = str(getattr(win.config.gui_config, "background_image_path", "") or "").strip()
    if _bg_cur:
        bg_path_edit.setText(_bg_cur)
    bg_browse_btn = QPushButton("选择…")
    bg_browse_btn.setFixedWidth(72)
    bg_browse_btn.setMinimumHeight(32)
    bg_crop_btn = QPushButton("裁切…")
    bg_crop_btn.setFixedWidth(72)
    bg_crop_btn.setMinimumHeight(32)
    bg_crop_btn.setToolTip("按当前字幕窗口尺寸裁切（内置与自定义均可）")
    bg_clear_btn = QPushButton("清除")
    bg_clear_btn.setFixedWidth(56)
    bg_clear_btn.setMinimumHeight(32)

    def _sync_bg_preset_combo(path: str) -> None:
        path = (path or "").strip()
        bg_preset_combo.blockSignals(True)
        try:
            if not path:
                bg_preset_combo.setCurrentIndex(0)
            elif is_builtin_background(path):
                idx = bg_preset_combo.findData(path)
                bg_preset_combo.setCurrentIndex(idx if idx >= 0 else 0)
            else:
                idx = bg_preset_combo.findData("__custom__")
                if idx >= 0:
                    bg_preset_combo.setCurrentIndex(idx)
        finally:
            bg_preset_combo.blockSignals(False)
        bg_crop_btn.setEnabled(bool(path))

    def _on_bg_preset_changed(index: int) -> None:
        data = bg_preset_combo.itemData(index)
        if data == "__custom__":
            cur = (bg_path_edit.text() or "").strip()
            if not cur or is_builtin_background(cur):
                _pick_background_image()
            else:
                _sync_bg_preset_combo(cur)
            return
        if not data:
            bg_path_edit.clear()
            bg_path_edit.setToolTip("")
        else:
            path = str(data)
            bg_path_edit.setText(path)
            bg_path_edit.setToolTip(f"内置：{builtin_display_name(path)}")
        _sync_bg_preset_combo(bg_path_edit.text())

    def _pick_background_image():
        path, _ = QFileDialog.getOpenFileName(
            win,
            "选择背景图片",
            "",
            "图片文件 (*.png *.jpg *.jpeg *.bmp *.webp);;所有文件 (*.*)",
        )
        if not path:
            cur = (bg_path_edit.text() or "").strip()
            if not cur or is_builtin_background(cur):
                bg_path_edit.clear()
                _sync_bg_preset_combo("")
            else:
                _sync_bg_preset_combo(cur)
            return
        cropped = win._crop_background_image(path)
        if cropped is None:
            # 用户取消裁切：保留原自定义图，否则清空回到纯色/内置
            cur = (bg_path_edit.text() or "").strip()
            if not cur or is_builtin_background(cur):
                bg_path_edit.clear()
                _sync_bg_preset_combo("")
            else:
                _sync_bg_preset_combo(cur)
            return
        # 同时保留原图，便于之后点「裁切…」重新选区
        stored = win._store_background_image(src_path=path, qimage=cropped)
        if stored:
            bg_path_edit.setText(stored)
            bg_path_edit.setToolTip(f"自定义：{stored}")
            _sync_bg_preset_combo(stored)

    def _recrop_background_image():
        from utils.builtin_backgrounds import resolve_background_image_file

        cur = (bg_path_edit.text() or "").strip()
        if not cur:
            show_info(win, "提示", "请先选择背景图后再裁切。")
            return
        # 内置图：直接裁切资源文件，结果存为自定义图并保留原图供再次裁切
        if is_builtin_background(cur):
            source = resolve_background_image_file(cur)
            if not source:
                show_critical(win, "错误", "找不到内置背景图文件。")
                return
            cropped = win._crop_background_image(source)
            if cropped is None:
                return
            stored = win._store_background_image(src_path=source, qimage=cropped)
            if stored:
                bg_path_edit.setText(stored)
                bg_path_edit.setToolTip(f"自定义：{stored}")
                _sync_bg_preset_combo(stored)
            return
        source = win._resolve_custom_background_source()
        if not source:
            show_critical(
                win,
                "错误",
                "找不到可裁切的原图。请重新「选择…」上传图片（上传时会保留原图供再次裁切）。",
            )
            return
        cropped = win._crop_background_image(source)
        if cropped is None:
            return
        stored = win._store_background_image(qimage=cropped, keep_source=True)
        if stored:
            bg_path_edit.setText(stored)
            bg_path_edit.setToolTip(f"自定义：{stored}")
            _sync_bg_preset_combo(stored)

    def _clear_background_image():
        bg_path_edit.clear()
        bg_path_edit.setToolTip("")
        _sync_bg_preset_combo("")

    bg_browse_btn.clicked.connect(_pick_background_image)
    bg_crop_btn.clicked.connect(_recrop_background_image)
    bg_clear_btn.clicked.connect(_clear_background_image)
    bg_preset_combo.currentIndexChanged.connect(_on_bg_preset_changed)
    # 下拉列表宽度跟控件对齐，避免横向撑出设置页
    _bg_combo_show_popup = bg_preset_combo.showPopup

    def _show_bg_preset_popup():
        view = bg_preset_combo.view()
        w = max(int(bg_preset_combo.width()), 180)
        view.setMinimumWidth(w)
        view.setMaximumWidth(w + 48)
        _bg_combo_show_popup()

    bg_preset_combo.showPopup = _show_bg_preset_popup
    win._sync_bg_preset_combo = _sync_bg_preset_combo
    _sync_bg_preset_combo(_bg_cur)
    if _bg_cur and is_builtin_background(_bg_cur):
        bg_path_edit.setText(_bg_cur)
        bg_path_edit.setToolTip(f"内置：{builtin_display_name(_bg_cur)}")
    bg_path_row.addWidget(bg_path_label)
    bg_path_row.addWidget(bg_path_edit, 1)
    bg_path_row.addWidget(bg_browse_btn)
    bg_path_row.addWidget(bg_crop_btn)
    bg_path_row.addWidget(bg_clear_btn)
    group_bg_layout.addLayout(bg_path_row)

    blur_row = QHBoxLayout()
    blur_row.setSpacing(8)
    blur_label = QLabel("毛玻璃模糊:")
    _set_widget_style(blur_label, STYLE_LABEL)
    blur_label.setFixedWidth(_bg_label_w)
    blur_slider = QSlider(Qt.Horizontal)
    blur_slider.setMinimum(0)
    blur_slider.setMaximum(40)
    blur_slider.setValue(int(getattr(win.config.gui_config, "background_blur_radius", 12) or 0))
    _set_widget_style(blur_slider, STYLE_SLIDER)
    blur_slider.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    blur_slider.setToolTip("0 = 关闭模糊；数值越大毛玻璃越强")
    blur_value = QLabel(str(blur_slider.value()))
    _set_widget_style(blur_value, STYLE_VALUE)
    blur_slider.valueChanged.connect(lambda v: blur_value.setText(str(v)))
    blur_row.addWidget(blur_label)
    blur_row.addWidget(blur_slider, 1)
    blur_row.addWidget(blur_value)
    group_bg_layout.addLayout(blur_row)

    overlay_row = QHBoxLayout()
    overlay_row.setSpacing(8)
    overlay_label = QLabel("遮罩浓度:")
    _set_widget_style(overlay_label, STYLE_LABEL)
    overlay_label.setFixedWidth(_bg_label_w)
    overlay_slider = QSlider(Qt.Horizontal)
    overlay_slider.setMinimum(0)
    overlay_slider.setMaximum(90)
    _ov = float(getattr(win.config.gui_config, "background_overlay_opacity", 0.35) or 0.0)
    overlay_slider.setValue(int(round(max(0.0, min(0.9, _ov)) * 100)))
    _set_widget_style(overlay_slider, STYLE_SLIDER)
    overlay_slider.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    overlay_slider.setToolTip("半透明深色遮罩，保证字幕可读；0=无遮罩")
    overlay_value = QLabel(f"{overlay_slider.value() / 100.0:.2f}")
    _set_widget_style(overlay_value, STYLE_VALUE)
    overlay_slider.valueChanged.connect(
        lambda v: overlay_value.setText(f"{v / 100.0:.2f}")
    )
    overlay_row.addWidget(overlay_label)
    overlay_row.addWidget(overlay_slider, 1)
    overlay_row.addWidget(overlay_value)
    group_bg_layout.addLayout(overlay_row)

    bg_hint = QLabel("上传后可裁切，并调节模糊与遮罩。")
    _set_widget_style(bg_hint, STYLE_HINT)
    bg_hint.setWordWrap(True)
    group_bg_layout.addWidget(bg_hint)

    main_layout.addWidget(group_bg)
    main_layout.addSpacing(SPACING_BLOCK)

    # 水印设置（QGroupBox，含背景水印文字 + 字体/字号/位置）
    group_wm = QGroupBox("水印设置")
    _prep_groupbox(group_wm)
    block_wm = _prep_card_block()
    block_wm_layout = QVBoxLayout(block_wm)
    block_wm_layout.setContentsMargins(0, 0, 0, 0)
    block_wm_layout.setSpacing(8)
    watermark_label = QLabel("背景水印:")
    _set_widget_style(watermark_label, STYLE_LABEL)
    watermark_edit = QLineEdit()
    watermark_edit.setPlaceholderText("留空则不显示")
    watermark_edit.setText(getattr(win.config.gui_config, 'watermark_text', "") or "")
    _set_widget_style(watermark_edit, STYLE_LINEEDIT)
    watermark_text_row = QHBoxLayout()
    watermark_text_row.setSpacing(8)
    watermark_text_row.addWidget(watermark_label)
    watermark_text_row.addWidget(watermark_edit, 1)
    block_wm_layout.addLayout(watermark_text_row)
    wm_hint = QLabel("可单独设置水印字体、字号与位置。")
    _set_widget_style(wm_hint, STYLE_HINT)
    wm_hint.setWordWrap(True)
    wm_hint.setMinimumWidth(0)
    wm_hint.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
    block_wm_layout.addWidget(wm_hint)
    watermark_font_combo = QComboBox()
    watermark_font_combo.setEditable(False)
    current_main_font = getattr(win.config.gui_config, 'font_family', None) or "SimSun"
    follow_label = f"跟随主字体（当前：{current_main_font}）"
    watermark_font_combo.addItem(follow_label, "")
    for display_name, actual_family in _get_deduplicated_font_list():
        watermark_font_combo.addItem(display_name, actual_family)
    wm_ff = getattr(win.config.gui_config, 'watermark_font_family', "") or ""
    if wm_ff:
        idx_ff = watermark_font_combo.findData(wm_ff)
        if idx_ff >= 0:
            watermark_font_combo.setCurrentIndex(idx_ff)
    _set_widget_style(watermark_font_combo, STYLE_COMBOBOX)
    watermark_font_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    watermark_font_combo.setMinimumContentsLength(8)
    watermark_font_combo.setMinimumWidth(120)
    watermark_font_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    wm_font_row = QHBoxLayout()
    wm_adv_label = QLabel("水印字体:")
    _set_widget_style(wm_adv_label, STYLE_LABEL)
    wm_font_row.addWidget(wm_adv_label)
    wm_font_row.addWidget(watermark_font_combo, 1)
    block_wm_layout.addLayout(wm_font_row)
    watermark_font_auto_cb = QCheckBox("自动字号")
    _set_widget_style(watermark_font_auto_cb, STYLE_CHECKBOX)
    wm_fs = int(getattr(win.config.gui_config, 'watermark_font_size', 0) or 0)
    auto_initial = (wm_fs <= 0)
    watermark_font_auto_cb.setChecked(auto_initial)
    watermark_font_size_spin = QSpinBox()
    watermark_font_size_spin.setRange(8, 100)
    base_fs = getattr(win.config.gui_config, 'font_size', 40)
    auto_fs = max(8, int(base_fs * 0.7))
    watermark_font_size_spin.setValue(wm_fs if wm_fs > 0 else auto_fs)
    _set_widget_style(watermark_font_size_spin, STYLE_SPINBOX)
    watermark_font_size_spin.setFixedWidth(72)
    watermark_font_size_spin.setEnabled(not auto_initial)
    def _on_wm_font_auto_changed(checked: bool):
        """水印字号「跟随主字体」勾选时禁用数值输入框。"""
        watermark_font_size_spin.setEnabled(not checked)
    watermark_font_auto_cb.toggled.connect(_on_wm_font_auto_changed)
    wm_size_row = QHBoxLayout()
    wm_size_row.setSpacing(12)
    wm_size_row.addWidget(watermark_font_auto_cb)
    wm_size_row.addWidget(watermark_font_size_spin)
    wm_size_row.addStretch()
    block_wm_layout.addLayout(wm_size_row)
    watermark_pos_combo = QComboBox()
    _set_widget_style(watermark_pos_combo, STYLE_COMBOBOX)
    watermark_pos_combo.setMaximumWidth(200)
    watermark_pos_combo.addItem("斜向 45 度平铺（整屏）", "diagonal")
    watermark_pos_combo.addItem("左上角", "top_left")
    watermark_pos_combo.addItem("右上角", "top_right")
    watermark_pos_combo.addItem("左下角", "bottom_left")
    watermark_pos_combo.addItem("右下角", "bottom_right")
    current_pos = getattr(win.config.gui_config, 'watermark_position', 'diagonal') or 'diagonal'
    idx_pos = watermark_pos_combo.findData(current_pos)
    if idx_pos < 0:
        idx_pos = watermark_pos_combo.findData("diagonal")
    watermark_pos_combo.setCurrentIndex(max(0, idx_pos))
    wm_pos_row = QHBoxLayout()
    wm_pos_label = QLabel("水印位置:")
    _set_widget_style(wm_pos_label, STYLE_LABEL)
    wm_pos_row.addWidget(wm_pos_label)
    wm_pos_row.addWidget(watermark_pos_combo)
    wm_pos_row.addStretch()
    block_wm_layout.addLayout(wm_pos_row)
    group_wm_layout = QVBoxLayout(group_wm)
    group_wm_layout.setContentsMargins(*GROUP_MARGINS)
    group_wm_layout.addWidget(block_wm)
    main_layout.addWidget(group_wm)
    main_layout.addSpacing(SPACING_BLOCK)

    # ---------- 4. 颜色 ----------
    group_color = QGroupBox("颜色")
    _prep_groupbox(group_color)
    block4 = _prep_card_block()
    block4_layout = QVBoxLayout(block4)
    block4_layout.setContentsMargins(0, 0, 0, 0)
    block4_layout.setSpacing(2)
    report_color_value = win.config.message_config.report_color.upper()
    warning_color_value = win.config.message_config.warning_color.upper()
    custom_text_color_value = getattr(win.config.message_config, 'custom_text_color', '#01FF00').upper()
    win.current_report_color = report_color_value
    win.current_warning_color = warning_color_value
    win.current_custom_text_color = custom_text_color_value
    
    def _add_color_row(parent_layout, label_text, color_value, color_type):
        """在颜色区块添加一行：标签、预览、修改/恢复默认按钮。"""
        row = QWidget()
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(8)
        lbl = QLabel(label_text)
        _set_widget_style(lbl, STYLE_LABEL)
        lbl.setMinimumWidth(120)  # 统一标签宽度，三行颜色预览/色值/按钮纵向对齐
        row_layout.addWidget(lbl)
        preview = QLabel()
        preview.setFixedSize(40, 25)
        _set_widget_style(preview, f"background-color: {color_value}; border: 1px solid #000; border-radius: 3px;")
        row_layout.addWidget(preview)
        value_label = QLabel(color_value)
        value_label.setMinimumWidth(80)
        _set_widget_style(value_label, STYLE_VALUE + " font-family: monospace;")
        # value_label 不加入 layout，仅保留引用供颜色更新使用
        btn = QPushButton("修改颜色")
        _set_widget_style(btn, STYLE_SECONDARY_BTN)
        btn.clicked.connect(lambda: win._open_color_picker(color_type))
        row_layout.addWidget(btn)
        reset_btn = QPushButton("恢复默认")
        _set_widget_style(reset_btn, STYLE_HINT + " padding: 4px 10px;")
        reset_btn.clicked.connect(lambda: win._reset_color(color_type))
        row_layout.addWidget(reset_btn)
        row_layout.addStretch()
        parent_layout.addWidget(row)
        return preview, value_label
    
    win.report_color_preview, win.report_color_label = _add_color_row(block4_layout, "地震信息颜色:", report_color_value, 'report')
    win.warning_color_preview, win.warning_color_label = _add_color_row(block4_layout, "地震预警颜色:", warning_color_value, 'warning')
    win.custom_text_color_preview, win.custom_text_color_label = _add_color_row(block4_layout, "自定义文本颜色:", custom_text_color_value, 'custom_text')
    group_color_layout = QVBoxLayout(group_color)
    group_color_layout.setContentsMargins(*GROUP_MARGINS)
    group_color_layout.addWidget(block4)
    main_layout.addWidget(group_color)
    main_layout.addSpacing(SPACING_BLOCK)

    
    win.display_vars.update({
        'font_size': font_size_combo,
        'font_family': font_family_combo,
        'font_bold': font_bold_cb,
        'font_italic': font_italic_cb,
        'background_image_path': bg_path_edit,
        'background_blur_radius': blur_slider,
        'background_overlay_opacity': overlay_slider,
        'watermark_text': watermark_edit,
        'watermark_font_family': watermark_font_combo,
        'watermark_font_auto': watermark_font_auto_cb,
        'watermark_font_size': watermark_font_size_spin,
        'watermark_position': watermark_pos_combo,
    })

    main_layout.addStretch()
    _add_tab_save_row(main_layout, win._save_appearance_settings)
    scroll_area.setWidget(scrollable_widget)
    win.notebook.addTab(scroll_area, "外观")

