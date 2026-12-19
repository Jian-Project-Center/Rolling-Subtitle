#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""音频设置标签页（NHK / JMA / TTS）。"""
from __future__ import annotations

import os
from typing import Any, Dict, List, Optional, Tuple

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton,
    QCheckBox, QRadioButton, QButtonGroup, QGroupBox, QLineEdit, QSpinBox,
    QDoubleSpinBox, QSlider, QComboBox, QPlainTextEdit, QFileDialog,
    QSizePolicy, QColorDialog, QFrame,
)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor, QFont, QFontDatabase, QFontMetrics, QPixmap

from utils.logger import get_logger
from gui.qt_light_theme import show_info, show_warning, show_critical

logger = get_logger()


def _ui():
    from gui.settings import window as w
    return w


from utils.resource_path import get_resource_path

def build(win) -> None:
    """创建音频设置标签页：NHK / JMA 警報音 + TTS。"""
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
    _AUDIO_TIER_TTS = w._AUDIO_TIER_TTS
    from gui.qt_light_theme import apply_light_palette

    scroll_area = _FittingScrollArea()
    scrollable_widget = QWidget()
    _prepare_scroll_body(scrollable_widget)
    main_layout = QVBoxLayout(scrollable_widget)
    main_layout.setContentsMargins(MARGIN_TAB, MARGIN_TAB, MARGIN_TAB, MARGIN_TAB)
    main_layout.setSpacing(SPACING_TAB)

    ac = win.config.alert_config
    _tts_lbl_w = 72
    _tts_field_gap = 12
    _tts_field_x = _tts_lbl_w + _tts_field_gap
    _tts_repeat_col_gap = 24
    _spin_w = 64

    mode_group = QGroupBox("音频设置")
    _prep_groupbox(mode_group)
    mode_layout = QVBoxLayout(mode_group)
    mode_layout.setContentsMargins(*GROUP_MARGINS)
    mode_layout.setSpacing(4)
    mode_hint = QLabel("通用预警/速报使用语音播报；NHK 与 JMA 警报音可单独开启。")
    _set_widget_style(mode_hint, STYLE_HINT)
    mode_hint.setWordWrap(True)
    mode_layout.addWidget(mode_hint)
    main_layout.addWidget(mode_group)

    tier_group = QGroupBox("语音播报开关")
    _prep_groupbox(tier_group)
    tier_grid = QGridLayout(tier_group)
    tier_grid.setContentsMargins(*GROUP_MARGINS)
    tier_grid.setHorizontalSpacing(8)
    tier_grid.setVerticalSpacing(10)
    tier_grid.setColumnStretch(0, 1)

    def _tier_event_label(text: str) -> QLabel:
        lbl = QLabel(text)
        _set_widget_style(lbl, STYLE_LABEL)
        return lbl

    def _tier_half_row(label_text: str, cb: QCheckBox) -> QWidget:
        row = QWidget()
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        lay.addWidget(_tier_event_label(label_text))
        lay.addStretch()
        lay.addWidget(cb)
        return row

    tier_eew_cb = QCheckBox()
    tier_eew_cb.setToolTip("同时控制有感地震与强震预警的语音播报。")
    tier_report_cb = QCheckBox()
    tier_weather_cb = QCheckBox()
    tier_weather_cb.setToolTip("朗读内容与滚动字幕一致（不含左侧图标）。")
    tier_tsunami_cb = QCheckBox()
    tier_tsunami_cb.setToolTip("朗读内容与滚动字幕一致。")

    tier_grid.addWidget(_tier_half_row("地震预警", tier_eew_cb), 0, 0)
    tier_grid.addWidget(_tier_half_row("地震速报", tier_report_cb), 1, 0)
    tier_grid.addWidget(_tier_half_row("气象预警", tier_weather_cb), 2, 0)
    tier_grid.addWidget(_tier_half_row("海啸预警", tier_tsunami_cb), 3, 0)
    main_layout.addWidget(tier_group)

    _sound_title_w = 56
    _sound_path_w = 160
    _repeat_lbl_w = 40
    _test_w = 72

    def _apply_sound_btn_label(btn: QPushButton, path_val: str, default_rel: str) -> None:
        btn.setProperty('_sound_path', path_val or '')
        name = os.path.basename(str((path_val or default_rel) or '').replace(chr(92), '/'))
        btn.setToolTip(path_val or default_rel)
        avail = max(40, btn.width() - 12) if btn.width() > 0 else max(40, _sound_path_w - 16)
        btn.setText(QFontMetrics(btn.font()).elidedText(name or '选择提示音', Qt.ElideMiddle, avail))

    def _build_sound_row(row, title, tooltip, current_path, default_rel, repeat, grid, test_callback=None):
        title_lbl = QLabel(title)
        _set_widget_style(title_lbl, STYLE_LABEL)
        title_lbl.setToolTip(tooltip)
        path_btn = QPushButton()
        _set_widget_style(path_btn, STYLE_AUDIO_FILE_BTN)
        path_btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        _apply_sound_btn_label(path_btn, current_path, default_rel)

        def _pick_sound() -> None:
            start = (path_btn.property('_sound_path') or '').strip()
            start_dir = os.path.dirname(start) if start else ''
            path, _filt = QFileDialog.getOpenFileName(
                win, '选择提示音', start_dir,
                '音频文件 (*.wav *.mp3);;所有文件 (*.*)',
            )
            if path:
                _apply_sound_btn_label(path_btn, path, default_rel)

        path_btn.clicked.connect(_pick_sound)
        repeat_lbl = QLabel('重复')
        _set_widget_style(repeat_lbl, STYLE_LABEL)
        spin = QSpinBox()
        spin.setRange(1, 10)
        spin.setValue(max(1, min(10, int(repeat or 1))))
        spin.setFixedWidth(_spin_w)
        _set_widget_style(spin, STYLE_SPINBOX)
        test_btn = QPushButton('测试')
        _set_widget_style(test_btn, STYLE_AUDIO_COMPACT_BTN)
        test_btn.setFixedWidth(_test_w)
        if test_callback is not None:
            test_btn.clicked.connect(test_callback)
        grid.addWidget(title_lbl, row, 0)
        grid.addWidget(path_btn, row, 1)
        grid.addWidget(repeat_lbl, row, 2)
        grid.addWidget(spin, row, 3)
        grid.addWidget(test_btn, row, 4)
        grid.setColumnStretch(1, 1)
        return path_btn, spin, test_btn

    sound_tier_row = QHBoxLayout()
    sound_tier_row.setSpacing(16)
    nhk_news_bell_cb = QCheckBox("NHK 一级新闻铃")
    nhk_news_bell_cb.setChecked(bool(getattr(ac, 'nhk_news_bell_enabled', False)))
    nhk_news_bell_cb.setToolTip("仅地震情报：震度 6 弱及以上时播放（不含预警）。")
    _set_widget_style(nhk_news_bell_cb, STYLE_CHECKBOX_SOURCE)
    jma_eew_alert_cb = QCheckBox("JMA 警報音")
    jma_eew_alert_cb.setChecked(bool(getattr(ac, 'jma_eew_alert_sound_enabled', True)))
    jma_eew_alert_cb.setToolTip("JMA 緊急地震速報由「予報」升级为「警報」时播放。")
    _set_widget_style(jma_eew_alert_cb, STYLE_CHECKBOX_SOURCE)
    sound_tier_row.addWidget(nhk_news_bell_cb)
    sound_tier_row.addWidget(jma_eew_alert_cb)
    sound_tier_row.addStretch()
    main_layout.addLayout(sound_tier_row)

    nhk_group = QGroupBox()
    _prep_groupbox(nhk_group)
    nhk_outer = QVBoxLayout(nhk_group)
    nhk_outer.setContentsMargins(*GROUP_MARGINS)
    nhk_outer.setSpacing(8)
    nhk_title_lbl = QLabel("NHK 一级新闻铃")
    _set_widget_style(nhk_title_lbl, STYLE_SECTION_TITLE)
    nhk_desc_lbl = QLabel("仅地震情报，震度 6 弱及以上时播放。")
    _set_widget_style(nhk_desc_lbl, STYLE_HINT)
    nhk_desc_lbl.setWordWrap(True)
    nhk_outer.addWidget(nhk_title_lbl)
    nhk_outer.addWidget(nhk_desc_lbl)
    nhk_sound_grid = QGridLayout()
    nhk_sound_grid.setContentsMargins(0, 0, 0, 0)
    nhk_sound_grid.setHorizontalSpacing(6)
    nhk_sound_grid.setVerticalSpacing(12)
    nhk_sound_grid.setColumnMinimumWidth(0, _sound_title_w)
    nhk_sound_grid.setColumnMinimumWidth(1, _sound_path_w)
    nhk_sound_grid.setColumnMinimumWidth(2, _repeat_lbl_w)
    nhk_sound_grid.setColumnMinimumWidth(3, _spin_w)
    nhk_sound_grid.setColumnMinimumWidth(4, _test_w)

    def _test_nhk_bell():
        from utils.audio_alert import play_nhk_news_bell
        win._save_audio_settings()
        play_nhk_news_bell(win.config, force=True)

    nhk_path_btn, nhk_repeat_spin, nhk_test_btn = _build_sound_row(
        0, "提示音", "仅 P2PQuake 日本气象厅地震情报（code 551），不含緊急地震速報。",
        getattr(ac, 'nhk_news_bell_path', '') or '', "media/NHK一級ニュースベル.wav",
        int(getattr(ac, 'nhk_news_bell_repeat', 1) or 1),
        grid=nhk_sound_grid, test_callback=_test_nhk_bell,
    )
    nhk_outer.addLayout(nhk_sound_grid)
    main_layout.addWidget(nhk_group)

    jma_eew_group = QGroupBox()
    _prep_groupbox(jma_eew_group)
    jma_eew_outer = QVBoxLayout(jma_eew_group)
    jma_eew_outer.setContentsMargins(*GROUP_MARGINS)
    jma_eew_outer.setSpacing(8)
    jma_eew_title_lbl = QLabel("JMA 紧急地震速报警报音")
    _set_widget_style(jma_eew_title_lbl, STYLE_SECTION_TITLE)
    jma_eew_desc_lbl = QLabel("预报升为警报时播放（含首报即为警报）。")
    _set_widget_style(jma_eew_desc_lbl, STYLE_HINT)
    jma_eew_desc_lbl.setWordWrap(True)
    jma_eew_outer.addWidget(jma_eew_title_lbl)
    jma_eew_outer.addWidget(jma_eew_desc_lbl)
    jma_eew_sound_grid = QGridLayout()
    jma_eew_sound_grid.setContentsMargins(0, 0, 0, 0)
    jma_eew_sound_grid.setHorizontalSpacing(6)
    jma_eew_sound_grid.setVerticalSpacing(12)
    jma_eew_sound_grid.setColumnMinimumWidth(0, _sound_title_w)
    jma_eew_sound_grid.setColumnMinimumWidth(1, _sound_path_w)
    jma_eew_sound_grid.setColumnMinimumWidth(2, _repeat_lbl_w)
    jma_eew_sound_grid.setColumnMinimumWidth(3, _spin_w)
    jma_eew_sound_grid.setColumnMinimumWidth(4, _test_w)

    def _test_jma_eew_alert():
        from utils.audio_alert import play_jma_eew_alert_sound
        win._save_audio_settings()
        play_jma_eew_alert_sound(win.config, force=True)

    jma_eew_path_btn, jma_eew_repeat_spin, jma_eew_test_btn = _build_sound_row(
        0, "提示音", "JMA / Wolfx JMA 緊急地震速報升级为警報时播放。",
        getattr(ac, 'jma_eew_alert_sound_path', '') or '', "media/NHK緊急地震速報の音.wav",
        int(getattr(ac, 'jma_eew_alert_sound_repeat', 2) or 2),
        grid=jma_eew_sound_grid, test_callback=_test_jma_eew_alert,
    )
    jma_eew_outer.addLayout(jma_eew_sound_grid)
    main_layout.addWidget(jma_eew_group)

    tts_group = QGroupBox("语音播报 (TTS)")
    _prep_groupbox(tts_group)
    tts_outer = QVBoxLayout(tts_group)
    tts_outer.setContentsMargins(*GROUP_MARGINS)
    tts_outer.setSpacing(6)
    tts_hint = QLabel("预警与速报精简朗读；气象、海啸与字幕一致。")
    _set_widget_style(tts_hint, STYLE_HINT)
    tts_hint.setWordWrap(True)
    tts_outer.addWidget(tts_hint)

    def _form_row(label_text: str, widget: QWidget, parent: QWidget) -> QWidget:
        row = QWidget(parent)
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(_tts_field_gap)
        lbl = QLabel(label_text)
        _set_widget_style(lbl, STYLE_LABEL)
        lbl.setFixedWidth(_tts_lbl_w)
        row_layout.addWidget(lbl)
        row_layout.addWidget(widget, 1)
        return row

    tts_rate_spin = QSpinBox(tts_group)
    tts_rate_spin.setRange(80, 300)
    tts_rate_spin.setValue(max(80, min(300, int(getattr(ac, 'tts_rate', 150) or 150))))
    tts_rate_spin.setSuffix(" 字/分")
    _set_widget_style(tts_rate_spin, STYLE_SPINBOX)
    tts_rate_spin.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    tts_outer.addWidget(_form_row("语速", tts_rate_spin, tts_group))

    tts_repeat_row = QWidget(tts_group)
    tts_repeat_grid = QGridLayout(tts_repeat_row)
    tts_repeat_grid.setContentsMargins(0, 0, 0, 0)
    tts_repeat_grid.setHorizontalSpacing(_tts_field_gap)
    tts_repeat_grid.setVerticalSpacing(4)
    tts_repeat_grid.setColumnMinimumWidth(0, _tts_lbl_w)
    tts_repeat_grid.setColumnStretch(2, 1)

    def _add_tts_repeat_cell(parent, label, value):
        cell = QWidget(parent)
        cell_layout = QHBoxLayout(cell)
        cell_layout.setContentsMargins(0, 0, 0, 0)
        cell_layout.setSpacing(2)
        lbl = QLabel(label)
        _set_widget_style(lbl, STYLE_LABEL)
        spin = QSpinBox(cell)
        spin.setRange(1, 10)
        spin.setValue(max(1, min(10, int(value or 1))))
        spin.setFixedWidth(_spin_w)
        _set_widget_style(spin, STYLE_SPINBOX)
        cell_layout.addWidget(lbl)
        cell_layout.addWidget(spin)
        return cell, spin

    tts_repeat_cells = QWidget(tts_repeat_row)
    tts_repeat_cells_grid = QGridLayout(tts_repeat_cells)
    tts_repeat_cells_grid.setContentsMargins(0, 0, 0, 0)
    tts_repeat_cells_grid.setHorizontalSpacing(_tts_repeat_col_gap)
    tts_repeat_cells_grid.setVerticalSpacing(4)
    tts_repeat_cells_grid.setColumnStretch(2, 1)

    tts_repeat_lbl = QLabel("连播")
    _set_widget_style(tts_repeat_lbl, STYLE_LABEL)
    tts_repeat_lbl.setFixedWidth(_tts_lbl_w)
    warning_cell, warning_tts_repeat_spin = _add_tts_repeat_cell(
        tts_repeat_cells, "预警", int(getattr(ac, 'felt_tts_repeat', 1) or 1))
    report_cell, report_tts_repeat_spin = _add_tts_repeat_cell(
        tts_repeat_cells, "速报", int(getattr(ac, 'report_tts_repeat', 1) or 1))
    weather_cell, weather_tts_repeat_spin = _add_tts_repeat_cell(
        tts_repeat_cells, "气象", int(getattr(ac, 'weather_tts_repeat', 1) or 1))
    tsunami_cell, tsunami_tts_repeat_spin = _add_tts_repeat_cell(
        tts_repeat_cells, "海啸", int(getattr(ac, 'tsunami_tts_repeat', 1) or 1))
    tts_repeat_cells_grid.addWidget(warning_cell, 0, 0, Qt.AlignLeft | Qt.AlignVCenter)
    tts_repeat_cells_grid.addWidget(report_cell, 0, 1, Qt.AlignLeft | Qt.AlignVCenter)
    tts_repeat_cells_grid.addWidget(weather_cell, 1, 0, Qt.AlignLeft | Qt.AlignVCenter)
    tts_repeat_cells_grid.addWidget(tsunami_cell, 1, 1, Qt.AlignLeft | Qt.AlignVCenter)
    tts_repeat_cells.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
    tts_repeat_grid.addWidget(tts_repeat_lbl, 0, 0, Qt.AlignLeft | Qt.AlignVCenter)
    tts_repeat_grid.addWidget(tts_repeat_cells, 0, 1, 2, 1)
    tts_outer.addWidget(tts_repeat_row)

    tts_policy_combo = QComboBox(tts_group)
    _set_widget_style(tts_policy_combo, STYLE_COMBOBOX)
    tts_policy_combo.addItem("智能（首报/变化）", "smart")
    tts_policy_combo.addItem("仅首报", "first_only")
    tts_policy_combo.addItem("每次更新", "always")
    policy = str(getattr(ac, 'tts_repeat_policy', 'smart') or 'smart')
    pidx = tts_policy_combo.findData(policy)
    tts_policy_combo.setCurrentIndex(pidx if pidx >= 0 else 0)
    tts_policy_combo.setToolTip(
        "适用于气象/海啸预警。\n"
        "智能：首报必播；内容变化时重播；否则受「同事件最短间隔」限制。\n"
        "仅首报：同一事件只朗读第一次。\n"
        "每次更新：每条更新都朗读，间隔不少于「同事件最短间隔」。\n"
        "地震预警：收到更新报即朗读，不受此策略与间隔限制。\n"
        "地震速报：收到即朗读，同一事件仅朗读一次（CENC 自动测定与正式测定分别朗读）。"
    )
    tts_policy_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    tts_outer.addWidget(_form_row("重复策略", tts_policy_combo, tts_group))

    tts_cooldown_spin = QSpinBox(tts_group)
    tts_cooldown_spin.setRange(0, 600)
    tts_cooldown_spin.setValue(max(0, min(600, int(getattr(ac, 'tts_cooldown_seconds', 60) or 60))))
    tts_cooldown_spin.setSuffix(" 秒")
    _set_widget_style(tts_cooldown_spin, STYLE_SPINBOX)
    tts_cooldown_spin.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    tts_cooldown_spin.setToolTip(
        "适用于气象/海啸预警的重复策略。\n"
        "智能策略下，同一事件内容未变化时，距上次播报至少间隔此秒数才会再次朗读。\n"
        "每次更新策略下，两次朗读的最小间隔（不少于 10 秒）。\n"
        "地震预警不受此间隔限制；地震速报按同事件去重，不使用此间隔。"
    )
    tts_outer.addWidget(_form_row("最短间隔", tts_cooldown_spin, tts_group))
    tts_cooldown_hint = QLabel("最短间隔仅作用于气象与海啸。")
    _set_widget_style(tts_cooldown_hint, STYLE_HINT)
    tts_cooldown_hint.setWordWrap(True)
    tts_cooldown_hint_row = QWidget()
    tts_cooldown_hint_layout = QHBoxLayout(tts_cooldown_hint_row)
    tts_cooldown_hint_layout.setContentsMargins(0, 0, 0, 0)
    tts_cooldown_hint_layout.setSpacing(_tts_field_gap)
    tts_cooldown_hint_spacer = QWidget()
    tts_cooldown_hint_spacer.setFixedWidth(_tts_field_x)
    tts_cooldown_hint_layout.addWidget(tts_cooldown_hint_spacer)
    tts_cooldown_hint_layout.addWidget(tts_cooldown_hint, 1)
    tts_outer.addWidget(tts_cooldown_hint_row)

    tts_test_wrap = QWidget(tts_group)
    tts_test_v = QVBoxLayout(tts_test_wrap)
    tts_test_v.setContentsMargins(0, 0, 0, 0)
    tts_test_v.setSpacing(4)
    tts_test_row1 = QHBoxLayout()
    tts_test_row1.setContentsMargins(0, 0, 0, 0)
    tts_test_row1.setSpacing(6)
    tts_test_row2 = QHBoxLayout()
    tts_test_row2.setContentsMargins(0, 0, 0, 0)
    tts_test_row2.setSpacing(6)
    warning_tts_test_btn = QPushButton("预警")
    _set_widget_style(warning_tts_test_btn, STYLE_AUDIO_COMPACT_BTN)
    report_tts_test_btn = QPushButton("速报")
    _set_widget_style(report_tts_test_btn, STYLE_AUDIO_COMPACT_BTN)
    weather_tts_test_btn = QPushButton("气象")
    _set_widget_style(weather_tts_test_btn, STYLE_AUDIO_COMPACT_BTN)
    tsunami_tts_test_btn = QPushButton("海啸")
    _set_widget_style(tsunami_tts_test_btn, STYLE_AUDIO_COMPACT_BTN)
    for btn in (
        warning_tts_test_btn, report_tts_test_btn,
        weather_tts_test_btn, tsunami_tts_test_btn,
    ):
        btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    tts_test_row1.addWidget(warning_tts_test_btn)
    tts_test_row1.addWidget(report_tts_test_btn)
    tts_test_row2.addWidget(weather_tts_test_btn)
    tts_test_row2.addWidget(tsunami_tts_test_btn)
    tts_test_v.addLayout(tts_test_row1)
    tts_test_v.addLayout(tts_test_row2)

    def _test_tts_kind(kind: str, label: str) -> None:
        from utils.tts_alert import test_tts_from_latest
        win._save_audio_settings()
        if not test_tts_from_latest(win.config, kind):
            show_info(
                win,
                "测试朗读",
                f"暂无{label}样例，请稍后再试。",
            )

    warning_tts_test_btn.clicked.connect(lambda: _test_tts_kind("warning", "预警"))
    report_tts_test_btn.clicked.connect(lambda: _test_tts_kind("report", "速报"))
    weather_tts_test_btn.clicked.connect(lambda: _test_tts_kind("weather", "气象"))
    tsunami_tts_test_btn.clicked.connect(lambda: _test_tts_kind("tsunami", "海啸"))
    tts_test_row = QWidget(tts_group)
    tts_test_row_layout = QHBoxLayout(tts_test_row)
    tts_test_row_layout.setContentsMargins(0, 0, 0, 0)
    tts_test_row_layout.setSpacing(_tts_field_gap)
    tts_test_lbl = QLabel("测试")
    _set_widget_style(tts_test_lbl, STYLE_LABEL)
    tts_test_lbl.setFixedWidth(_tts_lbl_w)
    tts_test_lbl.setAlignment(Qt.AlignTop)
    tts_test_wrap.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
    tts_test_row_layout.addWidget(tts_test_lbl)
    tts_test_row_layout.addWidget(tts_test_wrap, 1)
    tts_outer.addWidget(tts_test_row)
    main_layout.addWidget(tts_group)

    win.audio_vars = {
        'tier_eew_cb': tier_eew_cb,
        'tier_report_cb': tier_report_cb,
        'tier_weather_cb': tier_weather_cb,
        'tier_tsunami_cb': tier_tsunami_cb,
        'nhk_news_bell_cb': nhk_news_bell_cb,
        'nhk_path_btn': nhk_path_btn,
        'nhk_repeat_spin': nhk_repeat_spin,
        'nhk_test_btn': nhk_test_btn,
        'jma_eew_alert_cb': jma_eew_alert_cb,
        'jma_eew_path_btn': jma_eew_path_btn,
        'jma_eew_repeat_spin': jma_eew_repeat_spin,
        'jma_eew_test_btn': jma_eew_test_btn,
        'tts_rate_spin': tts_rate_spin,
        'warning_tts_repeat_spin': warning_tts_repeat_spin,
        'report_tts_repeat_spin': report_tts_repeat_spin,
        'weather_tts_repeat_spin': weather_tts_repeat_spin,
        'tsunami_tts_repeat_spin': tsunami_tts_repeat_spin,
        'tts_policy_combo': tts_policy_combo,
        'tts_cooldown_spin': tts_cooldown_spin,
        'warning_tts_test_btn': warning_tts_test_btn,
        'report_tts_test_btn': report_tts_test_btn,
        'weather_tts_test_btn': weather_tts_test_btn,
        'tsunami_tts_test_btn': tsunami_tts_test_btn,
    }
    win._apply_tier_cb_from_config()

    button_frame = QFrame()
    button_layout = QHBoxLayout(button_frame)
    button_layout.setContentsMargins(0, 6, 0, 0)
    button_layout.addStretch()
    save_btn = QPushButton("保存音频设置")
    save_btn.setMinimumWidth(120)
    save_btn.setMinimumHeight(35)
    _set_widget_style(save_btn, STYLE_SAVE_BTN)
    save_btn.clicked.connect(win._save_audio_settings_and_persist)
    button_layout.addWidget(save_btn)
    button_layout.addStretch()
    main_layout.addWidget(button_frame)

    scroll_area.setWidget(scrollable_widget)
    win.notebook.addTab(scroll_area, "音频")

