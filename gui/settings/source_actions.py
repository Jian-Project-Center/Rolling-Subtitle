#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""设置页：数据源勾选 / HTTP 行 / WeJet 登录等动作。"""
from __future__ import annotations

from typing import Any, List, Optional, Tuple

from PyQt5.QtWidgets import (
    QWidget, QHBoxLayout, QVBoxLayout, QGridLayout, QLabel, QCheckBox, QSpinBox, QPushButton,
)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont, QFontMetrics

from config import (
    DATA_PROVIDER_WHEWS,
    DATA_PROVIDER_JIAN,
    DATA_PROVIDER_CAPQHT,
    normalize_data_provider,
    WHEWS_WS_URLS,
    WOLFX_MASTER_KEY,
    WOLFX_ALL_EEW_URL,
    WOLFX_CWA_EEW_URL,
    WOLFX_CENC_EQLIST_URL,
    WOLFX_JMA_EQLIST_URL,
    EQSC_WS_URL,
    P2PQUAKE_WSS_URL,
    P2PQUAKE_HTTP_SOURCE_KEYS,
    PANCAKES_WS_ALL_URL,
    AUX_SOURCES_MASTER_KEY,
    JIAN_MASTER_KEY,
    CAPQHT_MASTER_KEY,
    WHEWS_MASTER_KEY,
    NOWQUAKE_CENCINT_WSS_URL,
    JIAN_TYPHOON_HTTP,
    DEFAULT_HTTP_POLL_INTERVALS,
    is_whews_url,
    is_jian_project_url,
    aux_sources_enabled,
    wolfx_master_enabled,
    pancakes_master_enabled,
    p2pquake_master_enabled,
    JIAN_SHORT_TO_PARSE_FLAG,
    CAPQHT_SHORT_TO_PARSE_FLAG,
)
from utils.logger import get_logger
from gui.qt_light_theme import show_info, show_warning, show_critical
from gui.settings.ui_chrome import (
    _set_widget_style, STYLE_CHECKBOX, STYLE_CHECKBOX_SOURCE, STYLE_LABEL,
    STYLE_HINT, STYLE_SPINBOX, STYLE_SECONDARY_BTN,
    STYLE_STATUS_NEUTRAL, STYLE_STATUS_CONNECTED, STYLE_STATUS_DISCONNECTED,
    COLOR_TEXT,
)

logger = get_logger()

def add_http_poll_interval_grid(win, parent_layout: QVBoxLayout, sources: List[Tuple[str, str]], ) -> None:
    """在「数据源访问间隔」区块中以网格对齐标签与 Get 间隔输入框。"""
    if not sources:
        return
    grid = QGridLayout()
    grid.setContentsMargins(0, 4, 0, 0)
    grid.setHorizontalSpacing(16)
    grid.setVerticalSpacing(10)
    label_font = QFont()
    label_font.setPixelSize(16)
    fm = QFontMetrics(label_font)
    label_col_w = max(fm.width(label) for _, label in sources) + 12  # 标签列宽按最长名称对齐
    spin_col_w = 110  # 间隔输入框列宽
    hdr_style = "font-size: 14px; color: #666666; font-weight: bold;"
    hdr_name = QLabel("数据源")
    _set_widget_style(hdr_name, hdr_style)
    hdr_interval = QLabel("Get 间隔")
    _set_widget_style(hdr_interval, hdr_style)
    grid.addWidget(hdr_name, 0, 0, Qt.AlignLeft | Qt.AlignVCenter)
    grid.addWidget(hdr_interval, 0, 1, Qt.AlignLeft | Qt.AlignVCenter)
    for row, (url, label) in enumerate(sources, start=1):
        name_lbl = QLabel(label)
        _set_widget_style(name_lbl, STYLE_LABEL)
        name_lbl.setMinimumWidth(label_col_w)
        poll_spin = win._make_http_poll_spinbox(url)  # 每个 HTTP 源独立间隔控件
        poll_spin.setFixedWidth(spin_col_w)
        grid.addWidget(name_lbl, row, 0, Qt.AlignLeft | Qt.AlignVCenter)
        grid.addWidget(poll_spin, row, 1, Qt.AlignLeft | Qt.AlignVCenter)
    grid.setColumnStretch(2, 1)  # 右侧弹性空白
    parent_layout.addLayout(grid)


