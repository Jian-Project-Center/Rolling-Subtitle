#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""设置页 UI 令牌、样式与滚动壳辅助。"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QFrame, QGroupBox, QSizePolicy, QLineEdit, QTabBar,
)
from PyQt5.QtCore import Qt, QSize
from PyQt5.QtGui import QFontDatabase

from utils.logger import get_logger
from gui.qt_light_theme import apply_light_palette

logger = get_logger()

# 设置页设计令牌（石色页底 + 同色调卡片，避免纯白块）
COLOR_PAGE_BG = "#F3F1ED"
COLOR_CARD_BG = "#F7F5F1"  # 略亮于页底，不再用 #FFFFFF
COLOR_INPUT_BG = "#FFFEFC"  # 输入框略提亮，便于辨认可编辑区
COLOR_TEXT = "#1F2937"
COLOR_TEXT_SECONDARY = "#6B7280"
COLOR_BORDER = "#E5E2DC"
COLOR_ACCENT = "#3B82F6"
COLOR_ACCENT_HOVER = "#2563EB"
COLOR_ACCENT_PRESSED = "#1D4ED8"
COLOR_LINK = "#3B82F6"

MARGIN_TAB = 14
SPACING_TAB = 12
SPACING_BLOCK = 12
GROUP_MARGINS = (14, 12, 14, 12)
GROUP_SPACING = 8

# 设置窗目标/最大宽度：单列表单，宁窄勿胖
SETTINGS_DEFAULT_WIDTH = 500
SETTINGS_MAX_WIDTH = 520
SETTINGS_MIN_WIDTH = 460


class _ContentWidthTabBar(QTabBar):
    """按标签文字实际像素宽度计宽，避免样式表低估中文导致挤叠或等宽虚高。"""

    PAD_H = 20  # 左右内边距合计（收紧，七标签更易一排放下）
    PAD_V = 14
    GAP = 4

    def tabSizeHint(self, index: int) -> QSize:
        fm = self.fontMetrics()
        text = self.tabText(index)
        try:
            text_w = fm.horizontalAdvance(text)
        except AttributeError:
            text_w = fm.width(text)
        # 选中态 font-weight:bold 会略增字宽，按字数预留
        bold_slack = max(2, len(text))
        w = text_w + self.PAD_H + self.GAP + bold_slack
        h = max(fm.height() + self.PAD_V, 32)
        base = super().tabSizeHint(index)
        return QSize(max(w, 36), max(h, base.height()))


