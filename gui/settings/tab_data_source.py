#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""数据源设置标签页（从 SettingsWindow._create_data_source_tab 迁出）。"""
from __future__ import annotations

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QCheckBox,
    QRadioButton, QButtonGroup, QGroupBox, QSpinBox,
)
from PyQt5.QtCore import Qt

from config import (
    P2PQUAKE_WSS_URL,
    p2pquake_master_enabled,
    JIAN_TYPHOON_HTTP,
    JIAN_SUB_SOURCE_SPECS,
    JIAN_SHORT_TO_PARSE_FLAG,
    JIAN_MASTER_KEY,
    WOLFX_MASTER_KEY,
    WHEWS_MASTER_KEY,
    AUX_SOURCES_MASTER_KEY,
    WHEWS_HOST_PRIMARY,
    WHEWS_HOST_BACKUP,
    DATA_PROVIDER_WHEWS,
    DATA_PROVIDER_JIAN,
    DATA_PROVIDER_CAPQHT,
    DATA_PROVIDER_EQSC,
    CAPQHT_MASTER_KEY,
    CAPQHT_SUB_SOURCE_SPECS,
    CAPQHT_SHORT_TO_PARSE_FLAG,
    wolfx_master_enabled,
    aux_sources_enabled,
    normalize_whews_endpoint_mode,
    WHEWS_ENDPOINT_MODE_AUTO,
    WHEWS_ENDPOINT_MODE_PRIMARY,
    WHEWS_ENDPOINT_MODE_BACKUP,
    JIAN_ENDPOINT_MODE_AUTO,
    JIAN_ENDPOINT_MODE_PRIMARY,
    JIAN_ENDPOINT_MODE_BACKUP,
    JIAN_API_HOST_PRIMARY,
    JIAN_API_HOST_BACKUP,
    WOLFX_ALL_EEW_URL,
    WOLFX_CWA_EEW_URL,
    WOLFX_CENC_EQLIST_URL,
    WOLFX_JMA_EQLIST_URL,
    NOWQUAKE_CENCINT_WSS_URL,
    PANCAKES_WS_ALL_URL,
    pancakes_master_enabled,
    sync_weather_source_to_provider,
)


def _ui():
    """延迟取 window 内样式/控件工具，避免与 window 循环导入。"""
    from gui.settings import window as w
    return w


from gui.settings.tab_data_source_main import build_main_panels
from gui.settings.tab_data_source_aux import build_aux_panels

