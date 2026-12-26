#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""高级设置标签页（地名修正 / 闪烁 / 日志 / 自定义源）。"""
from __future__ import annotations

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton,
    QCheckBox, QRadioButton, QButtonGroup, QGroupBox, QLineEdit, QSpinBox,
    QDoubleSpinBox, QPlainTextEdit, QShortcut, QSizePolicy, QStyle, QColorDialog,
    QDialog,
)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor, QKeySequence

from utils.logger import get_logger
from gui.qt_light_theme import show_info, show_warning, show_critical

logger = get_logger()


def _ui():
    from gui.settings import window as w
    return w


def build(win) -> None:
    """创建高级设置标签页（地名修正、日志、自定义数据源）"""
    w = _ui()
    _FittingScrollArea = w._FittingScrollArea
    _prepare_scroll_body = w._prepare_scroll_body
    _prep_groupbox = w._prep_groupbox
    _set_widget_style = w._set_widget_style
    COLOR_PAGE_BG = w.COLOR_PAGE_BG
    COLOR_TEXT = w.COLOR_TEXT
    COLOR_BORDER = w.COLOR_BORDER
    MARGIN_TAB = w.MARGIN_TAB
    SPACING_TAB = w.SPACING_TAB
    GROUP_MARGINS = w.GROUP_MARGINS
    GROUP_SPACING = w.GROUP_SPACING
    STYLE_HINT = w.STYLE_HINT
    STYLE_LABEL = w.STYLE_LABEL
    STYLE_RADIO = w.STYLE_RADIO
    STYLE_LINEEDIT = w.STYLE_LINEEDIT
    STYLE_CHECKBOX = w.STYLE_CHECKBOX
    STYLE_CHECKBOX_LOG = w.STYLE_CHECKBOX_LOG
    STYLE_CHECKBOX_SMALL = w.STYLE_CHECKBOX_SMALL
    STYLE_CARD_SUBHEAD = w.STYLE_CARD_SUBHEAD
    STYLE_SPINBOX = w.STYLE_SPINBOX
    STYLE_SAVE_BTN = w.STYLE_SAVE_BTN
    STYLE_SECONDARY_BTN = w.STYLE_SECONDARY_BTN
    STYLE_SELECT_ALL_BTN = w.STYLE_SELECT_ALL_BTN
    STYLE_PLAINTEXT = w.STYLE_PLAINTEXT
    from gui.qt_light_theme import apply_light_palette

    scroll_area = _FittingScrollArea()
    scrollable_widget = QWidget()
    _prepare_scroll_body(scrollable_widget)
    main_layout = QVBoxLayout(scrollable_widget)
    main_layout.setContentsMargins(MARGIN_TAB, MARGIN_TAB, MARGIN_TAB, MARGIN_TAB)
    main_layout.setSpacing(SPACING_TAB)
    
    # ---------- 1. 地名处理方式（二选一） ----------
    group_place = QGroupBox("地名处理方式")
    _prep_groupbox(group_place)
    place_layout = QVBoxLayout(group_place)
    place_layout.setContentsMargins(*GROUP_MARGINS)
    place_layout.setSpacing(GROUP_SPACING)

    mode_hint = QLabel("二选一。")
    _set_widget_style(mode_hint, STYLE_HINT)
    mode_hint.setWordWrap(True)
    place_layout.addWidget(mode_hint)

    place_mode_group = QButtonGroup(scrollable_widget)

    fix_radio = QRadioButton("地名修正")
    _set_widget_style(fix_radio, STYLE_RADIO)
    place_mode_group.addButton(fix_radio, 0)
    place_layout.addWidget(fix_radio)
    fix_info = QLabel("按经纬度修正国外地名。")
    _set_widget_style(fix_info, STYLE_HINT + " padding-left: 22px;")
    fix_info.setWordWrap(True)
    place_layout.addWidget(fix_info)

    baidu_radio = QRadioButton("百度翻译")
    _set_widget_style(baidu_radio, STYLE_RADIO)
    place_mode_group.addButton(baidu_radio, 1)
    place_layout.addWidget(baidu_radio)
    baidu_info = QLabel("将非中文地名译为中文，需 API 密钥。")
    _set_widget_style(baidu_info, STYLE_HINT + " padding-left: 22px;")
    baidu_info.setWordWrap(True)
    place_layout.addWidget(baidu_info)

    tc = win.config.translation_config
    if getattr(tc, "enabled", False):
        baidu_radio.setChecked(True)
    else:
        fix_radio.setChecked(True)

    baidu_app_id_label = QLabel("百度翻译 AppID：")
    _set_widget_style(baidu_app_id_label, STYLE_LABEL)
    place_layout.addWidget(baidu_app_id_label)
    baidu_app_id_entry = QLineEdit()
    baidu_app_id_entry.setPlaceholderText("在百度翻译开放平台申请")
    baidu_app_id_entry.setText(getattr(tc, "baidu_app_id", "") or "")
    _set_widget_style(baidu_app_id_entry, STYLE_LINEEDIT)
    place_layout.addWidget(baidu_app_id_entry)
    baidu_secret_label = QLabel("百度翻译密钥：")
    _set_widget_style(baidu_secret_label, STYLE_LABEL)
    place_layout.addWidget(baidu_secret_label)
    baidu_secret_entry = QLineEdit()
    baidu_secret_entry.setPlaceholderText("与 AppID 对应的密钥")
    baidu_secret_entry.setEchoMode(QLineEdit.Password)
    baidu_secret_entry.setText(getattr(tc, "baidu_secret", "") or "")
    _set_widget_style(baidu_secret_entry, STYLE_LINEEDIT)
    place_layout.addWidget(baidu_secret_entry)

    link_label = QLabel(
        '获取 API 密钥：<a href="https://fanyi-api.baidu.com/" style="color: #3B82F6;">百度翻译开放平台</a>'
    )
    link_label.setOpenExternalLinks(True)
    _set_widget_style(link_label, STYLE_HINT + " padding-left: 22px;")
    place_layout.addWidget(link_label)

    def _update_baidu_api_visible():
        """切换翻译引擎时显示/隐藏百度 API 密钥输入区。"""
        use_baidu = baidu_radio.isChecked()
        baidu_app_id_label.setVisible(use_baidu)
        baidu_app_id_entry.setVisible(use_baidu)
        baidu_secret_label.setVisible(use_baidu)
        baidu_secret_entry.setVisible(use_baidu)
        link_label.setVisible(use_baidu)

    fix_radio.toggled.connect(lambda _: _update_baidu_api_visible())
    baidu_radio.toggled.connect(lambda _: _update_baidu_api_visible())
    _update_baidu_api_visible()
    main_layout.addWidget(group_place)

    # ---------- 2. 预警闪烁与有感提示（卡片布局，与「外观/显示」QGroupBox 风格一致） ----------
    ac = win.config.alert_config
    group_alert = QGroupBox("预警闪烁与有感提示")
    _prep_groupbox(group_alert)
    alert_outer = QVBoxLayout(group_alert)
    alert_outer.setContentsMargins(*GROUP_MARGINS)
    alert_outer.setSpacing(GROUP_SPACING)

    alert_enable_cb = QCheckBox("启用预警闪烁与有感提示")
    alert_enable_cb.setChecked(bool(getattr(ac, 'enabled', False)))
    _set_widget_style(alert_enable_cb, STYLE_CHECKBOX)
    alert_enable_cb.setToolTip(
        "收到地震预警且满足最低震级与烈度条件时，先展示带安全提示的预警全文（提示期），"
        "再切回纯预警条文；日台类源不拼接提示、不进入本序列。"
        "有感/强有感阈值：烈度小于 5 与大于等于 6（5≤烈度<6 不拼接提示）。"
    )

    _alert_enable_revert = {'active': False}

    def _on_alert_enable_toggled(on: bool) -> None:
        """首次勾选「启用预警闪烁」时弹出风险提示，取消则撤回勾选。"""
        # 每次由未勾选变为勾选都弹窗（含点「取消」后再勾选）；程序化撤回勾选时跳过。
        if _alert_enable_revert['active']:
            return
        if not on:
            return
        dlg = QDialog(win)
        dlg.setWindowTitle("功能风险提示")
        dlg.setModal(True)
        dlg.setMinimumWidth(460)
        dlg.setMaximumWidth(520)
        apply_light_palette(dlg, "#FFFFFF")
        _set_widget_style(dlg, light_dialog_stylesheet("#FFFFFF"))
        root = QVBoxLayout(dlg)
        root.setContentsMargins(24, 22, 24, 22)
        root.setSpacing(20)

        top = QHBoxLayout()
        top.setSpacing(18)
        icon_lbl = QLabel()
        ico = dlg.style().standardIcon(QStyle.SP_MessageBoxWarning)
        pm = ico.pixmap(48, 48)
        if not pm.isNull():
            icon_lbl.setPixmap(pm)
        icon_lbl.setFixedWidth(52)
        icon_lbl.setAlignment(Qt.AlignTop | Qt.AlignHCenter)
        top.addWidget(icon_lbl, 0, Qt.AlignTop)

        text_col = QVBoxLayout()
        text_col.setSpacing(10)
        text_col.setContentsMargins(0, 2, 0, 0)

        sub = QLabel("在开启本功能前，请阅读以下说明。")
        sub.setWordWrap(True)
        _set_widget_style(sub, STYLE_HINT)
        body = QLabel()
        body.setTextFormat(Qt.RichText)
        body.setWordWrap(True)
        body.setOpenExternalLinks(False)
        body.setText(
            '<p style="margin: 0; line-height: 1.7;">'
            f'<span style="font-size: 14px; color: {COLOR_TEXT};">'
            "启用后，满足震级与烈度条件的地震预警将先展示带安全提示的全文，"
            "滚动完成后切回纯预警条文；日台类数据源不进入本序列。"
            "</span></p>"
        )
        text_col.addWidget(sub)
        text_col.addWidget(body)
        top.addLayout(text_col, 1)
        root.addLayout(top)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(12)
        btn_row.setContentsMargins(0, 8, 0, 0)
        btn_row.addStretch(1)
        ok_btn = QPushButton("我已知晓并继续开启")
        cancel_btn = QPushButton("取消")
        ok_btn.setMinimumHeight(40)
        cancel_btn.setMinimumHeight(40)
        ok_btn.setMinimumWidth(200)
        cancel_btn.setMinimumWidth(96)
        ok_btn.setCursor(Qt.PointingHandCursor)
        cancel_btn.setCursor(Qt.PointingHandCursor)
        _set_widget_style(ok_btn, STYLE_SAVE_BTN)
        _set_widget_style(cancel_btn, STYLE_SECONDARY_BTN)
        btn_row.addWidget(ok_btn)
        btn_row.addWidget(cancel_btn)
        root.addLayout(btn_row)

        cancel_btn.setDefault(True)
        cancel_btn.setAutoDefault(True)
        ok_btn.setAutoDefault(False)
        ok_btn.clicked.connect(dlg.accept)
        cancel_btn.clicked.connect(dlg.reject)
        esc = QShortcut(QKeySequence(Qt.Key_Escape), dlg)
        esc.activated.connect(dlg.reject)

        if dlg.exec_() != QDialog.Accepted:
            _alert_enable_revert['active'] = True
            try:
                alert_enable_cb.blockSignals(True)
                alert_enable_cb.setChecked(False)
                alert_enable_cb.blockSignals(False)
            finally:
                _alert_enable_revert['active'] = False

    alert_enable_cb.toggled.connect(_on_alert_enable_toggled)
    alert_outer.addWidget(alert_enable_cb)

    def _subhead(text: str) -> QLabel:
        """创建告警设置卡片内的小节标题标签。"""
        h = QLabel(text)
        _set_widget_style(h, STYLE_CARD_SUBHEAD)
        return h

    _al_w = 108  # 单列纵向：标签列略宽以免截断

    def _v_field_grid() -> QGridLayout:
        """创建告警设置区单列纵向表单网格。"""
        g = QGridLayout()
        g.setContentsMargins(0, 0, 0, 0)
        g.setHorizontalSpacing(8)
        g.setVerticalSpacing(5)
        g.setColumnStretch(2, 1)
        return g

    def _v_add_row(g: QGridLayout, row: int, lbl: QLabel, w: QWidget) -> None:
        """向纵向表单网格添加一行标签与控件。"""
        lbl.setMinimumWidth(_al_w)
        g.addWidget(lbl, row, 0, Qt.AlignLeft | Qt.AlignVCenter)
        g.addWidget(w, row, 1, Qt.AlignLeft)

    # —— 触发条件（单列纵向，避免超出窗口宽度） ——
    alert_outer.addWidget(_subhead("触发条件"))
    grid_trigger = _v_field_grid()

    min_mag_label = QLabel("最低震级")
    _set_widget_style(min_mag_label, STYLE_LABEL)
    min_mag_label.setToolTip("低于该震级的预警不进入告警序列。")
    min_mag_spin = QDoubleSpinBox()
    min_mag_spin.setRange(0.0, 10.0)
    min_mag_spin.setDecimals(1)
    min_mag_spin.setSingleStep(0.1)
    min_mag_spin.setValue(float(getattr(ac, 'min_magnitude', 3.0)))
    min_mag_spin.setSuffix(" M")
    min_mag_spin.setFixedWidth(100)
    _set_widget_style(min_mag_spin, STYLE_SPINBOX)
    _v_add_row(grid_trigger, 0, min_mag_label, min_mag_spin)

    alert_outer.addLayout(grid_trigger)

    # —— 闪烁与颜色 ——
    alert_outer.addWidget(_subhead("闪烁与颜色"))
    grid_flash = _v_field_grid()

    hint_dur_label = QLabel("提示时长随预警有效期；滚完一周可提前结束。")
    hint_dur_label.setWordWrap(True)
    _set_widget_style(hint_dur_label, STYLE_HINT)
    grid_flash.addWidget(hint_dur_label, 0, 0, 1, 2)

    int_label = QLabel("闪烁间隔")
    _set_widget_style(int_label, STYLE_LABEL)
    flash_interval_spin = QSpinBox()
    flash_interval_spin.setRange(50, 2000)
    flash_interval_spin.setSingleStep(50)
    flash_interval_spin.setValue(int(getattr(ac, 'flash_interval_ms', 400)))
    flash_interval_spin.setSuffix(" 毫秒")
    flash_interval_spin.setFixedWidth(120)
    _set_widget_style(flash_interval_spin, STYLE_SPINBOX)
    _v_add_row(grid_flash, 1, int_label, flash_interval_spin)

    color_label = QLabel("告警色")
    _set_widget_style(color_label, STYLE_LABEL)
    color_label.setToolTip("点击选择左侧标识闪烁颜色。")
    flash_color_btn = QPushButton(getattr(ac, 'flash_color', '#FF0000'))
    flash_color_btn.setFixedWidth(140)
    flash_color_btn.setCursor(Qt.PointingHandCursor)
    _set_widget_style(flash_color_btn, 
        f"QPushButton {{ background-color: {getattr(ac, 'flash_color', '#FF0000')}; "
        f"color: white; padding: 6px 10px; border-radius: 8px; font-size: 13px; border: 1px solid #E5E2DC; }}"
    )

    def _on_pick_color():
        """打开颜色对话框并更新闪烁颜色按钮样式。"""
        cur = QColor(flash_color_btn.text() or '#FF0000')
        picked = QColorDialog.getColor(cur, win, "选择闪烁颜色")
        if picked.isValid():
            hex_color = picked.name(QColor.HexRgb).upper()
            flash_color_btn.setText(hex_color)
            _set_widget_style(flash_color_btn, 
                f"QPushButton {{ background-color: {hex_color}; "
                f"color: white; padding: 6px 10px; border-radius: 8px; font-size: 13px; border: 1px solid #E5E2DC; }}"
            )
    flash_color_btn.clicked.connect(_on_pick_color)
    _v_add_row(grid_flash, 2, color_label, flash_color_btn)

    alert_outer.addLayout(grid_flash)

    # —— 模拟 ——
    alert_outer.addWidget(_subhead("模拟"))
    sim_btn = QPushButton("模拟预警")
    _set_widget_style(sim_btn, STYLE_SELECT_ALL_BTN)
    sim_btn.setCursor(Qt.PointingHandCursor)
    sim_btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    sim_btn.clicked.connect(win._simulate_alert)
    alert_outer.addWidget(sim_btn)

    main_layout.addWidget(group_alert)

    # ---------- 3. 日志设置 ----------
    group_log = QGroupBox("日志设置")
    _prep_groupbox(group_log)
    log_layout = QVBoxLayout(group_log)
    log_layout.setContentsMargins(*GROUP_MARGINS)
    log_layout.setSpacing(GROUP_SPACING)
    output_file_checkbox = QCheckBox("输出日志到文件")
    output_file_checkbox.setChecked(win.config.log_config.output_to_file)
    _set_widget_style(output_file_checkbox, STYLE_CHECKBOX_LOG)
    log_layout.addWidget(output_file_checkbox)
    output_file_desc = QLabel("保存到日志文件")
    _set_widget_style(output_file_desc, STYLE_HINT + " padding-left: 22px;")
    output_file_desc.setWordWrap(True)
    log_layout.addWidget(output_file_desc)
    clear_log_checkbox = QCheckBox("每次程序启动前清空日志")
    clear_log_checkbox.setChecked(win.config.log_config.clear_log_on_startup)
    _set_widget_style(clear_log_checkbox, STYLE_CHECKBOX_LOG)
    log_layout.addWidget(clear_log_checkbox)
    clear_log_desc = QLabel("每次启动时清空日志")
    _set_widget_style(clear_log_desc, STYLE_HINT + " padding-left: 22px;")
    clear_log_desc.setWordWrap(True)
    log_layout.addWidget(clear_log_desc)
    split_date_checkbox = QCheckBox("按日期分割日志")
    split_date_checkbox.setChecked(win.config.log_config.split_by_date)
    _set_widget_style(split_date_checkbox, STYLE_CHECKBOX_LOG)
    log_layout.addWidget(split_date_checkbox)
    split_date_desc = QLabel("按日期分文件保存")
    _set_widget_style(split_date_desc, STYLE_HINT + " padding-left: 22px;")
    split_date_desc.setWordWrap(True)
    log_layout.addWidget(split_date_desc)
    log_size_layout = QHBoxLayout()
    log_size_label = QLabel("日志文件最大大小（MB）：")
    _set_widget_style(log_size_label, STYLE_LABEL)
    log_size_layout.addWidget(log_size_label)
    log_size_spinbox = QSpinBox()
    log_size_spinbox.setMinimum(1)
    log_size_spinbox.setMaximum(1000)
    log_size_spinbox.setValue(win.config.log_config.max_log_size)
    log_size_spinbox.setSuffix(" MB")
    _set_widget_style(log_size_spinbox, STYLE_SPINBOX)
    log_size_layout.addWidget(log_size_spinbox)
    log_size_layout.addStretch()
    log_layout.addLayout(log_size_layout)
    log_size_desc = QLabel("达到大小后自动备份")
    _set_widget_style(log_size_desc, STYLE_HINT)
    log_size_desc.setWordWrap(True)
    log_layout.addWidget(log_size_desc)
    main_layout.addWidget(group_log)
    
    # ---------- 4. 自定义数据源 ----------
    group_custom_src = QGroupBox("自定义数据源")
    _prep_groupbox(group_custom_src)
    custom_src_layout = QVBoxLayout(group_custom_src)
    custom_src_layout.setContentsMargins(*GROUP_MARGINS)
    custom_src_layout.setSpacing(GROUP_SPACING)
    custom_url_label = QLabel("自定义数据源 URL：")
    _set_widget_style(custom_url_label, STYLE_LABEL)
    custom_src_layout.addWidget(custom_url_label)
    custom_url_entry = QLineEdit()
    custom_url_entry.setPlaceholderText("输入 http/https/ws/wss URL，留空则关闭")
    custom_url_entry.setText(win.config.custom_data_source_url or "")
    _set_widget_style(custom_url_entry, STYLE_LINEEDIT)
    custom_src_layout.addWidget(custom_url_entry)
    custom_insecure_ssl_cb = QCheckBox("跳过 SSL 证书校验")
    custom_insecure_ssl_cb.setChecked(
        bool(getattr(win.config, 'custom_data_source_insecure_ssl', False))
    )
    _set_widget_style(custom_insecure_ssl_cb, STYLE_CHECKBOX_SMALL)
    custom_insecure_ssl_cb.setToolTip(
        "适用于自签名证书等场景；会降低 HTTPS 连接安全性，请仅在信任的数据源上开启。"
    )
    custom_src_layout.addWidget(custom_insecure_ssl_cb)
    custom_poll_layout = QHBoxLayout()
    custom_poll_label = QLabel("HTTP Get 间隔（秒）：")
    _set_widget_style(custom_poll_label, STYLE_LABEL)
    custom_poll_layout.addWidget(custom_poll_label)
    custom_http_poll_spinbox = QSpinBox()
    custom_http_poll_spinbox.setMinimum(1)
    custom_http_poll_spinbox.setMaximum(2147483647)
    custom_http_poll_spinbox.setSuffix(" 秒")
    custom_http_poll_spinbox.setValue(win.config.get_http_poll_interval("__custom_http__"))
    _set_widget_style(custom_http_poll_spinbox, STYLE_SPINBOX)
    custom_http_poll_spinbox.setToolTip("自定义 HTTP 数据源轮询间隔（仅 http/https 生效）")
    custom_poll_layout.addWidget(custom_http_poll_spinbox)
    custom_poll_layout.addStretch()
    custom_src_layout.addLayout(custom_poll_layout)
    win.custom_http_poll_spinbox = custom_http_poll_spinbox
    custom_source_status_label = QLabel("状态：—")
    _set_widget_style(custom_source_status_label, STYLE_HINT)
    custom_source_status_label.setObjectName("custom_source_status_label")
    win.custom_source_status_label = custom_source_status_label
    custom_src_layout.addWidget(custom_source_status_label)
    custom_hint = QLabel(
        "支持网页轮询或实时推送；按上方格式提供预警数据。过期预警会被忽略。留空则关闭。"
    )
    _set_widget_style(custom_hint, STYLE_HINT)
    custom_hint.setWordWrap(True)
    custom_src_layout.addWidget(custom_hint)
    format_label = QLabel("预警源数据格式示例（二选一）：")
    _set_widget_style(format_label, STYLE_LABEL + " margin-top: 4px;")
    custom_src_layout.addWidget(format_label)
    example_flat = (
        '格式一（平铺预警，推荐）：\n'
        '{\n'
        '  "eventID": "00ee54c1-a2d8-8e93-064e-1c9c3cca630a",\n'
        '  "placeName": "offshore Chiapas, Mexico",\n'
        '  "latitude": 14.267749,\n'
        '  "longitude": -93.034294,\n'
        '  "depth": 10,\n'
        '  "reportTime": "2026/08/24 03:39:36",\n'
        '  "shockTime": "2026/08/24 03:33:59",\n'
        '  "reportNum": 14,\n'
        '  "magnitude": "4.6050143",\n'
        '  "sourceName": "GlobalQuake地震预警"\n'
        '}'
    )
    example_flat_edit = QPlainTextEdit()
    example_flat_edit.setPlainText(example_flat)
    example_flat_edit.setReadOnly(True)
    example_flat_edit.setMaximumHeight(145)
    _set_widget_style(example_flat_edit, 
        f"QPlainTextEdit {{ font-family: Consolas,Monaco,monospace; font-size: 11px; "
        f"background: {COLOR_PAGE_BG}; border: 1px solid {COLOR_BORDER}; "
        f"border-radius: 8px; padding: 6px; color: {COLOR_TEXT}; }}"
    )
    custom_src_layout.addWidget(example_flat_edit)
    example_nested = (
        '格式二（嵌套 Data）：\n'
        '{\n'
        '  "Data": {\n'
        '    "id": "CWA_202601190730",\n'
        '    "updates": 4,\n'
        '    "shockTime": "2026-01-19 07:30:00",\n'
        '    "latitude": 23.33,\n'
        '    "longitude": 120.82,\n'
        '    "depth": 10.0,\n'
        '    "magnitude": 4.5,\n'
        '    "placeName": "高雄市桃源區"\n'
        '  }\n'
        '}'
    )
    example_nested_edit = QPlainTextEdit()
    example_nested_edit.setPlainText(example_nested)
    example_nested_edit.setReadOnly(True)
    example_nested_edit.setMaximumHeight(145)
    _set_widget_style(example_nested_edit, 
        f"QPlainTextEdit {{ font-family: Consolas,Monaco,monospace; font-size: 11px; "
        f"background: {COLOR_PAGE_BG}; border: 1px solid {COLOR_BORDER}; "
        f"border-radius: 8px; padding: 6px; color: {COLOR_TEXT}; }}"
    )
    custom_src_layout.addWidget(example_nested_edit)
    main_layout.addWidget(group_custom_src)
    
    main_layout.addStretch()
    
    # 保存按钮
    button_frame = QWidget()
    button_layout = QHBoxLayout(button_frame)
    button_layout.setContentsMargins(0, 10, 0, 0)
    button_layout.addStretch()
    save_btn = QPushButton("保存高级设置")
    save_btn.setMinimumWidth(120)
    save_btn.setMinimumHeight(35)
    _set_widget_style(save_btn, STYLE_SAVE_BTN)
    save_btn.clicked.connect(lambda: win._save_advanced_settings(
        fix_radio, baidu_radio, output_file_checkbox, clear_log_checkbox,
        split_date_checkbox, log_size_spinbox, custom_url_entry,
        baidu_app_id_entry, baidu_secret_entry
    ))
    button_layout.addWidget(save_btn)
    button_layout.addStretch()
    main_layout.addWidget(button_frame)
    
    win.advanced_vars = {
        'fix_radio': fix_radio,
        'baidu_radio': baidu_radio,
        'output_file_checkbox': output_file_checkbox,
        'clear_log_checkbox': clear_log_checkbox,
        'split_date_checkbox': split_date_checkbox,
        'log_size_spinbox': log_size_spinbox,
        'custom_url_entry': custom_url_entry,
        'custom_insecure_ssl_cb': custom_insecure_ssl_cb,
        'custom_source_status_label': custom_source_status_label,
        'baidu_app_id_entry': baidu_app_id_entry,
        'baidu_secret_entry': baidu_secret_entry,
        'alert_enable_cb': alert_enable_cb,
        'min_mag_spin': min_mag_spin,
        'flash_interval_spin': flash_interval_spin,
        'flash_color_btn': flash_color_btn,
    }
    scroll_area.setWidget(scrollable_widget)
    win.notebook.addTab(scroll_area, "高级")