class _FittingScrollArea(QScrollArea):
    """设置页滚动区：内容宽度跟随视口，且不把超宽 sizeHint 回传给对话框。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFrameShape(QFrame.NoFrame)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        _set_widget_style(self, 
            f"QScrollArea {{ background-color: {COLOR_PAGE_BG}; border: none; }}"
        )
        vp = self.viewport()
        apply_light_palette(vp, COLOR_PAGE_BG, COLOR_TEXT)
        _set_widget_style(vp, f"background-color: {COLOR_PAGE_BG};")

    def sizeHint(self) -> QSize:
        # 不要用内部控件的理想宽度（长标签/令牌框会把设置窗撑到接近全屏）
        return QSize(SETTINGS_DEFAULT_WIDTH - 48, 480)

    def minimumSizeHint(self) -> QSize:
        return QSize(280, 200)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        body = self.widget()
        if body is None:
            return
        vw = self.viewport().width()
        if vw > 0:
            body.setMaximumWidth(vw)
            body.setMinimumWidth(0)


def _prepare_scroll_body(body: QWidget) -> None:
    """允许滚动内容在窄窗口下压缩，而不是撑破右侧。"""
    body.setMinimumWidth(0)
    body.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    # 必须用 #id 限定，裸 background-color 会渗到卡片内 Label/CheckBox 形成灰底纹
    body.setObjectName("settingsScrollBody")
    body.setAttribute(Qt.WA_StyledBackground, True)
    apply_light_palette(body, COLOR_PAGE_BG, COLOR_TEXT)
    _set_widget_style(body, f"#settingsScrollBody {{ background-color: {COLOR_PAGE_BG}; }}")


def _prep_groupbox(group: QGroupBox) -> QGroupBox:
    """石色卡片 GroupBox：实色底避免主窗口黑底渗入（不用纯白）。"""
    group.setAttribute(Qt.WA_StyledBackground, True)
    apply_light_palette(group, COLOR_CARD_BG, COLOR_TEXT)
    _set_widget_style(group, STYLE_GROUPBOX)
    return group


def _prep_card_block(block: Optional[QWidget] = None) -> QWidget:
    """卡片内中间层：与卡片同色 + 浅色调色板。"""
    if block is None:
        block = QWidget()
    block.setAttribute(Qt.WA_StyledBackground, True)
    apply_light_palette(block, COLOR_CARD_BG, COLOR_TEXT)
    _set_widget_style(block, STYLE_INNER_BLOCK)
    return block


def _apply_group_layout(layout) -> None:
    """统一 GroupBox 内边距与间距。"""
    layout.setContentsMargins(*GROUP_MARGINS)
    layout.setSpacing(GROUP_SPACING)


def _make_settings_tab_shell():
    """创建设置页通用滚动壳，返回 (scroll_area, body, main_layout)。"""
    scroll_area = _FittingScrollArea()
    body = QWidget()
    _prepare_scroll_body(body)
    main_layout = QVBoxLayout(body)
    main_layout.setContentsMargins(MARGIN_TAB, MARGIN_TAB, MARGIN_TAB, MARGIN_TAB)
    main_layout.setSpacing(SPACING_TAB)
    return scroll_area, body, main_layout


def _add_tab_save_row(main_layout, on_save) -> None:
    """在设置页底部加入居中「保存」按钮。"""
    button_frame = QWidget()
    button_layout = QHBoxLayout(button_frame)
    button_layout.setContentsMargins(0, 6, 0, 0)
    button_layout.addStretch()
    save_btn = QPushButton("保存")
    save_btn.setMinimumWidth(120)
    save_btn.setMinimumHeight(36)
    _set_widget_style(save_btn, STYLE_SAVE_BTN)
    save_btn.clicked.connect(on_save)
    button_layout.addWidget(save_btn)
    button_layout.addStretch()
    main_layout.addWidget(button_frame)


# 卡片内中间层：实色（透明会透出主窗口黑底）
STYLE_INNER_BLOCK = f"background-color: {COLOR_CARD_BG};"

STYLE_CLEAR_CHILD_BG = f"""
    QLabel, QCheckBox, QRadioButton, QSlider {{
        background-color: transparent;
    }}
    QTabWidget, QTabBar {{
        background-color: {COLOR_PAGE_BG};
    }}
"""

# 顶栏：下划线选中；宽度由 _ContentWidthTabBar 按字数计算
STYLE_TAB_WIDGET = f"""
    QTabWidget::pane {{
        border: none;
        border-top: 1px solid {COLOR_BORDER};
        background: {COLOR_PAGE_BG};
        top: 0px;
        margin-top: 0px;
        padding-top: 4px;
    }}
    QTabBar {{
        background: {COLOR_PAGE_BG};
        qproperty-drawBase: 0;
    }}
    QTabBar::tab {{
        background: transparent;
        color: {COLOR_TEXT_SECONDARY};
        padding: 7px 8px 6px 8px;
        margin-right: 2px;
        border: none;
        border-bottom: 3px solid transparent;
        font-size: 14px;
    }}
    QTabBar::tab:selected {{
        background: transparent;
        color: {COLOR_TEXT};
        font-weight: bold;
        border-bottom: 3px solid {COLOR_ACCENT};
    }}
    QTabBar::tab:hover:!selected {{
        background: #EAE7E1;
        color: {COLOR_TEXT};
        border-bottom: 3px solid #D4D0C8;
        border-top-left-radius: 8px;
        border-top-right-radius: 8px;
    }}
    QTabBar::scroller {{
        width: 24px;
    }}
    QTabBar QToolButton {{
        background: #EAE7E1;
        border: 1px solid {COLOR_BORDER};
        border-radius: 4px;
        margin: 2px 0;
        padding: 0;
    }}
    QTabBar QToolButton:hover {{
        background: #E0DCD4;
    }}