def add_http_source_row(win, parent, url: str, name: str, default_value: bool = False, status_key: Optional[str] = None, ):
    """添加带 Get 间隔的 HTTP 数据源行（开关 + 间隔 + 状态）。"""
    config_value = win.config.enabled_sources.get(url)
    initial_value = default_value if config_value is None else bool(config_value)
    checkbox = QCheckBox(name, parent)  # HTTP 源连接开关
    checkbox.setChecked(initial_value)
    _set_widget_style(checkbox, STYLE_CHECKBOX_SOURCE)
    win.source_vars[url] = checkbox  # 保存引用供保存/全选时使用
    if url not in win.individual_source_urls:
        win.individual_source_urls.append(url)
    poll_spin = win._make_http_poll_spinbox(url)  # 同行展示 Get 间隔
    sk = status_key or url
    status_label = QLabel("未解析")
    _set_widget_style(status_label, STYLE_STATUS_NEUTRAL)
    status_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
    status_label.setToolTip("解析状态：本会话已收到该源数据 / 尚未收到")
    win.source_parse_labels[sk] = status_label
    win.source_status_texts[sk] = ("已解析", "未解析", "解析状态：本会话已收到该源数据 / 尚未收到")
    row_layout = QHBoxLayout()
    row_layout.addWidget(checkbox)
    row_layout.addWidget(QLabel("Get"))
    row_layout.addWidget(poll_spin)
    row_layout.addStretch()
    row_layout.addWidget(status_label)
    if isinstance(parent.layout(), QVBoxLayout):
        parent.layout().addLayout(row_layout)
    checkbox.stateChanged.connect(win._update_parse_status_labels)  # 勾选变更时刷新状态标签


def add_source_checkbox(win, parent, url, name, is_all_source=False, default_value=False, status_key=None, status_tooltip="解析状态：已解析 / 未解析", status_connected_text="已解析", status_disconnected_text="未解析", with_poll_interval: bool = False, ):
    """添加数据源复选框"""
    config_value = win.config.enabled_sources.get(url)
    # 仅用于复选框初始显示；勿在打开设置页时写回 enabled_sources。
    if config_value is None:
        initial_value = default_value
    else:
        initial_value = config_value

    checkbox = QCheckBox(name, parent)  # 数据源连接/解析开关
    checkbox.setChecked(initial_value)
    _set_widget_style(checkbox, STYLE_CHECKBOX_SOURCE)
    win.source_vars[url] = checkbox  # 以 URL 为键保存，供保存/全选时使用

    if not is_all_source and url:
        win.individual_source_urls.append(url)

    if status_key:
        status_label = QLabel(status_connected_text if initial_value else status_disconnected_text)
        _set_widget_style(status_label, STYLE_STATUS_CONNECTED if initial_value else STYLE_STATUS_NEUTRAL)
        status_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        status_label.setToolTip(status_tooltip)
        win.source_parse_labels[status_key] = status_label
        win.source_status_texts[status_key] = (
            status_connected_text,
            status_disconnected_text,
            status_tooltip,
        )
        row_layout = QHBoxLayout()
        row_layout.addWidget(checkbox)
        if with_poll_interval and url:
            row_layout.addWidget(QLabel("Get"))
            row_layout.addWidget(win._make_http_poll_spinbox(url))
        row_layout.addStretch()
        row_layout.addWidget(status_label)
        if isinstance(parent.layout(), QVBoxLayout):
            parent.layout().addLayout(row_layout)
        else:
            parent.layout().addWidget(checkbox)
    else:
        if with_poll_interval and url:
            row_layout = QHBoxLayout()
            row_layout.addWidget(checkbox)
            row_layout.addWidget(QLabel("Get"))
            row_layout.addWidget(win._make_http_poll_spinbox(url))
            row_layout.addStretch()
            if isinstance(parent.layout(), QVBoxLayout):
                parent.layout().addLayout(row_layout)
            else:
                parent.layout().addWidget(checkbox)
        elif isinstance(parent.layout(), QVBoxLayout):
            parent.layout().addWidget(checkbox)
        else:
            parent.layout().addWidget(checkbox)