def build(win) -> None:
    """创建数据源设置标签页（主数据源四选一 + 全局辅助源）。"""
    w = _ui()
    _FittingScrollArea = w._FittingScrollArea
    _prepare_scroll_body = w._prepare_scroll_body
    _prep_groupbox = w._prep_groupbox
    _set_widget_style = w._set_widget_style
    COLOR_PAGE_BG = w.COLOR_PAGE_BG
    COLOR_TEXT = w.COLOR_TEXT
    MARGIN_TAB = w.MARGIN_TAB
    SPACING_BLOCK = w.SPACING_BLOCK
    GROUP_MARGINS = w.GROUP_MARGINS
    GROUP_SPACING = w.GROUP_SPACING
    STYLE_HINT = w.STYLE_HINT
    STYLE_LABEL = w.STYLE_LABEL
    STYLE_CHECKBOX_SOURCE = w.STYLE_CHECKBOX_SOURCE
    STYLE_PROVIDER_RADIO = w.STYLE_PROVIDER_RADIO
    STYLE_SELECT_ALL_BTN = w.STYLE_SELECT_ALL_BTN
    STYLE_SAVE_BTN = w.STYLE_SAVE_BTN
    STYLE_STATUS_NEUTRAL = w.STYLE_STATUS_NEUTRAL
    STYLE_LINEEDIT = w.STYLE_LINEEDIT
    STYLE_SPINBOX = w.STYLE_SPINBOX
    STYLE_SECONDARY_BTN = w.STYLE_SECONDARY_BTN
    STYLE_AUDIO_COMPACT_BTN = w.STYLE_AUDIO_COMPACT_BTN
    from gui.qt_light_theme import apply_light_palette
    scroll_area = _FittingScrollArea()
    scrollable_widget = QWidget()
    _prepare_scroll_body(scrollable_widget)
    scroll_layout = QVBoxLayout(scrollable_widget)
    scroll_layout.setContentsMargins(MARGIN_TAB, MARGIN_TAB, MARGIN_TAB, MARGIN_TAB)
    scroll_layout.setSpacing(SPACING_BLOCK)


    # 顶部：主数据源四选一（Whews / Jian / CAPQHT / EQSC）
    group_provider = QGroupBox("主数据源")
    _prep_groupbox(group_provider)
    gp_layout = QVBoxLayout(group_provider)
    gp_layout.setContentsMargins(*GROUP_MARGINS)
    gp_layout.setSpacing(GROUP_SPACING)
    provider_row = QHBoxLayout()
    provider_row.setSpacing(24)
    win.data_provider_group = QButtonGroup(win)
    win.radio_provider_whews = QRadioButton("Whews")
    win.radio_provider_jian = QRadioButton("Jian Project")
    win.radio_provider_capqht = QRadioButton("CAPQHT")
    win.radio_provider_eqsc = QRadioButton("EQSC")
    for rb in (
        win.radio_provider_whews,
        win.radio_provider_jian,
        win.radio_provider_capqht,
        win.radio_provider_eqsc,
    ):
        _set_widget_style(rb, STYLE_PROVIDER_RADIO)
        provider_row.addWidget(rb)
    win.data_provider_group.addButton(win.radio_provider_whews, 0)
    win.data_provider_group.addButton(win.radio_provider_jian, 1)
    win.data_provider_group.addButton(win.radio_provider_capqht, 2)
    win.data_provider_group.addButton(win.radio_provider_eqsc, 3)
    provider_row.addStretch()
    gp_layout.addLayout(provider_row)
    provider_hint = QLabel("保存后切换主数据源并重新连接。")
    _set_widget_style(provider_hint, STYLE_HINT)
    provider_hint.setWordWrap(True)
    gp_layout.addWidget(provider_hint)
    scroll_layout.addWidget(group_provider)
    win._yield_to_main_loop()


    build_main_panels(win, scroll_layout)
    win._yield_to_main_loop()
    build_aux_panels(win, scroll_layout)
    win._yield_to_main_loop()

    def _update_data_provider_panels_visible():
        """切换主数据源时显示/隐藏 Whews / Jian / CAPQHT / EQSC 面板。"""
        win.ds_panel_whews.setVisible(win.radio_provider_whews.isChecked())
        win.ds_panel_jian.setVisible(win.radio_provider_jian.isChecked())
        if hasattr(win, "ds_panel_capqht"):
            win.ds_panel_capqht.setVisible(win.radio_provider_capqht.isChecked())
        if hasattr(win, "ds_panel_eqsc"):
            win.ds_panel_eqsc.setVisible(win.radio_provider_eqsc.isChecked())

    def _sync_weather_checkboxes_to_provider():
        """主源切换时：气象勾选跟随当前主源；CAPQHT/EQSC 无气象则暂关，切回后按意向恢复。"""
        jian_cb = getattr(win, "jian_parse_weather_cb", None)
        whews_cb = getattr(win, "whews_parse_weatheralarm_cb", None)
        if jian_cb is None or whews_cb is None:
            return
        want_no_weather = (
            (hasattr(win, "radio_provider_capqht") and win.radio_provider_capqht.isChecked())
            or (hasattr(win, "radio_provider_eqsc") and win.radio_provider_eqsc.isChecked())
        )
        any_on = jian_cb.isChecked() or whews_cb.isChecked()
        if any_on:
            win._weather_wanted = True
        wanted = bool(getattr(win, "_weather_wanted", False)) or any_on
        win._weather_mutex_sync = True
        win._weather_provider_sync = True
        try:
            if want_no_weather:
                # 仅隐藏勾选；保留 _weather_wanted，避免切回 Jian/Whews 后气象被清掉
                whews_cb.setChecked(False)
                jian_cb.setChecked(False)
                return
            if not wanted:
                return
            want_whews = win.radio_provider_whews.isChecked()
            whews_cb.setChecked(want_whews)
            jian_cb.setChecked(not want_whews)
            win._weather_wanted = True
        finally:
            win._weather_provider_sync = False
            win._weather_mutex_sync = False

    def _on_data_provider_toggled(_checked: bool = False):
        _update_data_provider_panels_visible()
        # 仅在被勾选的那一侧触发，避免两次 toggled 各跑一遍
        sender = win.sender()
        if sender is not None and hasattr(sender, "isChecked") and not sender.isChecked():
            return
        _sync_weather_checkboxes_to_provider()
        if hasattr(win, "_mark_settings_dirty"):
            win._mark_settings_dirty()

    def _update_aux_panels_visible():
        """辅助总开关：关闭时隐藏各分区；开启时全部展示。"""
        on = True
        if hasattr(win, "aux_sources_master_cb"):
            on = win.aux_sources_master_cb.isChecked()
        if hasattr(win, "aux_panels_container"):
            win.aux_panels_container.setVisible(on)
        if hasattr(win, "aux_panel_wolfx"):
            win.aux_panel_wolfx.setVisible(on)
        if hasattr(win, "aux_panel_p2p"):
            win.aux_panel_p2p.setVisible(on)
        if hasattr(win, "aux_panel_pancakes"):
            win.aux_panel_pancakes.setVisible(on)

    win._update_aux_panels_visible = _update_aux_panels_visible
    win._sync_weather_checkboxes_to_provider = _sync_weather_checkboxes_to_provider

    # 初始气象意向：配置里已开，或当前主源面板勾选
    jian_w = getattr(win, "jian_parse_weather_cb", None)
    whews_w = getattr(win, "whews_parse_weatheralarm_cb", None)
    win._weather_wanted = bool(
        getattr(win.config.message_config, "_weather_wanted", False)
        or (jian_w is not None and jian_w.isChecked())
        or (whews_w is not None and whews_w.isChecked())
        or bool(getattr(win.config.message_config, "jian_parse_weather", False))
        or bool(getattr(win.config.message_config, "whews_parse_weatheralarm", False))
    )

    win.radio_provider_whews.toggled.connect(_on_data_provider_toggled)
    win.radio_provider_jian.toggled.connect(_on_data_provider_toggled)
    win.radio_provider_capqht.toggled.connect(_on_data_provider_toggled)
    win.radio_provider_eqsc.toggled.connect(_on_data_provider_toggled)
    win.aux_sources_master_cb.toggled.connect(lambda _: _update_aux_panels_visible())
    _update_data_provider_panels_visible()
    _update_aux_panels_visible()
    # 打开设置时若主源为 Jian/Whews 且有气象意向，确保勾在当前主源上
    _sync_weather_checkboxes_to_provider()

    scroll_layout.addStretch()

    button_frame = QWidget()
    button_layout = QHBoxLayout(button_frame)
    button_layout.setContentsMargins(0, 10, 0, 0)
    button_layout.addStretch()
    win.select_all_btn = QPushButton("全选")
    win.select_all_btn.setMinimumWidth(100)
    win.select_all_btn.setMinimumHeight(35)
    _set_widget_style(win.select_all_btn, STYLE_SELECT_ALL_BTN)
    win.select_all_btn.clicked.connect(win._toggle_select_all)
    button_layout.addWidget(win.select_all_btn)
    button_layout.addSpacing(10)
    save_btn = QPushButton("保存")
    save_btn.setMinimumWidth(120)
    save_btn.setMinimumHeight(35)
    _set_widget_style(save_btn, STYLE_SAVE_BTN)
    save_btn.clicked.connect(win._save_data_source_settings)
    button_layout.addWidget(save_btn)
    button_layout.addStretch()
    scroll_layout.addWidget(button_frame)

    scroll_area.setWidget(scrollable_widget)
    win.notebook.addTab(scroll_area, "数据源")
    win._update_parse_status_labels()