"""

STYLE_SECTION_TITLE = f"font-weight: bold; font-size: 19px; color: {COLOR_TEXT}; margin-bottom: 4px; background: transparent;"
STYLE_CARD_SUBHEAD = f"font-weight: bold; font-size: 17px; color: {COLOR_TEXT}; margin-top: 6px; margin-bottom: 2px; background: transparent;"
STYLE_LABEL = f"font-size: 17px; color: {COLOR_TEXT}; line-height: 24px; background: transparent;"
STYLE_HINT = f"font-size: 15px; color: {COLOR_TEXT_SECONDARY}; line-height: 22px; background: transparent;"
STYLE_VALUE = f"font-size: 17px; color: {COLOR_TEXT}; min-width: 40px; background: transparent;"
STYLE_CHECKBOX = f"font-size: 17px; color: {COLOR_TEXT}; spacing: 8px; background: transparent;"
STYLE_CHECKBOX_SOURCE = f"font-size: 17px; line-height: 24px; padding: 2px 0; spacing: 8px; background: transparent;"
STYLE_CHECKBOX_LOG = f"font-size: 17px; padding: 2px 0; spacing: 8px; background: transparent;"
STYLE_CHECKBOX_SMALL = f"font-size: 16px; color: {COLOR_TEXT}; spacing: 8px; background: transparent;"
STYLE_RADIO = f"font-size: 17px; color: {COLOR_TEXT}; spacing: 8px; background: transparent;"
STYLE_SLIDER = f"""
    QSlider::groove:horizontal {{
        border: none;
        height: 6px;
        background: {COLOR_BORDER};
        border-radius: 3px;
    }}
    QSlider::handle:horizontal {{
        background: {COLOR_ACCENT};
        border: none;
        width: 16px;
        height: 16px;
        margin: -5px 0;
        border-radius: 8px;
    }}
    QSlider::handle:horizontal:hover {{ background: {COLOR_ACCENT_HOVER}; }}
"""
STYLE_SPINBOX = f"""
    QSpinBox, QDoubleSpinBox {{
        padding: 7px 10px;
        border: 1px solid {COLOR_BORDER};
        border-radius: 8px;
        font-size: 17px;
        background: {COLOR_INPUT_BG};
        color: {COLOR_TEXT};
        min-height: 28px;
    }}
    QSpinBox:focus, QDoubleSpinBox:focus {{ border: 1px solid {COLOR_ACCENT}; }}
"""
STYLE_COMBOBOX = f"""
    QComboBox {{
        padding: 7px 28px 7px 10px;
        border: 1px solid {COLOR_BORDER};
        border-radius: 8px;
        font-size: 17px;
        min-height: 32px;
        background: {COLOR_INPUT_BG};
        color: {COLOR_TEXT};
    }}
    QComboBox:focus {{ border: 1px solid {COLOR_ACCENT}; }}
    QComboBox::drop-down {{
        subcontrol-origin: padding;
        subcontrol-position: top right;
        width: 24px;
        border: none;
    }}
    QComboBox QAbstractItemView {{
        border: 1px solid {COLOR_BORDER};
        background: {COLOR_INPUT_BG};
        outline: 0;
        font-size: 17px;
        padding: 2px;
        selection-background-color: {COLOR_ACCENT};
        selection-color: #FFFFFF;
    }}
    QComboBox QAbstractItemView::item {{
        min-height: 34px;
        padding: 6px 10px;
    }}
    QComboBox QAbstractItemView::item:selected {{
        background: {COLOR_ACCENT};
        color: #FFFFFF;
    }}