def select_all_sources(win):
    """全选所有数据源"""
    if hasattr(win, "aux_sources_master_cb"):
        win.aux_sources_master_cb.setChecked(True)
    if hasattr(win, "wolfx_all_connect_cb"):
        win.wolfx_all_connect_cb.setChecked(True)
    if hasattr(win, "p2pquake_connect_cb"):
        win.p2pquake_connect_cb.setChecked(True)
    for url, checkbox in win.source_vars.items():
        if url and url != win.all_source_url:  # 跳过空URL和all数据源
            checkbox.setChecked(True)
    for attr in [
        'whews_parse_jma_eew_cb',
        'whews_parse_jma_cb',
        'whews_parse_jma_volcano_cb',
        'whews_parse_cwa_eew_cb',
        'whews_parse_sa_eew_cb',
        'whews_parse_kma_eew_cb',
        'whews_parse_early_est_cb',
        'whews_parse_cea_cb',
        'whews_parse_cea_pr_cb',
        'whews_parse_cenc_cb',
        'whews_parse_cwa_cb',
        'whews_parse_hko_cb',
        'whews_parse_usgs_cb',
        'whews_parse_emsc_cb',
        'whews_parse_bcsf_cb',
        'whews_parse_gfz_cb',
        'whews_parse_usp_cb',
        'whews_parse_kma_cb',
        'whews_parse_bmkg_cb',
        'whews_parse_geonet_cb',
        'whews_parse_tmd_cb',
        'whews_parse_ingv_cb',
        'whews_parse_mmd_cb',
        'whews_parse_beijing_cb',
        'whews_parse_yunnan_cb',
        'whews_parse_ningxia_cb',
        'whews_parse_fujian_cb',
        'whews_parse_tsunami_cb',
        'whews_parse_ntwc_cb',
        'whews_parse_ptwc_cb',
        'whews_parse_incois_cb',
        'whews_parse_jma_tsunami_cb',
        'whews_parse_cwa_tsunami_cb',
        'whews_parse_phivolcs_cb',
        'whews_parse_ga_cb',
        'whews_parse_gsras_cb',
        'whews_parse_ipma_cb',
        'whews_parse_afad_cb',
        'whews_parse_noa_cb',
        'whews_parse_nepal_cb',
        'whews_parse_cmt_usgs_cb',
        'whews_parse_cmt_emsc_cb',
        'whews_parse_cmt_cenc_cb',
        'whews_parse_cmt_ingv_cb',
        'whews_parse_weatheralarm_cb',
        'p2pquake_parse_551_cb',
        'p2pquake_parse_552_cb',
        'eqsc_parse_jma_eew_cb',
        'eqsc_parse_cea_cb',
        'eqsc_parse_cea_pr_cb',
        'eqsc_parse_cwa_eew_cb',
        'eqsc_parse_jma_report_cb',
        'eqsc_parse_jma_tsunami_cb',
        'eqsc_parse_cenc_cb',
        'eqsc_parse_cenc_ir_cb',
        'eqsc_parse_cwa_cb',
        'eqsc_parse_hko_cb',
        'eqsc_parse_usgs_cb',
        'eqsc_parse_emsc_cb',
        'eqsc_parse_typhoon_cb',
        'eqsc_parse_volcano_cb',
        'pancakes_parse_gq_cb',
        'pancakes_connect_cb',
    ]:
        cb = getattr(win, attr, None)
        if cb is not None:
            cb.setChecked(True)
    for flag in JIAN_SHORT_TO_PARSE_FLAG.values():
        cb = getattr(win, f"{flag}_cb", None)
        if cb is not None:
            cb.setChecked(True)
    for flag in CAPQHT_SHORT_TO_PARSE_FLAG.values():
        cb = getattr(win, f"{flag}_cb", None)
        if cb is not None:
            cb.setChecked(True)
    win._apply_jma_report_mutex_to_ui(prefer="main")
    win._update_parse_status_labels()
    

