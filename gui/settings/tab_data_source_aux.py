#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""数据源设置页辅助源面板（Wolfx / EQSC / P2P / Pancakes）。"""
from __future__ import annotations

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QCheckBox,
    QRadioButton, QButtonGroup, QGroupBox, QLineEdit, QDoubleSpinBox,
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
    CAPQHT_MASTER_KEY,
    CAPQHT_SUB_SOURCE_SPECS,
    CAPQHT_SHORT_TO_PARSE_FLAG,
    wolfx_master_enabled,
    aux_sources_enabled,
    normalize_data_provider,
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
    EQSC_WS_URL,
    PANCAKES_WS_ALL_URL,
    pancakes_master_enabled,
    sync_weather_source_to_provider,
)


def _ui():
    from gui.settings import window as w
    return w


def build_aux_panels(win, scroll_layout) -> None:
    """辅助数据源总开关 + Wolfx / EQSC / P2P / Pancakes。"""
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
    jian_typhoon_poll_sources = [
    (JIAN_TYPHOON_HTTP, "Jian Project 台风实况"),
    ]
    # ---------- 辅助数据源（总开关 + Wolfx/EQSC/P2P 全部展开） ----------
    group_aux_provider = QGroupBox("辅助数据源")
    _prep_groupbox(group_aux_provider)
    gap_layout = QVBoxLayout(group_aux_provider)
    gap_layout.setContentsMargins(*GROUP_MARGINS)
    gap_layout.setSpacing(GROUP_SPACING)
    win.aux_sources_master_cb = QCheckBox("启用辅助数据源")
    win.aux_sources_master_cb.setChecked(
        aux_sources_enabled(win.config.enabled_sources)
    )
    win.aux_sources_master_cb.setToolTip("关闭后隐藏并停止下方辅助数据源。")
    _set_widget_style(win.aux_sources_master_cb, STYLE_CHECKBOX_SOURCE)
    gap_layout.addWidget(win.aux_sources_master_cb)
    aux_hint = QLabel("开启后显示下方辅助数据源，可与主数据源同时使用。")
    _set_widget_style(aux_hint, STYLE_HINT)
    aux_hint.setWordWrap(True)
    gap_layout.addWidget(aux_hint)
    scroll_layout.addWidget(group_aux_provider)
    win.group_aux_provider = group_aux_provider

    win.aux_panels_container = QWidget()
    apply_light_palette(win.aux_panels_container, COLOR_PAGE_BG, COLOR_TEXT)
    win.aux_panels_container.setAttribute(Qt.WA_StyledBackground, True)
    aux_container_layout = QVBoxLayout(win.aux_panels_container)
    aux_container_layout.setContentsMargins(0, 0, 0, 0)
    aux_container_layout.setSpacing(SPACING_BLOCK)

    win.aux_panel_wolfx = QWidget()
    apply_light_palette(win.aux_panel_wolfx, COLOR_PAGE_BG, COLOR_TEXT)
    win.aux_panel_wolfx.setAttribute(Qt.WA_StyledBackground, True)
    aw_layout = QVBoxLayout(win.aux_panel_wolfx)
    aw_layout.setContentsMargins(0, 0, 0, 0)
    aw_layout.setSpacing(SPACING_BLOCK)

    win.aux_panel_eqsc = QWidget()
    apply_light_palette(win.aux_panel_eqsc, COLOR_PAGE_BG, COLOR_TEXT)
    win.aux_panel_eqsc.setAttribute(Qt.WA_StyledBackground, True)
    ae_layout = QVBoxLayout(win.aux_panel_eqsc)
    ae_layout.setContentsMargins(0, 0, 0, 0)
    ae_layout.setSpacing(SPACING_BLOCK)

    win.aux_panel_p2p = QWidget()
    apply_light_palette(win.aux_panel_p2p, COLOR_PAGE_BG, COLOR_TEXT)
    win.aux_panel_p2p.setAttribute(Qt.WA_StyledBackground, True)
    ap_layout = QVBoxLayout(win.aux_panel_p2p)
    ap_layout.setContentsMargins(0, 0, 0, 0)
    ap_layout.setSpacing(SPACING_BLOCK)

    win.aux_panel_pancakes = QWidget()
    apply_light_palette(win.aux_panel_pancakes, COLOR_PAGE_BG, COLOR_TEXT)
    win.aux_panel_pancakes.setAttribute(Qt.WA_StyledBackground, True)
    ao_layout = QVBoxLayout(win.aux_panel_pancakes)
    ao_layout.setContentsMargins(0, 0, 0, 0)
    ao_layout.setSpacing(SPACING_BLOCK)

    # ---------- Wolfx 面板 ----------
    group_wolfx = QGroupBox("Wolfx")
    _prep_groupbox(group_wolfx)
    gw_layout = QVBoxLayout(group_wolfx)
    gw_layout.setContentsMargins(*GROUP_MARGINS)
    gw_layout.setSpacing(GROUP_SPACING)
    wolfx_hint = QLabel(
        "勾选后连接 all_eew 聚合流；"
    )
    _set_widget_style(wolfx_hint, STYLE_HINT)
    wolfx_hint.setWordWrap(True)
    gw_layout.addWidget(wolfx_hint)
    win.wolfx_all_connect_cb = QCheckBox("Wolfx")
    win.wolfx_all_connect_cb.setChecked(
        wolfx_master_enabled(win.config.enabled_sources)
    )
    _set_widget_style(win.wolfx_all_connect_cb, STYLE_CHECKBOX_SOURCE)
    gw_layout.addWidget(win.wolfx_all_connect_cb)

    def _wolfx_row(parse_key: str, title: str):
        """创建 Wolfx 子源复选框行（含解析状态标签）。"""
        cb = QCheckBox(title)
        cb.setChecked(getattr(win.config.message_config, parse_key, True))
        _set_widget_style(cb, STYLE_CHECKBOX_SOURCE)
        st = QLabel("未解析")
        _set_widget_style(st, STYLE_STATUS_NEUTRAL)
        st.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        st.setToolTip(
            "解析状态：本会话已收到该源数据 / 尚未收到"
        )
        win.source_parse_labels[parse_key] = st
        win.source_status_texts[parse_key] = (
            "已解析",
            "未解析",
            "解析状态：本会话已收到该源数据 / 尚未收到",
        )
        row = QHBoxLayout()
        row.addWidget(cb)
        row.addStretch()
        row.addWidget(st)
        gw_layout.addLayout(row)
        return cb

    win.ali_all_parse_nied_cb = _wolfx_row("ali_all_parse_nied", "緊急地震速報（JMA）")
    win.ali_all_parse_early_est_cb = _wolfx_row("ali_all_parse_early_est", "四川省地震局")
    win.ali_all_parse_jma_volcano_cb = _wolfx_row(
        "ali_all_parse_jma_volcano", "福建省地震局"
    )
    win.ali_all_parse_bmkg_cb = _wolfx_row("ali_all_parse_bmkg", "中国地震台网地震预警")
    win.ali_all_parse_cq_eew_cb = _wolfx_row("ali_all_parse_cq_eew", "重庆市地震局")
    win.ali_all_parse_jma_tsunami_cb = _wolfx_row(
        "ali_all_parse_jma_tsunami", "JMA 海啸信息"
    )
    win.ali_all_parse_jma_special_eq_cb = _wolfx_row(
        "ali_all_parse_jma_special_eq", "JMA 南海海槽/北海道三陆情报"
    )
    win._add_source_checkbox(
        group_wolfx,
        WOLFX_CWA_EEW_URL,
        "台湾中央气象署",
        default_value=False,
        status_key=WOLFX_CWA_EEW_URL,
        status_tooltip="解析状态：本会话已解析到该源数据（含过期未上屏） / 尚未解析",
        status_connected_text="已解析",
        status_disconnected_text="未解析",
    )
    win._add_source_checkbox(
        group_wolfx,
        WOLFX_CENC_EQLIST_URL,
        "中国地震台网地震信息",
        default_value=False,
        status_key=WOLFX_CENC_EQLIST_URL,
        status_tooltip="解析状态：本会话已收到该源数据 / 尚未收到",
        status_connected_text="已解析",
        status_disconnected_text="未解析",
    )
    win._add_source_checkbox(
        group_wolfx,
        WOLFX_JMA_EQLIST_URL,
        "JMA 地震情報",
        default_value=False,
        status_key=WOLFX_JMA_EQLIST_URL,
        status_tooltip="解析状态：本会话已收到该源数据 / 尚未收到",
        status_connected_text="已解析",
        status_disconnected_text="未解析",
    )
    aw_layout.addWidget(group_wolfx)

    group_history = QGroupBox("P2PQuake")
    _prep_groupbox(group_history)
    gh_layout = QVBoxLayout(group_history)
    gh_layout.setContentsMargins(*GROUP_MARGINS)
    gh_layout.setSpacing(GROUP_SPACING)
    p2p_hint = QLabel("勾选后连接；启动时会先拉取最新情报。")
    _set_widget_style(p2p_hint, STYLE_HINT)
    p2p_hint.setWordWrap(True)
    gh_layout.addWidget(p2p_hint)
    p2p_wss_url = P2PQUAKE_WSS_URL
    p2p_status_col_w = 88
    win.p2pquake_connect_cb = QCheckBox("P2PQuake")
    win.p2pquake_connect_cb.setToolTip("勾选后连接并接收情报")
    win.p2pquake_connect_cb.setChecked(p2pquake_master_enabled(win.config.enabled_sources))
    _set_widget_style(win.p2pquake_connect_cb, STYLE_CHECKBOX_SOURCE)
    gh_layout.addWidget(win.p2pquake_connect_cb)
    if p2p_wss_url not in win.individual_source_urls:
        win.individual_source_urls.append(p2p_wss_url)

    def _p2p_parse_row(parse_key: str, title: str, default: bool = True) -> QCheckBox:
        """创建 P2PQuake 解析范围复选框行。"""
        cb = QCheckBox(title)
        cb.setChecked(getattr(win.config.message_config, parse_key, default))
        _set_widget_style(cb, STYLE_CHECKBOX_SOURCE)
        st = QLabel("未解析")
        st.setMinimumWidth(p2p_status_col_w)
        st.setFixedWidth(p2p_status_col_w)
        _set_widget_style(st, STYLE_STATUS_NEUTRAL)
        st.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        st.setToolTip("解析状态：本会话已收到该源数据 / 尚未收到")
        win.source_parse_labels[parse_key] = st
        win.source_status_texts[parse_key] = ("已解析", "未解析", "解析状态：本会话已收到该源数据 / 尚未收到")
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(cb)
        row.addStretch()
        row.addWidget(st)
        gh_layout.addLayout(row)
        cb.stateChanged.connect(win._update_parse_status_labels)
        return cb

    win.p2pquake_parse_551_cb = _p2p_parse_row(
        "p2pquake_parse_551", "P2PQuake 日本气象厅 地震情報", default=False
    )
    win.p2pquake_parse_552_cb = _p2p_parse_row("p2pquake_parse_552", "P2PQuake 日本气象厅 津波予報")
    ap_layout.addWidget(group_history)

    # CENC 烈度速报（Nowquake）
    group_cenc_ir = QGroupBox("CENC 烈度速报")
    _prep_groupbox(group_cenc_ir)
    gci_layout = QVBoxLayout(group_cenc_ir)
    gci_layout.setContentsMargins(*GROUP_MARGINS)
    gci_layout.setSpacing(GROUP_SPACING)
    cenc_ir_hint = QLabel("接入中国地震台网烈度速报。")
    _set_widget_style(cenc_ir_hint, STYLE_HINT)
    cenc_ir_hint.setWordWrap(True)
    gci_layout.addWidget(cenc_ir_hint)
    win._add_source_checkbox(
        group_cenc_ir,
        NOWQUAKE_CENCINT_WSS_URL,
        "CENC 烈度速报（Nowquake）",
        default_value=False,
        status_key=NOWQUAKE_CENCINT_WSS_URL,
        status_tooltip="连接状态：已启用 / 未启用",
        status_connected_text="已启用",
        status_disconnected_text="未启用",
    )

    # EQSC 面板
    group_eqsc = QGroupBox("EQSC")
    _prep_groupbox(group_eqsc)
    ge_layout = QVBoxLayout(group_eqsc)
    ge_layout.setContentsMargins(*GROUP_MARGINS)
    ge_layout.setSpacing(GROUP_SPACING)
    eqsc_hint = QLabel(
        '辅助数据源。密钥请在 '
        '<a href="https://equake.top/auth" style="color: #3B82F6;">equake.top/auth</a>'
        ' 申请，粘贴下方并点「连接」；下方勾选订阅内容。'
    )
    eqsc_hint.setOpenExternalLinks(True)
    _set_widget_style(eqsc_hint, STYLE_HINT)
    eqsc_hint.setWordWrap(True)
    ge_layout.addWidget(eqsc_hint)

    eqsc_token_label = QLabel("EQSC 登录密钥：")
    _set_widget_style(eqsc_token_label, STYLE_LABEL)
    ge_layout.addWidget(eqsc_token_label)
    eqsc_token_row = QHBoxLayout()
    eqsc_token_row.setSpacing(8)
    win.eqsc_login_token_entry = QLineEdit()
    win.eqsc_login_token_entry.setPlaceholderText("在 equake.top/auth 申请的登录密钥")
    win.eqsc_login_token_entry.setEchoMode(QLineEdit.Password)
    win.eqsc_login_token_entry.setText(
        getattr(win.config.ws_config, "eqsc_login_token", "") or ""
    )
    _set_widget_style(win.eqsc_login_token_entry, STYLE_LINEEDIT)
    win.eqsc_login_token_entry.setToolTip(
        "仅填写登录密钥；软件内部自动换取 AccessToken，用于 WebSocket 鉴权与按需 HTTP（如烈度详情）。"
    )
    win.eqsc_login_token_entry.textChanged.connect(
        lambda _text: win._refresh_eqsc_auth_status_label(force=True)
    )
    eqsc_token_row.addWidget(win.eqsc_login_token_entry, 1)
    win.eqsc_auth_btn = QPushButton("连接")
    _set_widget_style(win.eqsc_auth_btn, STYLE_AUDIO_COMPACT_BTN)
    win.eqsc_auth_btn.setToolTip("测试登录密钥并完成连接")
    win.eqsc_auth_btn.clicked.connect(win._on_eqsc_auth_test_clicked)
    eqsc_token_row.addWidget(win.eqsc_auth_btn)
    ge_layout.addLayout(eqsc_token_row)
    win.eqsc_auth_status_label = QLabel("请输入登录密钥")
    _set_widget_style(win.eqsc_auth_status_label, STYLE_HINT)
    win.eqsc_auth_status_label.setWordWrap(True)
    ge_layout.addWidget(win.eqsc_auth_status_label)
    win._refresh_eqsc_auth_status_label(force=True)

    win._add_source_checkbox(
        group_eqsc,
        EQSC_WS_URL,
        "EQSC WebSocket",
        default_value=False,
        status_key=EQSC_WS_URL,
        status_tooltip="连接状态：已连接 / 未连接（wss://equake.top/v1v1）",
        status_connected_text="已连接",
        status_disconnected_text="未连接",
    )

    eqsc_status_col_w = 88

    def _eqsc_parse_row(parse_key: str, title: str, default: bool = True) -> QCheckBox:
        """创建 EQSC 解析范围复选框行。"""
        cb = QCheckBox(title)
        cb.setChecked(getattr(win.config.message_config, parse_key, default))
        _set_widget_style(cb, STYLE_CHECKBOX_SOURCE)
        st = QLabel("未解析")
        st.setMinimumWidth(eqsc_status_col_w)
        st.setFixedWidth(eqsc_status_col_w)
        _set_widget_style(st, STYLE_STATUS_NEUTRAL)
        st.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        st.setToolTip("解析状态：本会话已解析到该源数据（含 initial；过期未上屏也算） / 尚未解析")
        win.source_parse_labels[parse_key] = st
        win.source_status_texts[parse_key] = (
            "已解析",
            "未解析",
            "解析状态：本会话已解析到该源数据（含 initial；过期未上屏也算） / 尚未解析",
        )
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(cb)
        row.addStretch()
        row.addWidget(st)
        ge_layout.addLayout(row)
        cb.stateChanged.connect(win._update_parse_status_labels)
        return cb

    win.eqsc_parse_jma_eew_cb = _eqsc_parse_row("eqsc_parse_jma_eew", "JMA 紧急地震速报")
    win.eqsc_parse_cea_cb = _eqsc_parse_row("eqsc_parse_cea", "CEA 地震预警")
    win.eqsc_parse_cea_pr_cb = _eqsc_parse_row("eqsc_parse_cea_pr", "CEA 省局地震预警")
    win.eqsc_parse_cwa_eew_cb = _eqsc_parse_row("eqsc_parse_cwa_eew", "CWA 地震预警")
    win.eqsc_parse_jma_report_cb = _eqsc_parse_row("eqsc_parse_jma_report", "JMA 地震情报")
    win.eqsc_parse_jma_tsunami_cb = _eqsc_parse_row("eqsc_parse_jma_tsunami", "JMA 海啸情报")
    win.eqsc_parse_cenc_cb = _eqsc_parse_row("eqsc_parse_cenc", "CENC 地震列表")
    win.eqsc_parse_cenc_ir_cb = _eqsc_parse_row("eqsc_parse_cenc_ir", "CENC 烈度速报")
    win.eqsc_parse_cwa_cb = _eqsc_parse_row("eqsc_parse_cwa", "CWA 地震列表")
    win.eqsc_parse_hko_cb = _eqsc_parse_row("eqsc_parse_hko", "HKO 地震列表")
    win.eqsc_parse_usgs_cb = _eqsc_parse_row("eqsc_parse_usgs", "USGS 地震列表")
    win.eqsc_parse_emsc_cb = _eqsc_parse_row("eqsc_parse_emsc", "EMSC 地震列表")
    win.eqsc_parse_typhoon_cb = _eqsc_parse_row("eqsc_parse_typhoon", "NMC 台风")
    win.eqsc_parse_volcano_cb = _eqsc_parse_row("eqsc_parse_volcano", "JMA 火山", default=False)
    ae_layout.addWidget(group_eqsc)

    # PancakesAPI 面板
    group_pancakes = QGroupBox("PancakesAPI")
    _prep_groupbox(group_pancakes)
    go_layout = QVBoxLayout(group_pancakes)
    go_layout.setContentsMargins(*GROUP_MARGINS)
    go_layout.setSpacing(GROUP_SPACING)
    pancakes_hint = QLabel(
        '经 '
        '<a href="https://wiki.aloys23.link/wiki/PancakesAPI/%E8%81%9A%E5%90%88" style="color: #3B82F6;">'
        'PancakesAPI</a> 推送 GlobalQuake 等情报。'
    )
    pancakes_hint.setOpenExternalLinks(True)
    _set_widget_style(pancakes_hint, STYLE_HINT)
    pancakes_hint.setWordWrap(True)
    go_layout.addWidget(pancakes_hint)
    pancakes_status_col_w = 88
    win.pancakes_connect_cb = QCheckBox("PancakesAPI")
    win.pancakes_connect_cb.setToolTip("勾选后连接 PancakesAPI")
    win.pancakes_connect_cb.setChecked(
        pancakes_master_enabled(win.config.enabled_sources)
    )
    _set_widget_style(win.pancakes_connect_cb, STYLE_CHECKBOX_SOURCE)
    go_layout.addWidget(win.pancakes_connect_cb)
    if PANCAKES_WS_ALL_URL not in win.individual_source_urls:
        win.individual_source_urls.append(PANCAKES_WS_ALL_URL)

    def _pancakes_parse_row(parse_key: str, title: str, default: bool = True) -> QCheckBox:
        """创建 PancakesAPI 解析范围复选框行。"""
        cb = QCheckBox(title)
        cb.setChecked(getattr(win.config.message_config, parse_key, default))
        _set_widget_style(cb, STYLE_CHECKBOX_SOURCE)
        st = QLabel("未解析")
        st.setMinimumWidth(pancakes_status_col_w)
        st.setFixedWidth(pancakes_status_col_w)
        _set_widget_style(st, STYLE_STATUS_NEUTRAL)
        st.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        st.setToolTip(
            "解析状态：本会话已解析到该源数据（含过期未上屏） / 尚未解析"
        )
        win.source_parse_labels[parse_key] = st
        win.source_status_texts[parse_key] = (
            "已解析",
            "未解析",
            "解析状态：本会话已解析到该源数据（含过期未上屏） / 尚未解析",
        )
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(cb)
        row.addStretch()
        row.addWidget(st)
        go_layout.addLayout(row)
        cb.stateChanged.connect(win._update_parse_status_labels)
        return cb

    win.pancakes_parse_gq_cb = _pancakes_parse_row(
        "pancakes_parse_gq", "GlobalQuake 全球地震预警"
    )
    gq_mag_row = QHBoxLayout()
    gq_mag_row.setContentsMargins(24, 0, 0, 0)
    gq_mag_label = QLabel("GQ 震级阈值：")
    _set_widget_style(gq_mag_label, STYLE_LABEL)
    gq_mag_row.addWidget(gq_mag_label)
    win.pancakes_gq_min_magnitude_spin = QDoubleSpinBox()
    win.pancakes_gq_min_magnitude_spin.setRange(0.0, 10.0)
    win.pancakes_gq_min_magnitude_spin.setSingleStep(0.1)
    win.pancakes_gq_min_magnitude_spin.setDecimals(1)
    win.pancakes_gq_min_magnitude_spin.setValue(
        float(getattr(win.config.message_config, "pancakes_gq_min_magnitude", 4.5) or 0.0)
    )
    win.pancakes_gq_min_magnitude_spin.setToolTip(
        "仅作用于 GlobalQuake 地震预警；0 表示不限制。"
    )
    _set_widget_style(win.pancakes_gq_min_magnitude_spin, STYLE_SPINBOX)
    gq_mag_row.addWidget(win.pancakes_gq_min_magnitude_spin)
    gq_mag_hint = QLabel("（0=不限制）")
    _set_widget_style(gq_mag_hint, STYLE_HINT)
    gq_mag_row.addWidget(gq_mag_hint)
    gq_mag_row.addStretch()
    go_layout.addLayout(gq_mag_row)
    win._wire_weather_source_mutex()
    win._wire_jma_report_mutex()
    ao_layout.addWidget(group_pancakes)

    # 台风 HTTP（全局）
    group_typhoon = QGroupBox("台风实时与历史数据")
    _prep_groupbox(group_typhoon)
    gt_layout = QVBoxLayout(group_typhoon)
    gt_layout.setContentsMargins(*GROUP_MARGINS)
    gt_layout.setSpacing(GROUP_SPACING)
    typhoon_hint = QLabel(
        '经 <a href="https://api.sismotide.top/get/#get-typhoon" style="color: #3B82F6;">Jian Project</a> 轮询台风实况，无需登录。'
    )
    typhoon_hint.setOpenExternalLinks(True)
    _set_widget_style(typhoon_hint, STYLE_HINT)
    typhoon_hint.setWordWrap(True)
    gt_layout.addWidget(typhoon_hint)
    win._add_source_checkbox(
        group_typhoon,
        JIAN_TYPHOON_HTTP,
        "Jian Project 台风实况",
        default_value=True,
        status_key=JIAN_TYPHOON_HTTP,
        status_tooltip="解析状态：本会话已解析到该源数据 / 尚未解析",
        status_connected_text="已解析",
        status_disconnected_text="未解析",
    )
    win._add_http_poll_interval_grid(gt_layout, jian_typhoon_poll_sources)

    aux_container_layout.addWidget(win.aux_panel_wolfx)
    aux_container_layout.addWidget(win.aux_panel_eqsc)
    aux_container_layout.addWidget(win.aux_panel_p2p)
    aux_container_layout.addWidget(win.aux_panel_pancakes)
    scroll_layout.addWidget(win.aux_panels_container)
    win._yield_to_main_loop()
    scroll_layout.addWidget(group_cenc_ir)
    scroll_layout.addWidget(group_typhoon)

    provider = normalize_data_provider(
        getattr(win.config, "data_provider", DATA_PROVIDER_JIAN)
    )
    if provider == DATA_PROVIDER_WHEWS:
        win.radio_provider_whews.setChecked(True)
    elif provider == DATA_PROVIDER_CAPQHT:
        win.radio_provider_capqht.setChecked(True)
    else:
        win.radio_provider_jian.setChecked(True)

