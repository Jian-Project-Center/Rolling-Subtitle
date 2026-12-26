#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""关于标签页。"""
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
from utils.resource_path import get_resource_path
from gui.qt_light_theme import show_info, show_warning, show_critical

logger = get_logger()


def _ui():
    from gui.settings import window as w
    return w


from config import APP_VERSION, APP_DECLARATION_TEXT, AUTO_UPDATE_MANIFEST_URL_DEFAULT
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtCore import QUrl

def build(win) -> None:
    """创建关于标签页"""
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
    COLOR_LINK = w.COLOR_LINK
    STYLE_ABOUT_ITEM = w.STYLE_ABOUT_ITEM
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
    layout = QVBoxLayout(scrollable_widget)
    layout.setContentsMargins(MARGIN_TAB, MARGIN_TAB, MARGIN_TAB, MARGIN_TAB)
    layout.setSpacing(SPACING_TAB)
    sep_style = f"background-color: {COLOR_BORDER}; max-height: 1px;"
    body_style = STYLE_ABOUT_ITEM + " padding-left: 10px; padding-bottom: 2px;"

    # 标题与版本（上方留白，避免贴顶）
    layout.addSpacing(12)
    title_label = QLabel("地震情报实况栏")
    _set_widget_style(title_label, f"font-size: 22px; font-weight: bold; color: {COLOR_TEXT}; padding-bottom: 2px;")
    layout.addWidget(title_label)
    version_label = QLabel(f"版本 v{APP_VERSION}")
    _set_widget_style(version_label, f"font-size: 14px; font-weight: bold; color: {COLOR_ACCENT}; padding-bottom: 6px;")
    layout.addWidget(version_label)

    sep1 = QFrame()
    sep1.setFrameShape(QFrame.HLine)
    sep1.setFrameShadow(QFrame.Sunken)
    _set_widget_style(sep1, sep_style)
    layout.addWidget(sep1)
    layout.addSpacing(4)

    # 声明（与主窗口「更新说明」弹窗内红色声明一致）
    # 必须可水平压缩：否则最长一行 sizeHint 会把整个设置窗撑「胖」
    about_declaration = QLabel(APP_DECLARATION_TEXT)
    about_declaration.setWordWrap(True)
    about_declaration.setMinimumWidth(0)
    about_declaration.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    about_declaration.setAlignment(Qt.AlignLeft | Qt.AlignTop)
    about_declaration.setTextInteractionFlags(Qt.TextSelectableByMouse)
    _set_widget_style(about_declaration, 
        "color: #B22222; font-weight: bold; font-size: 14px; "
        "line-height: 1.55; padding: 6px 0 2px 0; margin: 0; background: transparent;"
    )
    layout.addWidget(about_declaration)
    layout.addSpacing(SPACING_BLOCK - 8)
    sep_decl = QFrame()
    sep_decl.setFrameShape(QFrame.HLine)
    sep_decl.setFrameShadow(QFrame.Sunken)
    _set_widget_style(sep_decl, sep_style)
    layout.addWidget(sep_decl)
    layout.addSpacing(4)

    # 数据源支持（实际接入的聚合平台 + 主要机构；文案宜短）
    data_source_label = QLabel("数据源支持")
    _set_widget_style(data_source_label, STYLE_SECTION_TITLE)
    layout.addWidget(data_source_label)
    for name in [
        "Whews无界科技",
        "Jian Project",
        "Wolfx Open API",
        "P2PQuake 地震情報",
        "EQSC",
        "Nowquake CENC 烈度速报",
        "PancakesAPI",
        "中国地震台网中心",
        "中国气象局",
        "国家海洋环境预报中心",
        "自然资源部海啸预警中心",
        "日本气象厅",
        "台湾中央气象署",

    ]:
        lb = QLabel(f"• {name}")
        lb.setWordWrap(True)
        lb.setMinimumWidth(0)
        lb.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        _set_widget_style(lb, body_style)
        layout.addWidget(lb)
    layout.addSpacing(SPACING_BLOCK - 4)
    sep2 = QFrame()
    sep2.setFrameShape(QFrame.HLine)
    sep2.setFrameShadow(QFrame.Sunken)
    _set_widget_style(sep2, sep_style)
    layout.addWidget(sep2)
    layout.addSpacing(4)

    # 开发者
    developer_label = QLabel("开发者")
    _set_widget_style(developer_label, STYLE_SECTION_TITLE)
    layout.addWidget(developer_label)
    for name in ["星落"]:
        lb = QLabel(f"• {name}")
        _set_widget_style(lb, body_style)
        layout.addWidget(lb)
    layout.addSpacing(SPACING_BLOCK - 4)
    sep2b = QFrame()
    sep2b.setFrameShape(QFrame.HLine)
    sep2b.setFrameShadow(QFrame.Sunken)
    _set_widget_style(sep2b, sep_style)
    layout.addWidget(sep2b)
    layout.addSpacing(4)

    # QQ群
    qq_label = QLabel("QQ群")
    _set_widget_style(qq_label, STYLE_SECTION_TITLE)
    layout.addWidget(qq_label)
    qq_join_url = "https://qm.qq.com/q/KJUJZTdpE2"
    qq_value = QLabel(
        f'947523679　'
        f'<a href="{qq_join_url}" style="color: {COLOR_LINK};">加入群聊</a>'
    )
    _set_widget_style(qq_value, body_style)
    qq_value.setTextFormat(Qt.RichText)
    qq_value.setOpenExternalLinks(True)
    qq_value.setWordWrap(True)
    qq_value.setMinimumWidth(0)
    qq_value.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    layout.addWidget(qq_value)
    layout.addSpacing(SPACING_BLOCK - 4)
    sep3 = QFrame()
    sep3.setFrameShape(QFrame.HLine)
    sep3.setFrameShadow(QFrame.Sunken)
    _set_widget_style(sep3, sep_style)
    layout.addWidget(sep3)
    layout.addSpacing(4)

    # 项目地址（GitHub）
    github_label = QLabel("项目地址")
    _set_widget_style(github_label, STYLE_SECTION_TITLE)
    layout.addWidget(github_label)
    github_url = "https://github.com/Jian-Project-Center/Rolling-Subtitle"
    github_link = QLabel(f'<a href="{github_url}">{github_url}</a>')
    _set_widget_style(github_link, body_style)
    github_link.setOpenExternalLinks(True)
    github_link.setTextFormat(Qt.RichText)
    github_link.setWordWrap(True)
    github_link.setMinimumWidth(0)
    github_link.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    layout.addWidget(github_link)
    layout.addSpacing(SPACING_BLOCK - 4)
    sep_github = QFrame()
    sep_github.setFrameShape(QFrame.HLine)
    sep_github.setFrameShadow(QFrame.Sunken)
    _set_widget_style(sep_github, sep_style)
    layout.addWidget(sep_github)
    layout.addSpacing(4)

    # 特别致谢
    thanks_label = QLabel("特别致谢")
    _set_widget_style(thanks_label, STYLE_SECTION_TITLE)
    layout.addWidget(thanks_label)
    thanks_frame = QWidget()
    _set_widget_style(thanks_frame, 
        f"QWidget {{ background-color: {COLOR_CARD_BG}; border: 1px solid {COLOR_BORDER}; border-radius: 12px; }}"
    )
    thanks_layout = QVBoxLayout(thanks_frame)
    thanks_layout.setContentsMargins(12, 10, 12, 10)
    thanks_layout.setSpacing(6)
    for text in ["感谢所有数据源提供方为地震监测事业做出的贡献。", "感谢所有用户的支持与反馈。"]:
        tl = QLabel(text)
        tl.setWordWrap(True)
        tl.setMinimumWidth(0)
        tl.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        _set_widget_style(tl, STYLE_ABOUT_ITEM + " line-height: 1.4;")
        thanks_layout.addWidget(tl)
    layout.addWidget(thanks_frame)
    layout.addSpacing(SPACING_BLOCK - 4)
    sep_thanks = QFrame()
    sep_thanks.setFrameShape(QFrame.HLine)
    sep_thanks.setFrameShadow(QFrame.Sunken)
    _set_widget_style(sep_thanks, sep_style)
    layout.addWidget(sep_thanks)
    layout.addSpacing(4)

    # 支持我们（支付宝收款码 / 微信赞赏码）
    support_label = QLabel("支持我们")
    _set_widget_style(support_label, STYLE_SECTION_TITLE)
    layout.addWidget(support_label)
    support_hint = QLabel("欢迎扫码支持开发。")
    support_hint.setWordWrap(True)
    _set_widget_style(support_hint, body_style)
    layout.addWidget(support_hint)

    qr_row = QWidget()
    qr_layout = QHBoxLayout(qr_row)
    qr_layout.setContentsMargins(4, 8, 4, 4)
    qr_layout.setSpacing(16)
    qr_size = 150
    for caption, rel_path in (
        ("支付宝", "logo/donate_alipay.png"),
        ("微信赞赏", "logo/donate_wechat.png"),
    ):
        col = QVBoxLayout()
        col.setSpacing(8)
        col.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        img = QLabel()
        img.setAlignment(Qt.AlignCenter)
        img.setFixedSize(qr_size, qr_size)
        _set_widget_style(img, 
            "background-color: #FFFFFF; border: 1px solid #E5E2DC; border-radius: 12px;"
        )
        path = get_resource_path(rel_path)
        pixmap = QPixmap(str(path))
        if not pixmap.isNull():
            img.setPixmap(
                pixmap.scaled(
                    qr_size - 8,
                    qr_size - 8,
                    Qt.KeepAspectRatio,
                    Qt.SmoothTransformation,
                )
            )
        else:
            img.setText("图片缺失")
            _set_widget_style(img, 
                body_style + f" background-color: {COLOR_CARD_BG}; border: 1px dashed {COLOR_BORDER};"
            )
        name_lb = QLabel(caption)
        name_lb.setAlignment(Qt.AlignCenter)
        _set_widget_style(name_lb, STYLE_ABOUT_ITEM + " font-weight: bold;")
        col.addWidget(img)
        col.addWidget(name_lb)
        qr_layout.addLayout(col)
    qr_layout.addStretch()
    layout.addWidget(qr_row)
    layout.addStretch()

    scroll_area.setWidget(scrollable_widget)
    win.notebook.addTab(scroll_area, "关于")