"""
STYLE_LINEEDIT = (
    f"QLineEdit {{ padding: 7px 10px; border: 1px solid {COLOR_BORDER}; border-radius: 8px; "
    f"font-size: 17px; background: {COLOR_INPUT_BG}; color: {COLOR_TEXT}; min-height: 28px; }} "
    f"QLineEdit:focus {{ border: 1px solid {COLOR_ACCENT}; }}"
)
STYLE_PLAINTEXT = (
    f"QPlainTextEdit {{ padding: 8px; border: 1px solid {COLOR_BORDER}; border-radius: 8px; "
    f"font-size: 17px; background: {COLOR_INPUT_BG}; color: {COLOR_TEXT}; }} "
    f"QPlainTextEdit:focus {{ border: 1px solid {COLOR_ACCENT}; }}"
)
STYLE_GROUPBOX = (
    f"QGroupBox {{ font-weight: bold; font-size: 19px; color: {COLOR_TEXT}; "
    f"background-color: {COLOR_CARD_BG}; border: 1px solid {COLOR_BORDER}; "
    f"border-radius: 12px; margin-top: 18px; "
    f"padding-top: 20px; padding-bottom: 12px; }} "
    f"QGroupBox::title {{ subcontrol-origin: margin; left: 14px; padding: 0 10px; "
    f"color: {COLOR_TEXT}; background-color: {COLOR_CARD_BG}; }} "
    # GroupBox 本地 stylesheet 会切断父级样式；子容器须实色，否则露出主窗口黑底
    f"QGroupBox > QWidget {{ background-color: {COLOR_CARD_BG}; }} "
    f"QGroupBox QLabel {{ background-color: transparent; color: {COLOR_TEXT}; }} "
    f"QGroupBox QCheckBox, QGroupBox QRadioButton {{ background-color: transparent; color: {COLOR_TEXT}; }} "
    f"QGroupBox QSlider {{ background-color: transparent; }}"
)
STYLE_SOURCE_TITLE = f"font-weight: bold; font-size: 18px; color: {COLOR_TEXT}; background: transparent;"
STYLE_ABOUT_ITEM = f"font-size: 17px; color: {COLOR_TEXT_SECONDARY}; background: transparent;"
STYLE_STATUS_CONNECTED = "font-size: 15px; color: #15803D; font-weight: bold; background: transparent;"
STYLE_STATUS_DISCONNECTED = "font-size: 15px; color: #DC2626; font-weight: bold; background: transparent;"
STYLE_STATUS_NEUTRAL = f"font-size: 15px; color: {COLOR_TEXT_SECONDARY}; background: transparent;"
STYLE_PROVIDER_RADIO = f"font-size: 17px; font-weight: bold; color: {COLOR_TEXT}; padding: 6px 4px; spacing: 8px; background: transparent;"

# 字体列表去重与精简：去掉「中」「中文」「_GB2312」等变体后缀，每种字体只保留一条，显示名用精简后的名称
_FONT_SUFFIXES: Tuple[str, ...] = (
    ' 中', ' 中文', ' LIC', ' UI', ' Light', ' Bold', ' Semibold', ' Semilight', ' Thin', ' Medium', ' Regular', ' Italic', ' Black', ' DemiBold', ' ExtraLight',
    ' _GB2312', ' _GB18030', ' _Big5', '_GB2312', '_GB18030', '_Big5',
)


def _font_base_name(name: str) -> str:
    """去掉常见变体后缀得到字体「基名」"""
    s = (name or '').strip()
    for suf in sorted(_FONT_SUFFIXES, key=len, reverse=True):
        if s.endswith(suf):
            return s[:-len(suf)].strip()
    return s


# 构建期暂缓子控件 setStyleSheet，建完后一次性刷上，减少布局 polish
_PENDING_WIDGET_STYLES: List[Tuple[QWidget, str]] = []
_DEFER_WIDGET_STYLES = False


def _begin_defer_widget_styles() -> None:
    """开始暂缓控件样式表应用。"""
    global _DEFER_WIDGET_STYLES, _PENDING_WIDGET_STYLES
    _DEFER_WIDGET_STYLES = True
    _PENDING_WIDGET_STYLES = []


def _is_deferring_widget_styles() -> bool:
    """是否处于样式暂缓期（须经本函数读取，勿复制布尔到其它模块）。"""
    return _DEFER_WIDGET_STYLES


def _set_widget_style(widget: QWidget, style: str) -> None:
    """设置控件样式；若在暂缓期则先入队。"""
    if _DEFER_WIDGET_STYLES:
        _PENDING_WIDGET_STYLES.append((widget, style))
    else:
        widget.setStyleSheet(style)


def _flush_deferred_widget_styles() -> None:
    """应用暂缓期内积累的控件样式表。"""
    global _DEFER_WIDGET_STYLES, _PENDING_WIDGET_STYLES
    _DEFER_WIDGET_STYLES = False
    pending = _PENDING_WIDGET_STYLES
    _PENDING_WIDGET_STYLES = []
    for widget, style in pending:
        try:
            widget.setStyleSheet(style)
        except RuntimeError:
            pass


# 字体列表缓存：QFontDatabase.families() 很快，但逐字体 exactMatch 在 Windows 上可达数秒
_FONT_LIST_CACHE: Optional[List[Tuple[str, str]]] = None


def _get_deduplicated_font_list() -> List[Tuple[str, str]]:
    """返回 [(显示名, 实际字体族)]，每种字体一条；结果进程内缓存。

    不再对每个候选调用 exactMatch（Windows 上数百次可耗时 1s+）。
    优先使用与基名完全一致的族名，否则取最短候选（通常即主族名）。
    """
    global _FONT_LIST_CACHE
    if _FONT_LIST_CACHE is not None:
        return _FONT_LIST_CACHE
    db = QFontDatabase()
    families = db.families()
    base_to_candidates: Dict[str, List[str]] = {}
    for f in families:
        base = _font_base_name(f)
        if not base:
            continue
        base_to_candidates.setdefault(base, []).append(f)
    result: List[Tuple[str, str]] = []
    for base in sorted(base_to_candidates.keys()):
        candidates = base_to_candidates[base]
        if base in candidates:
            chosen = base
        else:
            # 最短名多为「正族」；同长度时保持原序稳定
            chosen = min(candidates, key=lambda n: (len(n), n))
        result.append((base, chosen))
    _FONT_LIST_CACHE = result
    return result


_SETTINGS_TEXT_ENGINE_WARMED = False


def prefetch_settings_assets() -> None:
    """在 GUI 线程预热设置页重资源：字体列表 + 首次中文 LineEdit 排版。

    Windows 上进程内第一次给 QLineEdit 设中文约 0.5–0.7s（DirectWrite/字体回退），
    放到空闲预热后，真正打开设置窗时不再卡在水印等输入框。
    """
    global _SETTINGS_TEXT_ENGINE_WARMED
    try:
        _get_deduplicated_font_list()
    except Exception as e:
        logger.debug(f"预热设置页字体列表失败（可忽略）: {e}")
    if _SETTINGS_TEXT_ENGINE_WARMED:
        return
    try:
        # 无离屏控件消化首次中文 setText / 带样式 LineEdit 排版
        warm = QLineEdit()
        warm.setStyleSheet(STYLE_LINEEDIT)
        warm.setText("预热")
        warm.deleteLater()
        _SETTINGS_TEXT_ENGINE_WARMED = True
    except Exception as e:
        logger.debug(f"预热设置页文本引擎失败（可忽略）: {e}")


STYLE_SAVE_BTN = f"""
    QPushButton {{
        background-color: {COLOR_ACCENT};
        color: white;
        border: none;
        border-radius: 8px;
        font-size: 15px;
        font-weight: bold;
        padding: 6px 12px;
        min-height: 30px;
    }}
    QPushButton:hover {{ background-color: {COLOR_ACCENT_HOVER}; }}
    QPushButton:pressed {{ background-color: {COLOR_ACCENT_PRESSED}; }}
