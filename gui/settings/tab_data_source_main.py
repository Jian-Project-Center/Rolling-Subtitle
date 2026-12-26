#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""数据源设置页主源面板（Whews / Jian / CAPQHT / EQSC）。"""
from __future__ import annotations

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QCheckBox,
    QRadioButton, QButtonGroup, QGroupBox, QLineEdit,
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
    normalize_whews_endpoint_mode,
    normalize_jian_endpoint_mode,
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
    from gui.settings import window as w
    return w


def build_main_panels(win, scroll_layout) -> None:
    """Whews / Jian / CAPQHT / EQSC 主源面板。"""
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
    jian_sources = list(JIAN_SUB_SOURCE_SPECS)
    # ---------- Whews 面板 ----------
    win.ds_panel_whews = QWidget()
    apply_light_palette(win.ds_panel_whews, COLOR_PAGE_BG, COLOR_TEXT)
    win.ds_panel_whews.setAttribute(Qt.WA_StyledBackground, True)
    _set_widget_style(win.ds_panel_whews, f"background-color: {COLOR_PAGE_BG};")
    wh_panel_layout = QVBoxLayout(win.ds_panel_whews)
    wh_panel_layout.setContentsMargins(0, 0, 0, 0)
    wh_panel_layout.setSpacing(SPACING_BLOCK)

    group_whews = QGroupBox("Whews")
    _prep_groupbox(group_whews)
    wh_layout = QVBoxLayout(group_whews)
    wh_layout.setContentsMargins(*GROUP_MARGINS)
    wh_layout.setSpacing(GROUP_SPACING)
    wh_hint = QLabel("公开接入，无需登录；保存后连接，下方勾选各情报源。")
    _set_widget_style(wh_hint, STYLE_HINT)
    wh_hint.setWordWrap(True)
    wh_layout.addWidget(wh_hint)

    ep_label = QLabel("服务器选择：")
    _set_widget_style(ep_label, STYLE_LABEL)
    wh_layout.addWidget(ep_label)
    host_row = QHBoxLayout()
    host_row.setSpacing(16)
    win.whews_endpoint_group = QButtonGroup(win)
    win.radio_whews_ep_auto = QRadioButton("自动切换")
    win.radio_whews_ep_primary = QRadioButton("主服务器")
    win.radio_whews_ep_backup = QRadioButton("备服务器")
    win.radio_whews_ep_auto.setToolTip(
        f"优先 {WHEWS_HOST_PRIMARY}；连续失败后切到 {WHEWS_HOST_BACKUP}"
    )
    win.radio_whews_ep_primary.setToolTip(WHEWS_HOST_PRIMARY)
    win.radio_whews_ep_backup.setToolTip(WHEWS_HOST_BACKUP)
    for i, rb in enumerate(
        (win.radio_whews_ep_auto, win.radio_whews_ep_primary, win.radio_whews_ep_backup)
    ):
        _set_widget_style(rb, STYLE_CHECKBOX_SOURCE)
        win.whews_endpoint_group.addButton(rb, i)
        host_row.addWidget(rb)
        rb.toggled.connect(lambda *_: win._mark_settings_dirty())
    host_row.addStretch()
    wh_layout.addLayout(host_row)
    cur_ep = normalize_whews_endpoint_mode(
        getattr(win.config.ws_config, "whews_endpoint_mode", WHEWS_ENDPOINT_MODE_AUTO)
    )
    if cur_ep == WHEWS_ENDPOINT_MODE_PRIMARY:
        win.radio_whews_ep_primary.setChecked(True)
    elif cur_ep == WHEWS_ENDPOINT_MODE_BACKUP:
        win.radio_whews_ep_backup.setChecked(True)
    else:
        win.radio_whews_ep_auto.setChecked(True)

    win.whews_cea_auth_status_label = QLabel("")
    win.whews_cea_auth_status_label.setVisible(False)

    def _wh_cb(cfg_name: str, text: str, default: bool = True) -> QCheckBox:
        """创建 Whews 子源复选框行。"""
        cb = QCheckBox(text)
        cb.setChecked(getattr(win.config.message_config, cfg_name, default))
        _set_widget_style(cb, STYLE_CHECKBOX_SOURCE)
        status_label = QLabel("未解析")
        _set_widget_style(status_label, STYLE_STATUS_NEUTRAL)
        status_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        status_label.setToolTip("解析状态：本会话已收到该源数据 / 尚未收到")
        win.source_parse_labels[cfg_name] = status_label
        win.source_status_texts[cfg_name] = ("已解析", "未解析", "解析状态：本会话已收到该源数据 / 尚未收到")
        row = QHBoxLayout()
        row.addWidget(cb)
        row.addStretch()
        row.addWidget(status_label)
        wh_layout.addLayout(row)
        return cb

    win.whews_parse_jma_eew_cb = _wh_cb("whews_parse_jma_eew", "日本气象厅地震预警")
    win.whews_parse_jma_cb = _wh_cb("whews_parse_jma", "日本气象厅地震情报")
    win.whews_parse_jma_volcano_cb = _wh_cb("whews_parse_jma_volcano", "日本气象厅火山情报")
    win.whews_parse_cwa_eew_cb = _wh_cb("whews_parse_cwa_eew", "台湾气象署地震预警")
    win.whews_parse_sa_eew_cb = _wh_cb("whews_parse_sa_eew", "美国 ShakeAlert 地震预警")
    win.whews_parse_kma_eew_cb = _wh_cb("whews_parse_kma_eew", "韩国气象厅地震预警")
    win.whews_parse_early_est_cb = _wh_cb("whews_parse_early_est", "Early-est 预警")
    win.whews_parse_cea_cb = _wh_cb("whews_parse_cea", "中国地震预警网（CEA）")
    win.whews_parse_cea_pr_cb = _wh_cb("whews_parse_cea_pr", "中国地震预警省网（CEA-PR）")
    win.whews_parse_weatheralarm_cb = _wh_cb(
        "whews_parse_weatheralarm", "中国气象局气象预警", default=False
    )
    win.whews_parse_tsunami_cb = _wh_cb("whews_parse_tsunami", "自然资源部海啸预警中心")
    win.whews_parse_ntwc_cb = _wh_cb("whews_parse_ntwc", "美国国家海啸预警中心 (NTWC)")
    win.whews_parse_ptwc_cb = _wh_cb("whews_parse_ptwc", "太平洋海啸预警中心 (PTWC)")
    win.whews_parse_incois_cb = _wh_cb("whews_parse_incois", "印度海啸早期预警中心 (INCOIS)")
    win.whews_parse_jma_tsunami_cb = _wh_cb("whews_parse_jma_tsunami", "日本气象厅海啸预警")
    win.whews_parse_cwa_tsunami_cb = _wh_cb("whews_parse_cwa_tsunami", "台湾气象署海啸信息")
    win.whews_parse_cenc_cb = _wh_cb("whews_parse_cenc", "中国地震台网中心")
    win.whews_parse_cwa_cb = _wh_cb("whews_parse_cwa", "台湾气象署速报")
    win.whews_parse_hko_cb = _wh_cb("whews_parse_hko", "香港天文台速报")
    win.whews_parse_usgs_cb = _wh_cb("whews_parse_usgs", "美国地质调查局速报")

    win.whews_parse_emsc_cb = _wh_cb("whews_parse_emsc", "欧洲地中海地震中心速报")
    win.whews_parse_bcsf_cb = _wh_cb("whews_parse_bcsf", "法国中央地震研究所速报")
    win.whews_parse_gfz_cb = _wh_cb("whews_parse_gfz", "德国地学研究中心速报")
    win.whews_parse_usp_cb = _wh_cb("whews_parse_usp", "巴西圣保罗大学速报")
    win.whews_parse_kma_cb = _wh_cb("whews_parse_kma", "韩国气象厅速报")
    win.whews_parse_bmkg_cb = _wh_cb("whews_parse_bmkg", "BMKG 印尼地震速报")
    win.whews_parse_geonet_cb = _wh_cb("whews_parse_geonet", "GeoNet 新西兰地震速报")
    win.whews_parse_tmd_cb = _wh_cb("whews_parse_tmd", "泰国地震局速报")
    win.whews_parse_ingv_cb = _wh_cb("whews_parse_ingv", "INGV 意大利地震速报")
    win.whews_parse_mmd_cb = _wh_cb("whews_parse_mmd", "马来西亚气象局速报")
    win.whews_parse_phivolcs_cb = _wh_cb("whews_parse_phivolcs", "菲律宾火山地震研究所速报")
    win.whews_parse_ga_cb = _wh_cb("whews_parse_ga", "澳大利亚地球科学局速报")
    win.whews_parse_gsras_cb = _wh_cb("whews_parse_gsras", "希腊地震研究与监测中心速报")
    win.whews_parse_ipma_cb = _wh_cb("whews_parse_ipma", "葡萄牙海洋与大气研究所速报")
    win.whews_parse_afad_cb = _wh_cb("whews_parse_afad", "土耳其灾害和应急管理总局速报")
    win.whews_parse_noa_cb = _wh_cb("whews_parse_noa", "挪威地震阵列速报")
    win.whews_parse_nepal_cb = _wh_cb("whews_parse_nepal", "尼泊尔地震局速报")
    win.whews_parse_cmt_usgs_cb = _wh_cb("whews_parse_cmt_usgs", "USGS 矩心矩张量解")
    win.whews_parse_cmt_emsc_cb = _wh_cb("whews_parse_cmt_emsc", "EMSC 矩心矩张量解")
    win.whews_parse_cmt_cenc_cb = _wh_cb("whews_parse_cmt_cenc", "中国地震台网中心矩心矩张量解")
    win.whews_parse_cmt_ingv_cb = _wh_cb("whews_parse_cmt_ingv", "INGV 矩心矩张量解")
    win.whews_parse_cenc_int_cb = _wh_cb(
        "whews_parse_cenc_int", "CENC 烈度速报"
    )
    win.whews_parse_cmt_gfz_cb = _wh_cb(
        "whews_parse_cmt_gfz", "CMT GFZ 矩张量"
    )
    win.whews_parse_funvisis_cb = _wh_cb(
        "whews_parse_funvisis", "FUNVISIS 速报"
    )
    win.whews_parse_cheji_cb = _wh_cb(
        "whews_parse_cheji", "自然资源部灾害风险预警"
    )
    win.whews_parse_nea_cb = _wh_cb(
        "whews_parse_nea", "新加坡 NEA"
    )
    win.whews_parse_beijing_cb = _wh_cb("whews_parse_beijing", "北京地震局速报")
    win.whews_parse_yunnan_cb = _wh_cb("whews_parse_yunnan", "云南地震局速报")
    win.whews_parse_ningxia_cb = _wh_cb("whews_parse_ningxia", "宁夏地震局速报")
    win.whews_parse_fujian_cb = _wh_cb("whews_parse_fujian", "福建地震局速报")

    wh_panel_layout.addWidget(group_whews)
    scroll_layout.addWidget(win.ds_panel_whews)
    win._yield_to_main_loop()

    # ---------- Jian Project 面板 ----------
    win.ds_panel_jian = QWidget()
    apply_light_palette(win.ds_panel_jian, COLOR_PAGE_BG, COLOR_TEXT)
    win.ds_panel_jian.setAttribute(Qt.WA_StyledBackground, True)
    _set_widget_style(win.ds_panel_jian, f"background-color: {COLOR_PAGE_BG};")
    jp_panel_layout = QVBoxLayout(win.ds_panel_jian)
    jp_panel_layout.setContentsMargins(0, 0, 0, 0)
    jp_panel_layout.setSpacing(SPACING_BLOCK)

    group_jian_main = QGroupBox("Jian Project")
    _prep_groupbox(group_jian_main)
    gj_main_layout = QVBoxLayout(group_jian_main)
    gj_main_layout.setContentsMargins(*GROUP_MARGINS)
    gj_main_layout.setSpacing(GROUP_SPACING)
    jian_apply_hint = QLabel(
        '需登录后使用。请在 '
        '<a href="https://auth.sismotide.top/" style="color: #3B82F6;">auth.sismotide.top</a>'
        ' 用邮箱申请密钥，粘贴下方并点「连接」。'
        ' 说明：<a href="https://api.sismotide.top/api/#auth" style="color: #3B82F6;">连接鉴权</a>'
    )
    jian_apply_hint.setOpenExternalLinks(True)
    _set_widget_style(jian_apply_hint, STYLE_HINT)
    jian_apply_hint.setWordWrap(True)
    gj_main_layout.addWidget(jian_apply_hint)

    jian_token_label = QLabel("登录密钥：")
    _set_widget_style(jian_token_label, STYLE_LABEL)
    gj_main_layout.addWidget(jian_token_label)
    jian_token_row = QHBoxLayout()
    jian_token_row.setSpacing(8)
    win.jian_login_token_entry = QLineEdit()
    win.jian_login_token_entry.setPlaceholderText("粘贴邮件中的登录密钥后点连接")
    win.jian_login_token_entry.setEchoMode(QLineEdit.Password)
    # 已保存长期 Token 时输入框留空，避免误把用过的 lk_ 再提交
    _saved_rt = (getattr(win.config.ws_config, "jian_refresh_token", "") or "").strip()
    _saved_lk = (getattr(win.config.ws_config, "jian_login_token", "") or "").strip()
    win.jian_login_token_entry.setText("" if _saved_rt else _saved_lk)
    _set_widget_style(win.jian_login_token_entry, STYLE_LINEEDIT)
    win.jian_login_token_entry.setToolTip(
        "粘贴邮件中的登录密钥，点「连接」后即可长期使用"
    )
    win.jian_login_token_entry.textChanged.connect(
        lambda *_: win._mark_settings_dirty()
    )
    jian_token_row.addWidget(win.jian_login_token_entry, 1)
    win.jian_auth_btn = QPushButton("连接")
    _set_widget_style(win.jian_auth_btn, STYLE_SECONDARY_BTN)
    win.jian_auth_btn.setToolTip("用登录密钥完成连接；已保存时可点此验证")
    win.jian_auth_btn.clicked.connect(win._on_jian_auth_test_clicked)
    jian_token_row.addWidget(win.jian_auth_btn)
    win.jian_clear_token_btn = QPushButton("清除")
    _set_widget_style(win.jian_clear_token_btn, STYLE_SECONDARY_BTN)
    win.jian_clear_token_btn.setToolTip("清除本地登录信息，需重新连接")
    win.jian_clear_token_btn.clicked.connect(win._on_jian_clear_tokens_clicked)
    jian_token_row.addWidget(win.jian_clear_token_btn)
    gj_main_layout.addLayout(jian_token_row)
    win.jian_auth_status_label = QLabel("请输入登录密钥")
    _set_widget_style(win.jian_auth_status_label, STYLE_HINT)
    win.jian_auth_status_label.setWordWrap(True)
    gj_main_layout.addWidget(win.jian_auth_status_label)
    win._refresh_jian_auth_status_label(force=True)

    ep_label = QLabel("服务器选择：")
    _set_widget_style(ep_label, STYLE_LABEL)
    gj_main_layout.addWidget(ep_label)
    ep_row = QHBoxLayout()
    win.jian_endpoint_group = QButtonGroup(win)
    win.radio_jian_ep_auto = QRadioButton("自动切换")
    win.radio_jian_ep_primary = QRadioButton("主服务器")
    win.radio_jian_ep_backup = QRadioButton("备服务器")
    win.radio_jian_ep_auto.setToolTip(
        f"优先 {JIAN_API_HOST_PRIMARY}；连续失败后切到 {JIAN_API_HOST_BACKUP}"
    )
    win.radio_jian_ep_primary.setToolTip(JIAN_API_HOST_PRIMARY)
    win.radio_jian_ep_backup.setToolTip(JIAN_API_HOST_BACKUP)
    for i, rb in enumerate(
        (win.radio_jian_ep_auto, win.radio_jian_ep_primary, win.radio_jian_ep_backup)
    ):
        _set_widget_style(rb, STYLE_CHECKBOX_SOURCE)
        win.jian_endpoint_group.addButton(rb, i)
        ep_row.addWidget(rb)
        rb.toggled.connect(lambda *_: win._mark_settings_dirty())
    ep_row.addStretch()
    gj_main_layout.addLayout(ep_row)
    cur_ep = normalize_jian_endpoint_mode(
        getattr(win.config.ws_config, "jian_endpoint_mode", JIAN_ENDPOINT_MODE_AUTO)
    )
    if cur_ep == JIAN_ENDPOINT_MODE_PRIMARY:
        win.radio_jian_ep_primary.setChecked(True)
    elif cur_ep == JIAN_ENDPOINT_MODE_BACKUP:
        win.radio_jian_ep_backup.setChecked(True)
    else:
        win.radio_jian_ep_auto.setChecked(True)

    def _jian_cb(cfg_name: str, text: str) -> QCheckBox:
        cb = QCheckBox(text)
        cb.setChecked(getattr(win.config.message_config, cfg_name, True))
        _set_widget_style(cb, STYLE_CHECKBOX_SOURCE)
        status_label = QLabel("未解析")
        _set_widget_style(status_label, STYLE_STATUS_NEUTRAL)
        status_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        status_label.setToolTip("解析状态：本会话已解析到该源数据 / 尚未解析")
        win.source_parse_labels[cfg_name] = status_label
        win.source_status_texts[cfg_name] = ("已解析", "未解析", "解析状态：本会话已解析到该源数据 / 尚未解析")
        row = QHBoxLayout()
        row.addWidget(cb)
        row.addStretch()
        row.addWidget(status_label)
        gj_main_layout.addLayout(row)
        return cb

    for short, label in jian_sources:
        flag = JIAN_SHORT_TO_PARSE_FLAG.get(short)
        if not flag:
            continue
        setattr(win, f"{flag}_cb", _jian_cb(flag, label))
    jp_panel_layout.addWidget(group_jian_main)
    scroll_layout.addWidget(win.ds_panel_jian)
    win._yield_to_main_loop()

    # ---------- CAPQHT 面板 ----------
    win.ds_panel_capqht = QWidget()
    apply_light_palette(win.ds_panel_capqht, COLOR_PAGE_BG, COLOR_TEXT)
    win.ds_panel_capqht.setAttribute(Qt.WA_StyledBackground, True)
    _set_widget_style(win.ds_panel_capqht, f"background-color: {COLOR_PAGE_BG};")
    cq_panel_layout = QVBoxLayout(win.ds_panel_capqht)
    cq_panel_layout.setContentsMargins(0, 0, 0, 0)
    cq_panel_layout.setSpacing(SPACING_BLOCK)

    group_capqht = QGroupBox("CAPQHT")
    _prep_groupbox(group_capqht)
    cq_layout = QVBoxLayout(group_capqht)
    cq_layout.setContentsMargins(*GROUP_MARGINS)
    cq_layout.setSpacing(GROUP_SPACING)
    cq_hint = QLabel("公开接入，无需登录；保存后连接，下方勾选各情报源。")
    _set_widget_style(cq_hint, STYLE_HINT)
    cq_hint.setWordWrap(True)
    cq_layout.addWidget(cq_hint)

    def _capqht_cb(cfg_name: str, text_label: str) -> QCheckBox:
        cb = QCheckBox(text_label)
        cb.setChecked(getattr(win.config.message_config, cfg_name, True))
        _set_widget_style(cb, STYLE_CHECKBOX_SOURCE)
        status_label = QLabel("未解析")
        _set_widget_style(status_label, STYLE_STATUS_NEUTRAL)
        status_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        status_label.setToolTip("解析状态：本会话已解析到该源数据 / 尚未解析")
        win.source_parse_labels[cfg_name] = status_label
        win.source_status_texts[cfg_name] = (
            "已解析",
            "未解析",
            "解析状态：本会话已解析到该源数据 / 尚未解析",
        )
        row = QHBoxLayout()
        row.addWidget(cb)
        row.addStretch()
        row.addWidget(status_label)
        cq_layout.addLayout(row)
        return cb

    for short, label in CAPQHT_SUB_SOURCE_SPECS:
        flag = CAPQHT_SHORT_TO_PARSE_FLAG.get(short)
        if not flag:
            continue
        setattr(win, f"{flag}_cb", _capqht_cb(flag, label))
    cq_panel_layout.addWidget(group_capqht)
    scroll_layout.addWidget(win.ds_panel_capqht)
    win._yield_to_main_loop()

    # ---------- EQSC 面板 ----------
    win.ds_panel_eqsc = QWidget()
    apply_light_palette(win.ds_panel_eqsc, COLOR_PAGE_BG, COLOR_TEXT)
    win.ds_panel_eqsc.setAttribute(Qt.WA_StyledBackground, True)
    _set_widget_style(win.ds_panel_eqsc, f"background-color: {COLOR_PAGE_BG};")
    eq_panel_layout = QVBoxLayout(win.ds_panel_eqsc)
    eq_panel_layout.setContentsMargins(0, 0, 0, 0)
    eq_panel_layout.setSpacing(SPACING_BLOCK)

    group_eqsc = QGroupBox("EQSC")
    _prep_groupbox(group_eqsc)
    ge_layout = QVBoxLayout(group_eqsc)
    ge_layout.setContentsMargins(*GROUP_MARGINS)
    ge_layout.setSpacing(GROUP_SPACING)
    eqsc_hint = QLabel(
        '临时密钥请在 '
        '<a href="https://equake.top/auth" style="color: #3B82F6;">equake.top/auth</a>'
        ' 申请（约 5 分钟、仅一次有效），粘贴下方并点「连接」换取长期 Token；'
        '保存后连接，下方勾选各情报源。'
    )
    eqsc_hint.setOpenExternalLinks(True)
    _set_widget_style(eqsc_hint, STYLE_HINT)
    eqsc_hint.setWordWrap(True)
    ge_layout.addWidget(eqsc_hint)

    eqsc_token_label = QLabel("临时密钥：")
    _set_widget_style(eqsc_token_label, STYLE_LABEL)
    ge_layout.addWidget(eqsc_token_label)
    eqsc_token_row = QHBoxLayout()
    eqsc_token_row.setSpacing(8)
    win.eqsc_login_token_entry = QLineEdit()
    win.eqsc_login_token_entry.setPlaceholderText("粘贴邮件中的临时密钥后点连接")
    win.eqsc_login_token_entry.setEchoMode(QLineEdit.Password)
    # 已保存长期 Token 时输入框留空，避免误把用过的临时密钥再提交
    _eqsc_rt = (getattr(win.config.ws_config, "eqsc_refresh_token", "") or "").strip()
    _eqsc_lk = (getattr(win.config.ws_config, "eqsc_login_token", "") or "").strip()
    win.eqsc_login_token_entry.setText("" if _eqsc_rt else _eqsc_lk)
    _set_widget_style(win.eqsc_login_token_entry, STYLE_LINEEDIT)
    win.eqsc_login_token_entry.setToolTip(
        "粘贴 equake.top/auth 邮件临时密钥，点「连接」后软件会换取并保存长期 Token（约 180 天）。"
    )
    win.eqsc_login_token_entry.textChanged.connect(
        lambda _text: win._refresh_eqsc_auth_status_label(force=True)
    )
    eqsc_token_row.addWidget(win.eqsc_login_token_entry, 1)
    win.eqsc_auth_btn = QPushButton("连接")
    _set_widget_style(win.eqsc_auth_btn, STYLE_SECONDARY_BTN)
    win.eqsc_auth_btn.setToolTip("用临时密钥换取长期 Token；已保存时可点此验证")
    win.eqsc_auth_btn.clicked.connect(win._on_eqsc_auth_test_clicked)
    eqsc_token_row.addWidget(win.eqsc_auth_btn)
    win.eqsc_clear_token_btn = QPushButton("清除")
    _set_widget_style(win.eqsc_clear_token_btn, STYLE_SECONDARY_BTN)
    win.eqsc_clear_token_btn.setToolTip("清除本地长期 Token，需重新用临时密钥换票")
    win.eqsc_clear_token_btn.clicked.connect(win._on_eqsc_clear_tokens_clicked)
    eqsc_token_row.addWidget(win.eqsc_clear_token_btn)
    ge_layout.addLayout(eqsc_token_row)
    win.eqsc_auth_status_label = QLabel("请输入临时密钥")
    _set_widget_style(win.eqsc_auth_status_label, STYLE_HINT)
    win.eqsc_auth_status_label.setWordWrap(True)
    ge_layout.addWidget(win.eqsc_auth_status_label)
    win._refresh_eqsc_auth_status_label(force=True)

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
        st.setToolTip(
            "解析状态：本会话已解析到该源数据（含 initial；过期未上屏也算） / 尚未解析"
        )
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
    eq_panel_layout.addWidget(group_eqsc)
    scroll_layout.addWidget(win.ds_panel_eqsc)
    win._yield_to_main_loop()