def _save_alert_settings(win) -> None:
    """从 advanced_vars 把告警面板控件值收回 ``Config.alert_config``。"""
    adv = getattr(win, 'advanced_vars', {}) or {}
    ac = win.config.alert_config

    cb = adv.get('alert_enable_cb')
    if cb is not None:
        ac.enabled = bool(cb.isChecked())

    spin = adv.get('min_mag_spin')
    if spin is not None:
        ac.min_magnitude = float(spin.value())

    spin = adv.get('flash_interval_spin')
    if spin is not None:
        ac.flash_interval_ms = max(50, min(2000, int(spin.value())))

    btn = adv.get('flash_color_btn')
    if btn is not None:
        text = (btn.text() or "").strip()
        if text:
            ac.flash_color = text

    ac.validate()

def _simulate_alert(win) -> None:
    """通过主窗口接口发起一次模拟预警。"""
    try:
        mw = win.parent()
        if mw is None or not hasattr(mw, 'trigger_alert_simulation'):
            show_info(
                win,
                "提示",
                "未找到主窗口接口，无法模拟预警。",
            )
            return
        try:
            win._save_alert_settings()
            win._save_audio_settings()
        except Exception:
            pass
        ok = mw.trigger_alert_simulation(
            place_name="测试地点",
            magnitude=5.0,
            epi_intensity=7.0,
        )
        if ok:
            show_info(
                win,
                "模拟预警",
                "已触发模拟预警：字幕将展示带安全提示的预警全文，左侧标识会闪烁。\n"
                "若已配置音频/TTS，应同时听到一次告警反馈。",
            )
        else:
            ac = win.config.alert_config
            adv = getattr(win, 'advanced_vars', {}) or {}
            cb = adv.get('alert_enable_cb')
            enabled = bool(cb.isChecked()) if cb is not None else bool(ac.enabled)
            min_mag = float(getattr(ac, 'min_magnitude', 3.0) or 0.0)
            if not enabled:
                show_warning(
                    win,
                    "模拟预警",
                    "请先勾选「启用预警闪烁与有感/强有感提示」并保存高级设置，"
                    "或再次点击模拟（未启用时仍会尝试播放音频反馈，但无闪烁序列）。",
                )
            elif 5.0 < min_mag:
                show_warning(
                    win,
                    "模拟预警",
                    f"当前最低震级阈值为 {min_mag:.1f} M，模拟震级 5.0 未达阈值，无法进入告警序列。",
                )
            else:
                show_warning(
                    win,
                    "模拟预警",
                    "告警序列未能启动（可能正有其他告警进行中）。已尝试播放音频反馈。",
                )
    except Exception as e:
        logger.error(f"模拟预警失败: {e}")

def _save_advanced_settings(win, fix_radio, baidu_radio, output_file_checkbox, clear_log_checkbox,
                              split_date_checkbox, log_size_spinbox, custom_url_entry,
                              baidu_app_id_entry=None, baidu_secret_entry=None,
                              show_message=True):
    """保存高级设置（地名处理、日志、自定义数据源）。show_message=False 时不弹成功提示（由调用方统一提示）。返回 True 表示保存成功，False 表示未保存（校验失败或异常）。"""
    try:
        if not win._apply_advanced_settings_to_config(show_url_warning=show_message):
            if show_message:
                show_warning(win, "警告", "日志配置验证失败，请检查设置")
            return False
        win._save_audio_settings()
        if not win.config.log_config.validate():
            if show_message:
                show_warning(win, "警告", "日志配置验证失败，请检查设置")
            return False
        win._save_config_with_data_source_toggles()
        win._clear_settings_dirty()
        win.config._notify_config_changed()
        if show_message:
            show_info(win, "成功", "高级设置已保存！\n设置已立即生效，无需重启程序。")
        logger.debug("高级设置已保存")
        return True
    except Exception as e:
        logger.error(f"保存高级设置失败: {e}")
        show_critical(win, "错误", f"保存设置失败: {e}")
        return False