"""
STYLE_SECONDARY_BTN = f"""
    QPushButton {{
        background-color: {COLOR_INPUT_BG};
        color: {COLOR_TEXT};
        border: 1px solid {COLOR_BORDER};
        border-radius: 8px;
        font-size: 15px;
        padding: 6px 10px;
        min-height: 30px;
    }}
    QPushButton:hover {{ background-color: #EAE7E1; border-color: {COLOR_ACCENT}; }}
    QPushButton:pressed {{ background-color: #E0DCD4; }}
"""
STYLE_CANCEL_BTN = f"""
    QPushButton {{
        background-color: #E8E4DE;
        color: {COLOR_TEXT};
        border: none;
        border-radius: 8px;
        font-size: 15px;
        padding: 6px 10px;
        min-height: 30px;
    }}
    QPushButton:hover {{ background-color: #DCD7CF; }}
    QPushButton:pressed {{ background-color: #D0CBC2; }}
"""
STYLE_SELECT_ALL_BTN = f"""
    QPushButton {{
        background-color: {COLOR_ACCENT};
        color: white;
        border: none;
        border-radius: 8px;
        font-size: 15px;
        font-weight: bold;
        padding: 6px 12px;
        min-height: 30px;
    }}
    QPushButton:hover {{ background-color: {COLOR_ACCENT_HOVER}; }}
    QPushButton:pressed {{ background-color: {COLOR_ACCENT_PRESSED}; }}
"""
STYLE_AUDIO_COMPACT_BTN = f"""
    QPushButton {{
        background-color: {COLOR_ACCENT};
        color: white;
        border: none;
        border-radius: 8px;
        font-size: 15px;
        font-weight: bold;
        padding: 5px 10px;
        min-height: 30px;
    }}
    QPushButton:hover {{ background-color: {COLOR_ACCENT_HOVER}; }}
    QPushButton:pressed {{ background-color: {COLOR_ACCENT_PRESSED}; }}
"""
STYLE_AUDIO_FILE_BTN = f"""
    QPushButton {{
        background-color: {COLOR_INPUT_BG};
        color: {COLOR_TEXT};
        border: 1px solid {COLOR_BORDER};
        border-radius: 8px;
        font-size: 15px;
        padding: 5px 8px;
        min-height: 28px;
        text-align: left;
    }}
    QPushButton:hover {{ border: 1px solid {COLOR_ACCENT}; background-color: #F8FAFC; }}
    QPushButton:pressed {{ background-color: #EFF6FF; }}
"""

_AUDIO_TIER_TTS = (
    ('tier_report_cb', 'report_tts_enabled'),
    ('tier_weather_cb', 'weather_tts_enabled'),
    ('tier_tsunami_cb', 'tsunami_tts_enabled'),
)