def restore_default_selection(win):
    """恢复默认选中状态（主数据源默认 Jian Project）。"""
    if hasattr(win, "radio_provider_jian"):
        win.radio_provider_jian.setChecked(True)
    for url, checkbox in win.source_vars.items():
        if url and url != win.all_source_url:
            checkbox.setChecked(bool(win.config.enabled_sources.get(url, False)))
    if hasattr(win, "wolfx_all_connect_cb"):
        win.wolfx_all_connect_cb.setChecked(
            wolfx_master_enabled(win.config.enabled_sources)
        )
    if hasattr(win, "aux_sources_master_cb"):
        win.aux_sources_master_cb.setChecked(
            aux_sources_enabled(win.config.enabled_sources)
        )
        if hasattr(win, "_update_aux_panels_visible"):
            win._update_aux_panels_visible()
    if hasattr(win, "p2pquake_connect_cb"):
        win.p2pquake_connect_cb.setChecked(p2pquake_master_enabled(win.config.enabled_sources))
    for attr, cfg_name in [
        ('whews_parse_jma_eew_cb', 'whews_parse_jma_eew'),
        ('whews_parse_jma_cb', 'whews_parse_jma'),
        ('whews_parse_jma_volcano_cb', 'whews_parse_jma_volcano'),
        ('whews_parse_cwa_eew_cb', 'whews_parse_cwa_eew'),
        ('whews_parse_sa_eew_cb', 'whews_parse_sa_eew'),
        ('whews_parse_kma_eew_cb', 'whews_parse_kma_eew'),
        ('whews_parse_early_est_cb', 'whews_parse_early_est'),
        ('whews_parse_cea_cb', 'whews_parse_cea'),
        ('whews_parse_cea_pr_cb', 'whews_parse_cea_pr'),
        ('whews_parse_cenc_cb', 'whews_parse_cenc'),
        ('whews_parse_cwa_cb', 'whews_parse_cwa'),
        ('whews_parse_hko_cb', 'whews_parse_hko'),
        ('whews_parse_usgs_cb', 'whews_parse_usgs'),
        ('whews_parse_emsc_cb', 'whews_parse_emsc'),
        ('whews_parse_bcsf_cb', 'whews_parse_bcsf'),
        ('whews_parse_gfz_cb', 'whews_parse_gfz'),
        ('whews_parse_usp_cb', 'whews_parse_usp'),
        ('whews_parse_kma_cb', 'whews_parse_kma'),
        ('whews_parse_bmkg_cb', 'whews_parse_bmkg'),
        ('whews_parse_geonet_cb', 'whews_parse_geonet'),
        ('whews_parse_tmd_cb', 'whews_parse_tmd'),
        ('whews_parse_ingv_cb', 'whews_parse_ingv'),
        ('whews_parse_mmd_cb', 'whews_parse_mmd'),
        ('whews_parse_beijing_cb', 'whews_parse_beijing'),
        ('whews_parse_yunnan_cb', 'whews_parse_yunnan'),
        ('whews_parse_ningxia_cb', 'whews_parse_ningxia'),
        ('whews_parse_fujian_cb', 'whews_parse_fujian'),
        ('whews_parse_tsunami_cb', 'whews_parse_tsunami'),
        ('whews_parse_ntwc_cb', 'whews_parse_ntwc'),
        ('whews_parse_ptwc_cb', 'whews_parse_ptwc'),
        ('whews_parse_incois_cb', 'whews_parse_incois'),
        ('whews_parse_jma_tsunami_cb', 'whews_parse_jma_tsunami'),
        ('whews_parse_cwa_tsunami_cb', 'whews_parse_cwa_tsunami'),
        ('whews_parse_phivolcs_cb', 'whews_parse_phivolcs'),
        ('whews_parse_ga_cb', 'whews_parse_ga'),
        ('whews_parse_gsras_cb', 'whews_parse_gsras'),
        ('whews_parse_ipma_cb', 'whews_parse_ipma'),
        ('whews_parse_afad_cb', 'whews_parse_afad'),
        ('whews_parse_noa_cb', 'whews_parse_noa'),
        ('whews_parse_nepal_cb', 'whews_parse_nepal'),
        ('whews_parse_cmt_usgs_cb', 'whews_parse_cmt_usgs'),
        ('whews_parse_cmt_emsc_cb', 'whews_parse_cmt_emsc'),
        ('whews_parse_cmt_cenc_cb', 'whews_parse_cmt_cenc'),
        ('whews_parse_cmt_ingv_cb', 'whews_parse_cmt_ingv'),
            ('whews_parse_cenc_int_cb', 'whews_parse_cenc_int'),
            ('whews_parse_cmt_gfz_cb', 'whews_parse_cmt_gfz'),
            ('whews_parse_funvisis_cb', 'whews_parse_funvisis'),
            ('whews_parse_cheji_cb', 'whews_parse_cheji'),
            ('whews_parse_nea_cb', 'whews_parse_nea'),
        ('whews_parse_weatheralarm_cb', 'whews_parse_weatheralarm'),
        ('p2pquake_parse_551_cb', 'p2pquake_parse_551'),
        ('p2pquake_parse_552_cb', 'p2pquake_parse_552'),
        ('eqsc_parse_jma_eew_cb', 'eqsc_parse_jma_eew'),
        ('eqsc_parse_cea_cb', 'eqsc_parse_cea'),
        ('eqsc_parse_cea_pr_cb', 'eqsc_parse_cea_pr'),
        ('eqsc_parse_cwa_eew_cb', 'eqsc_parse_cwa_eew'),
        ('eqsc_parse_jma_report_cb', 'eqsc_parse_jma_report'),
        ('eqsc_parse_jma_tsunami_cb', 'eqsc_parse_jma_tsunami'),
        ('eqsc_parse_cenc_cb', 'eqsc_parse_cenc'),
        ('eqsc_parse_cenc_ir_cb', 'eqsc_parse_cenc_ir'),
        ('eqsc_parse_cwa_cb', 'eqsc_parse_cwa'),
        ('eqsc_parse_hko_cb', 'eqsc_parse_hko'),
        ('eqsc_parse_usgs_cb', 'eqsc_parse_usgs'),
        ('eqsc_parse_emsc_cb', 'eqsc_parse_emsc'),
        ('eqsc_parse_typhoon_cb', 'eqsc_parse_typhoon'),
        ('eqsc_parse_volcano_cb', 'eqsc_parse_volcano'),
        ('pancakes_parse_gq_cb', 'pancakes_parse_gq'),
    ]:
        cb = getattr(win, attr, None)
        if cb is not None:
            default_val = getattr(win.config.message_config, cfg_name, True)
            cb.setChecked(bool(default_val))
    for flag in JIAN_SHORT_TO_PARSE_FLAG.values():
        cb = getattr(win, f"{flag}_cb", None)
        if cb is not None:
            cb.setChecked(bool(getattr(win.config.message_config, flag, True)))
    for flag in CAPQHT_SHORT_TO_PARSE_FLAG.values():
        cb = getattr(win, f"{flag}_cb", None)
        if cb is not None:
            cb.setChecked(bool(getattr(win.config.message_config, flag, True)))
    win._apply_jma_report_mutex_to_ui(prefer="main")
    if hasattr(win, "pancakes_gq_min_magnitude_spin"):
        win.pancakes_gq_min_magnitude_spin.setValue(
            float(getattr(win.config.message_config, "pancakes_gq_min_magnitude", 4.5) or 0.0)
        )
    if hasattr(win, "pancakes_connect_cb"):
        win.pancakes_connect_cb.setChecked(
            pancakes_master_enabled(win.config.enabled_sources)
        )
    for url, spin in win.http_poll_spinboxes.items():
        spin.setValue(win.config.get_http_poll_interval(url))
    if hasattr(win, "custom_http_poll_spinbox"):
        win.custom_http_poll_spinbox.setValue(
            win.config.get_http_poll_interval("__custom_http__")
        )
    win._update_parse_status_labels()
    
