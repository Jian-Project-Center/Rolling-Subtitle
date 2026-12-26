#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""设置窗口（gui.settings 包内实现）。"""

from PyQt5.QtWidgets import QDialog, QVBoxLayout, QLabel, QSpinBox
from PyQt5.QtCore import Qt, pyqtSignal, QTimer
from typing import Optional, Dict, Any, List, Tuple
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import (
    Config,
    JIAN_MASTER_KEY,
    WHEWS_MASTER_KEY,
    WHEWS_WS_URLS,
    DATA_PROVIDER_WHEWS,
    DATA_PROVIDER_JIAN,
    DATA_PROVIDER_CAPQHT,
    DATA_PROVIDER_EQSC,
    CAPQHT_MASTER_KEY,
    EQSC_WS_URL,
    JIAN_ENDPOINT_MODE_AUTO,
    JIAN_ENDPOINT_MODE_PRIMARY,
    JIAN_ENDPOINT_MODE_BACKUP,
    WHEWS_ENDPOINT_MODE_AUTO,
    WHEWS_ENDPOINT_MODE_PRIMARY,
    WHEWS_ENDPOINT_MODE_BACKUP,
)
from utils.logger import get_logger
from utils.performance_presets import PERFORMANCE_MODE_CUSTOM
from gui.image_crop_dialog import ImageCropDialog
from gui.settings_auth_mixin import SettingsAuthMixin
from gui.qt_light_theme import show_info, show_warning

logger = get_logger()

from gui.settings.ui_chrome import (  # noqa: F401 — 旧路径 re-export，供各 tab 经 window 取样式/滚动壳
    COLOR_PAGE_BG,
    COLOR_CARD_BG,
    COLOR_INPUT_BG,
    COLOR_TEXT,
    COLOR_TEXT_SECONDARY,
    COLOR_BORDER,
    COLOR_ACCENT,
    COLOR_ACCENT_HOVER,
    COLOR_ACCENT_PRESSED,
    COLOR_LINK,
    MARGIN_TAB,
    SPACING_TAB,
    SPACING_BLOCK,
    GROUP_MARGINS,
    GROUP_SPACING,
    SETTINGS_DEFAULT_WIDTH,
    SETTINGS_MAX_WIDTH,
    SETTINGS_MIN_WIDTH,
    _ContentWidthTabBar,
    _FittingScrollArea,
    _prepare_scroll_body,
    _prep_groupbox,
    _prep_card_block,
    _apply_group_layout,
    _make_settings_tab_shell,
    _add_tab_save_row,
    _begin_defer_widget_styles,
    _is_deferring_widget_styles,
    _flush_deferred_widget_styles,
    _set_widget_style,
    _get_deduplicated_font_list,
    _font_base_name,
    prefetch_settings_assets,
    _AUDIO_TIER_TTS,
    STYLE_INNER_BLOCK,
    STYLE_CLEAR_CHILD_BG,
    STYLE_TAB_WIDGET,
    STYLE_SECTION_TITLE,
    STYLE_CARD_SUBHEAD,
    STYLE_LABEL,
    STYLE_HINT,
    STYLE_VALUE,
    STYLE_CHECKBOX,
    STYLE_CHECKBOX_SOURCE,
    STYLE_CHECKBOX_LOG,
    STYLE_CHECKBOX_SMALL,
    STYLE_RADIO,
    STYLE_SLIDER,
    STYLE_SPINBOX,
    STYLE_COMBOBOX,
    STYLE_LINEEDIT,
    STYLE_PLAINTEXT,
    STYLE_GROUPBOX,
    STYLE_SOURCE_TITLE,
    STYLE_ABOUT_ITEM,
    STYLE_STATUS_CONNECTED,
    STYLE_STATUS_DISCONNECTED,
    STYLE_STATUS_NEUTRAL,
    STYLE_PROVIDER_RADIO,
    STYLE_SAVE_BTN,
    STYLE_SECONDARY_BTN,
    STYLE_CANCEL_BTN,
    STYLE_SELECT_ALL_BTN,
    STYLE_AUDIO_COMPACT_BTN,
    STYLE_AUDIO_FILE_BTN,
)

class SettingsWindow(SettingsAuthMixin, QDialog):
    """设置窗口"""

    # 后台线程鉴权结果回主线程（勿在非 GUI 线程直接改控件）
    eqsc_auth_test_finished = pyqtSignal(bool, str, str, float)  # ok, message, refresh_token, expire_at
    jian_auth_test_finished = pyqtSignal(bool, str, str, float)  # ok, message, refresh_token, expire_at

    def __init__(self, parent=None, *, defer_secondary_tabs: bool = False):
        """
        初始化设置窗口

        Args:
            parent: 父窗口
            defer_secondary_tabs: 若为 True，仅先建「外观」页，便于尽快 show；
                调用方应在首次绘制后调用 schedule_complete_secondary_tabs()。
        """
        super().__init__(parent)
        self.config = Config()

        # 数据源分类定义
        self.source_vars = {}
        self.http_poll_spinboxes: Dict[str, QSpinBox] = {}
        self.source_parse_labels = {}   # parse_key -> QLabel，显示「已解析/未解析」或「已连接/未连接」
        self.source_status_texts: Dict[str, tuple] = {}  # key -> (connected_text, disconnected_text, tooltip)
        # 数据源状态页：按分钟记录绿/红条（True=绿，False=红）
        self._status_minute_bars: Dict[str, List[bool]] = {}
        self._status_last_minute_key: Dict[str, str] = {}
        # url -> 可复用卡片控件（避免每 2s deleteLater + 重建）
        self._status_card_by_url: Dict[str, Dict[str, Any]] = {}
        self._status_cards_url_order: List[str] = []
        self._status_cards_empty_label: Optional[QLabel] = None
        self._status_cards_stretch_item = None
        self.individual_source_urls = []  # 存储所有单项数据源的URL
        self._updating_mutual_exclusion = False  # 防止回调循环的标志
        self._is_all_selected = False  # 标记当前是否处于全选状态
        self.all_source_url = ""  # 已无聚合占位 URL

        # 设置UI（只在初始化时调用一次）
        self._settings_dirty = False
        self._eqsc_auth_testing = False
        self._defer_secondary_tabs = bool(defer_secondary_tabs)
        self._secondary_tabs_ready = not self._defer_secondary_tabs
        self.auto_save_settings_cb = None
        self.eqsc_auth_test_finished.connect(self._on_eqsc_auth_test_finished)
        self.jian_auth_test_finished.connect(self._on_jian_auth_test_finished)
        self._setup_ui()
        if self._secondary_tabs_ready:
            self._wire_dirty_tracking()
        self._auto_save_running = False
        self._auto_save_timer = QTimer(self)
        self._auto_save_timer.setSingleShot(True)
        self._auto_save_timer.setInterval(800)
        self._auto_save_timer.timeout.connect(self._perform_auto_save)

    def _apply_window_chrome(self) -> None:
        """实现见 gui.settings.window_layout。"""
        from gui.settings.window_layout import apply_window_chrome as _impl
        return _impl(self)

    def _setup_ui(self):
        """实现见 gui.settings.window_layout。"""
        from gui.settings.window_layout import setup_ui as _impl
        return _impl(self)

    @staticmethod
    def _yield_to_main_loop() -> None:
        """实现见 gui.settings.tab_pump。"""
        from gui.settings.tab_pump import yield_to_main_loop as _impl
        return _impl()

    def _create_secondary_tabs(self) -> None:
        """实现见 gui.settings.tab_pump。"""
        from gui.settings.tab_pump import create_secondary_tabs as _impl
        return _impl(self)

    def schedule_complete_secondary_tabs(self) -> None:
        """实现见 gui.settings.tab_pump。"""
        from gui.settings.tab_pump import schedule_complete_secondary_tabs as _impl
        return _impl(self)

    def _pump_one_secondary_tab(self) -> None:
        """实现见 gui.settings.tab_pump。"""
        from gui.settings.tab_pump import pump_one_secondary_tab as _impl
        return _impl(self)


    
    def _on_settings_tab_changed(self, index: int):
        """实现见 gui.settings.tab_pump。"""
        from gui.settings.tab_pump import on_settings_tab_changed as _impl
        return _impl(self, index)

    def _on_status_refresh_tick(self):
        """实现见 gui.settings.tab_pump。"""
        from gui.settings.tab_pump import on_status_refresh_tick as _impl
        return _impl(self)

    def _update_parse_status_labels(self):
        """实现见 gui.settings.status_labels。"""
        from gui.settings.status_labels import update_parse_status_labels as _impl
        return _impl(self)
    def _update_custom_source_status(self):
        """实现见 gui.settings.status_labels。"""
        from gui.settings.status_labels import update_custom_source_status as _impl
        return _impl(self)
    def showEvent(self, event):
        """实现见 gui.settings.save_shell。"""
        from gui.settings.save_shell import show_event as _impl
        return _impl(self, event)

    def hideEvent(self, event):
        """实现见 gui.settings.save_shell。"""
        from gui.settings.save_shell import hide_event as _impl
        return _impl(self, event)

    def closeEvent(self, event):
        """实现见 gui.settings.save_shell。"""
        from gui.settings.save_shell import close_event as _impl
        return _impl(self, event)

    def _is_auto_save_enabled(self) -> bool:
        """实现见 gui.settings.dirty_autosave。"""
        from gui.settings.dirty_autosave import is_auto_save_enabled as _impl
        return _impl(self)

    def _mark_settings_dirty(self, *_args) -> None:
        """实现见 gui.settings.dirty_autosave。"""
        from gui.settings.dirty_autosave import mark_settings_dirty as _impl
        return _impl(self, *_args)

    def _schedule_auto_save(self) -> None:
        """实现见 gui.settings.dirty_autosave。"""
        from gui.settings.dirty_autosave import schedule_auto_save as _impl
        return _impl(self)

    def _perform_auto_save(self) -> None:
        """实现见 gui.settings.dirty_autosave。"""
        from gui.settings.dirty_autosave import perform_auto_save as _impl
        return _impl(self)

    def _clear_settings_dirty(self) -> None:
        """实现见 gui.settings.dirty_autosave。"""
        from gui.settings.dirty_autosave import clear_settings_dirty as _impl
        return _impl(self)

    def _wire_dirty_tracking(self) -> None:
        """实现见 gui.settings.dirty_autosave。"""
        from gui.settings.dirty_autosave import wire_dirty_tracking as _impl
        return _impl(self)

    def _wire_weather_source_mutex(self) -> None:
        """实现见 gui.settings.mutex_wiring。"""
        from gui.settings.mutex_wiring import wire_weather_source_mutex as _impl
        return _impl(self)

    def _wire_jma_report_mutex(self) -> None:
        """实现见 gui.settings.mutex_wiring。"""
        from gui.settings.mutex_wiring import wire_jma_report_mutex as _impl
        return _impl(self)

    def _on_jma_report_mutex_changed(self, active_attr: str) -> None:
        """实现见 gui.settings.mutex_wiring。"""
        from gui.settings.mutex_wiring import on_jma_report_mutex_changed as _impl
        return _impl(self, active_attr)

    def _apply_jma_report_mutex_to_ui(self, prefer: str = "main") -> None:
        """实现见 gui.settings.mutex_wiring。"""
        from gui.settings.mutex_wiring import apply_jma_report_mutex_to_ui as _impl
        return _impl(self, prefer)

    def _on_weather_source_mutex_changed(
        self, active_attr: str, specs: List[Tuple[str, str]]
    ) -> None:
        """实现见 gui.settings.mutex_wiring。"""
        from gui.settings.mutex_wiring import on_weather_source_mutex_changed as _impl
        return _impl(self, active_attr, specs)

    def _on_cancel_clicked(self):
        """实现见 gui.settings.save_shell。"""
        from gui.settings.save_shell import on_cancel_clicked as _impl
        return _impl(self)

    def _reload_controls_from_config(self):
        """实现见 gui.settings.reload_controls。"""
        from gui.settings.reload_controls import reload_controls_from_config as _impl
        return _impl(self)
    def _tighten_horizontal_hints(self) -> None:
        """实现见 gui.settings.window_layout。"""
        from gui.settings.window_layout import tighten_horizontal_hints as _impl
        return _impl(self)

    def _adjust_window_to_screen(self):
        """实现见 gui.settings.window_layout。"""
        from gui.settings.window_layout import adjust_window_to_screen as _impl
        return _impl(self)

    
    def _center_window(self):
        """实现见 gui.settings.window_layout。"""
        from gui.settings.window_layout import center_window as _impl
        return _impl(self)

    
    def _create_appearance_tab(self):
        """实现见 gui.settings.tab_appearance。"""
        from gui.settings.tab_appearance import build
        build(self)

    def _create_display_tab(self):
        """实现见 gui.settings.tab_display。"""
        from gui.settings.tab_display import build
        build(self)

    def _sync_eew_master_checkbox(self) -> None:
        """同步「地震预警」总开关与有感/强震 TTS 子开关状态。"""
        av = getattr(self, 'audio_vars', {}) or {}
        eew_cb = av.get('tier_eew_cb')
        if eew_cb is None:
            return
        ac = self.config.alert_config
        eew_cb.blockSignals(True)
        eew_cb.setChecked(
            bool(getattr(ac, 'felt_tts_enabled', False))
            and bool(getattr(ac, 'critical_tts_enabled', False))
        )
        eew_cb.blockSignals(False)

    def _apply_tier_cb_from_config(self) -> None:
        """从 Config.alert_config 回填各分级复选框的勾选状态。"""
        av = getattr(self, 'audio_vars', {}) or {}
        ac = self.config.alert_config
        for ui_key, attr in _AUDIO_TIER_TTS:
            cb = av.get(ui_key)
            if cb is not None:
                cb.setChecked(bool(getattr(ac, attr, True)))
        self._sync_eew_master_checkbox()

    def _write_tier_cbs_to_config(self) -> None:
        """将分级复选框当前状态写回 Config.alert_config。"""
        av = getattr(self, 'audio_vars', {}) or {}
        ac = self.config.alert_config
        eew_cb = av.get('tier_eew_cb')
        eew_on = bool(eew_cb.isChecked()) if eew_cb is not None else False
        ac.felt_tts_enabled = eew_on
        ac.critical_tts_enabled = eew_on
        for ui_key, attr in _AUDIO_TIER_TTS:
            cb = av.get(ui_key)
            if cb is not None:
                setattr(ac, attr, bool(cb.isChecked()))

    def _refresh_audio_tab_from_config(self) -> None:
        """实现见 gui.settings.apply_settings。"""
        from gui.settings.apply_settings import refresh_audio_tab_from_config as _impl
        return _impl(self)
    def _create_audio_tab(self):
        """实现见 gui.settings.tab_audio。"""
        from gui.settings.tab_audio import build
        build(self)

    def _save_audio_settings(self) -> None:
        """实现见 gui.settings.apply_settings。"""
        from gui.settings.apply_settings import save_audio_settings as _impl
        return _impl(self)
    def _save_audio_settings_and_persist(self) -> None:
        """保存音频设置并写入磁盘，弹出结果提示。"""
        self._save_audio_settings()
        if self.config.save_config():
            self._clear_settings_dirty()
            show_info(self, "成功", "音频设置已保存")
        else:
            show_warning(self, "错误", "音频设置保存失败")

    def _create_data_source_tab(self):
        """创建数据源设置标签页（实现见 gui.settings.tab_data_source）。"""
        from gui.settings.tab_data_source import build
        build(self)

    def _current_jian_endpoint_from_ui(self) -> str:
        """从设置页读取 Jian 服务器选择模式。"""
        if hasattr(self, "radio_jian_ep_primary") and self.radio_jian_ep_primary.isChecked():
            return JIAN_ENDPOINT_MODE_PRIMARY
        if hasattr(self, "radio_jian_ep_backup") and self.radio_jian_ep_backup.isChecked():
            return JIAN_ENDPOINT_MODE_BACKUP
        return JIAN_ENDPOINT_MODE_AUTO

    def _current_whews_endpoint_mode_from_ui(self) -> str:
        """从设置页单选读取 Whews 服务器选择。"""
        if hasattr(self, "radio_whews_ep_primary") and self.radio_whews_ep_primary.isChecked():
            return WHEWS_ENDPOINT_MODE_PRIMARY
        if hasattr(self, "radio_whews_ep_backup") and self.radio_whews_ep_backup.isChecked():
            return WHEWS_ENDPOINT_MODE_BACKUP
        return WHEWS_ENDPOINT_MODE_AUTO

    def _on_whews_unified_login(self) -> None:
        """实现见 gui.settings.whews_login。"""
        from gui.settings.whews_login import on_whews_unified_login as _impl
        return _impl(self)
    def _current_data_provider_from_ui(self) -> str:
        """从设置页单选框读取当前数据源提供者。"""
        if hasattr(self, "radio_provider_eqsc") and self.radio_provider_eqsc.isChecked():
            return DATA_PROVIDER_EQSC
        if hasattr(self, "radio_provider_capqht") and self.radio_provider_capqht.isChecked():
            return DATA_PROVIDER_CAPQHT
        if hasattr(self, "radio_provider_jian") and self.radio_provider_jian.isChecked():
            return DATA_PROVIDER_JIAN
        if hasattr(self, "radio_provider_whews") and self.radio_provider_whews.isChecked():
            return DATA_PROVIDER_WHEWS
        return DATA_PROVIDER_JIAN

    def _apply_main_provider_connection_flags(self) -> None:
        """
        按顶部主数据源写入连接开关：选中者启用，其余关闭。
        不再依赖面板内单独的 /all 勾选框。
        """
        provider = self._current_data_provider_from_ui()
        self.config.data_provider = provider
        all_url = self.all_source_url
        self.config.enabled_sources[all_url] = False
        self.config.enabled_sources[WHEWS_MASTER_KEY] = False
        self.config.enabled_sources[JIAN_MASTER_KEY] = False
        self.config.enabled_sources[CAPQHT_MASTER_KEY] = False
        self.config.enabled_sources[EQSC_WS_URL] = False
        for u in WHEWS_WS_URLS:
            self.config.enabled_sources[u] = False
        if hasattr(self.config, "_disable_whews_dedicated_endpoints"):
            self.config._disable_whews_dedicated_endpoints()
        if provider == DATA_PROVIDER_WHEWS:
            self.config.enabled_sources[WHEWS_MASTER_KEY] = True
        elif provider == DATA_PROVIDER_CAPQHT:
            self.config.enabled_sources[CAPQHT_MASTER_KEY] = True
        elif provider == DATA_PROVIDER_EQSC:
            self.config.enabled_sources[EQSC_WS_URL] = True
        else:
            self.config.enabled_sources[JIAN_MASTER_KEY] = True

    def _make_http_poll_spinbox(self, url: str) -> QSpinBox:
        """为 HTTP 数据源创建 Get 间隔 SpinBox（最低 1 秒）。"""
        spin = QSpinBox()
        spin.setMinimum(1)  # 轮询间隔下限 1 秒
        spin.setMaximum(2147483647)
        spin.setSuffix(" 秒")
        default_val = self.config.get_http_poll_interval(url)  # 从配置读取当前间隔
        spin.setValue(default_val)
        spin.setToolTip("HTTP 数据源 Get 轮询间隔（秒）")
        _set_widget_style(spin, "font-size: 14px; min-width: 90px;")
        self.http_poll_spinboxes[url] = spin  # 保存引用供保存时写回配置
        return spin

    def _add_http_poll_interval_grid(
        self,
        parent_layout: QVBoxLayout,
        sources: List[Tuple[str, str]],
    ) -> None:
        """实现见 gui.settings.source_actions。"""
        from gui.settings.source_actions import add_http_poll_interval_grid as _impl
        return _impl(self, parent_layout, sources)
    def _add_http_source_row(
        self,
        parent,
        url: str,
        name: str,
        default_value: bool = False,
        status_key: Optional[str] = None,
    ):
        """实现见 gui.settings.source_actions。"""
        from gui.settings.source_actions import add_http_source_row as _impl
        return _impl(self, parent, url, name, default_value, status_key)
    def _add_source_checkbox(
        self,
        parent,
        url,
        name,
        is_all_source=False,
        default_value=False,
        status_key=None,
        status_tooltip="解析状态：已解析 / 未解析",
        status_connected_text="已解析",
        status_disconnected_text="未解析",
        with_poll_interval: bool = False,
    ):
        """实现见 gui.settings.source_actions。"""
        from gui.settings.source_actions import add_source_checkbox as _impl
        return _impl(self, parent, url, name, is_all_source, default_value, status_key, status_tooltip, status_connected_text, status_disconnected_text, with_poll_interval)
    def _toggle_select_all(self):
        """切换全选/恢复默认选中状态"""
        if self._is_all_selected:
            # 当前是全选状态，恢复默认选中
            self._restore_default_selection()
            self._is_all_selected = False
            self.select_all_btn.setText("全选")
        else:
            # 当前是默认状态，全选所有数据源
            self._select_all_sources()
            self._is_all_selected = True
            self.select_all_btn.setText("恢复默认")
        self._update_parse_status_labels()
    
    def _select_all_sources(self):
        """实现见 gui.settings.source_actions。"""
        from gui.settings.source_actions import select_all_sources as _impl
        return _impl(self)
    def _restore_default_selection(self):
        """实现见 gui.settings.source_actions。"""
        from gui.settings.source_actions import restore_default_selection as _impl
        return _impl(self)
    def _create_advanced_tab(self):
        """创建高级设置标签页（实现见 gui.settings.tab_advanced）。"""
        from gui.settings.tab_advanced import build
        build(self)

    def _save_alert_settings(self) -> None:
        from gui.settings.tab_advanced import _save_alert_settings as _impl
        _impl(self)

    def _simulate_alert(self) -> None:
        from gui.settings.tab_advanced import _simulate_alert as _impl
        _impl(self)

    def _save_advanced_settings(self, *args, **kwargs):
        from gui.settings.tab_advanced import _save_advanced_settings as _impl
        return _impl(self, *args, **kwargs)

    def _create_about_tab(self):
        """实现见 gui.settings.tab_about。"""
        from gui.settings.tab_about import build
        build(self)

    def _create_data_source_status_tab(self):
        """实现见 gui.settings.tab_data_source_status。"""
        from gui.settings.tab_data_source_status import build
        build(self)

    def _format_ts(self, *args, **kwargs):
        from gui.settings import tab_data_source_status as _m
        return getattr(_m, '_format_ts')(self, *args, **kwargs)

    def _status_chip_text(self, *args, **kwargs):
        from gui.settings import tab_data_source_status as _m
        return getattr(_m, '_status_chip_text')(self, *args, **kwargs)

    def _status_chip_color(self, *args, **kwargs):
        from gui.settings import tab_data_source_status as _m
        return getattr(_m, '_status_chip_color')(self, *args, **kwargs)

    def _build_health_strip_widget(self, *args, **kwargs):
        from gui.settings import tab_data_source_status as _m
        return getattr(_m, '_build_health_strip_widget')(self, *args, **kwargs)

    @staticmethod
    def _apply_health_bar_style(bar, ok):
        from gui.settings.tab_data_source_status import _apply_health_bar_style as _impl
        return _impl(bar, ok)

    def _refresh_health_strip_bars(self, *args, **kwargs):
        from gui.settings import tab_data_source_status as _m
        return getattr(_m, '_refresh_health_strip_bars')(self, *args, **kwargs)

    def _compact_source_label(self, *args, **kwargs):
        from gui.settings import tab_data_source_status as _m
        return getattr(_m, '_compact_source_label')(self, *args, **kwargs)

    def _compute_health_percent(self, *args, **kwargs):
        from gui.settings import tab_data_source_status as _m
        return getattr(_m, '_compute_health_percent')(self, *args, **kwargs)

    def _clear_status_cards(self, *args, **kwargs):
        from gui.settings import tab_data_source_status as _m
        return getattr(_m, '_clear_status_cards')(self, *args, **kwargs)

    def _create_status_card(self, *args, **kwargs):
        from gui.settings import tab_data_source_status as _m
        return getattr(_m, '_create_status_card')(self, *args, **kwargs)

    def _update_status_card_content(self, *args, **kwargs):
        from gui.settings import tab_data_source_status as _m
        return getattr(_m, '_update_status_card_content')(self, *args, **kwargs)

    def _update_data_source_health_table(self, *args, **kwargs):
        from gui.settings import tab_data_source_status as _m
        return getattr(_m, '_update_data_source_health_table')(self, *args, **kwargs)

    
    def _create_bottom_buttons(self, main_layout):
        """实现见 gui.settings.shell_actions。"""
        from gui.settings.shell_actions import create_bottom_buttons as _impl
        return _impl(self, main_layout)
    def _restart_application(self):
        """实现见 gui.settings.shell_actions。"""
        from gui.settings.shell_actions import restart_application as _impl
        return _impl(self)
    def _restore_default_and_confirm(self):
        """实现见 gui.settings.save_shell。"""
        from gui.settings.save_shell import restore_default_and_confirm as _impl
        return _impl(self)

    def _save_current_tab_settings(self) -> None:
        """实现见 gui.settings.save_shell。"""
        from gui.settings.save_shell import save_current_tab_settings as _impl
        return _impl(self)

    def _apply_data_source_settings_to_config(self) -> None:
        """实现见 gui.settings.apply_settings。"""
        from gui.settings.apply_settings import apply_data_source_settings_to_config as _impl
        return _impl(self)
    def _apply_appearance_settings_to_config(self) -> tuple:
        """实现见 gui.settings.apply_settings。"""
        from gui.settings.apply_settings import apply_appearance_settings_to_config as _impl
        return _impl(self)
    def _apply_advanced_settings_to_config(self, *, show_url_warning: bool = True) -> bool:
        """实现见 gui.settings.apply_settings。"""
        from gui.settings.apply_settings import apply_advanced_settings_to_config as _impl
        return _impl(self, show_url_warning=show_url_warning)
    def _save_all_settings(self, show_success_message: bool = True) -> bool:
        """实现见 gui.settings.save_shell。"""
        from gui.settings.save_shell import save_all_settings as _impl
        return _impl(self, show_success_message)

    def _on_auto_update_check_clicked(self):
        """实现见 gui.settings.save_shell。"""
        from gui.settings.save_shell import on_auto_update_check_clicked as _impl
        return _impl(self)

    def _get_data_source_restart_snapshot(self):
        """实现见 gui.settings.save_shell。"""
        from gui.settings.save_shell import get_data_source_restart_snapshot as _impl
        return _impl(self)

    def _sync_data_source_connection_switches_to_config(self):
        """实现见 gui.settings.apply_settings。"""
        from gui.settings.apply_settings import sync_data_source_connection_switches_to_config as _impl
        return _impl(self)
    def _save_config_with_data_source_toggles(self) -> bool:
        """实现见 gui.settings.save_shell。"""
        from gui.settings.save_shell import save_config_with_data_source_toggles as _impl
        return _impl(self)

    
    def _save_data_source_settings(self):
        """实现见 gui.settings.save_shell。"""
        from gui.settings.save_shell import save_data_source_settings as _impl
        return _impl(self)

    
    def _open_color_picker(self, color_type: str):
        """实现见 gui.settings.save_shell。"""
        from gui.settings.save_shell import open_color_picker as _impl
        return _impl(self, color_type)

    
    def _on_color_selected(self, color_type: str, color: str):
        """实现见 gui.settings.appearance_actions。"""
        from gui.settings.appearance_actions import on_color_selected as _impl
        return _impl(self, color_type, color)
    def _reset_color(self, color_type: str):
        """实现见 gui.settings.appearance_actions。"""
        from gui.settings.appearance_actions import reset_color as _impl
        return _impl(self, color_type)
    def _mark_performance_mode_custom(self) -> None:
        """手动保存单项设置后，标记为不再跟随性能预设。"""
        self.config.gui_config.performance_mode = PERFORMANCE_MODE_CUSTOM
        combo = getattr(self, 'performance_vars', {}) or {}
        widget = combo.get('performance_mode_combo')
        if widget is not None:
            idx = widget.findData(PERFORMANCE_MODE_CUSTOM)
            if idx >= 0:
                widget.setCurrentIndex(idx)

    @staticmethod
    def _backgrounds_dir():
        from pathlib import Path
        return Path.home() / "AppData" / "Roaming" / "subtitl" / "backgrounds"

    def _resolve_custom_background_source(self) -> str:
        """返回保留的原图路径（供再次裁切）；无原图时回退到当前展示图。"""
        from utils.builtin_backgrounds import resolve_background_image_file
        bg_dir = self._backgrounds_dir()
        if bg_dir.is_dir():
            for p in sorted(bg_dir.glob("custom_bg_source.*")):
                if p.is_file():
                    return str(p)
        cur = ""
        if "background_image_path" in getattr(self, "display_vars", {}):
            cur = (self.display_vars["background_image_path"].text() or "").strip()
        if not cur:
            cur = str(getattr(self.config.gui_config, "background_image_path", "") or "").strip()
        return resolve_background_image_file(cur)

    def _subtitle_window_size_for_crop(self):
        """实现见 gui.settings.appearance_actions。"""
        from gui.settings.appearance_actions import subtitle_window_size_for_crop as _impl
        return _impl(self)
    def _crop_background_image(self, src_path: str):
        """弹出裁切对话框，按当前字幕窗口尺寸裁切并缩放到该像素大小；取消返回 None。"""
        from PyQt5.QtCore import Qt

        aw, ah = self._subtitle_window_size_for_crop()
        img = ImageCropDialog.crop_file(self, src_path, aspect_w=aw, aspect_h=ah)
        if img is None or img.isNull():
            return None
        # 输出像素与窗口一致，避免后续铺满时二次取景偏移
        if img.width() != aw or img.height() != ah:
            img = img.scaled(aw, ah, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        if img is None or img.isNull():
            return None
        return img.copy()

    def _store_background_image(
        self,
        src_path: str = "",
        qimage=None,
        keep_source: bool = False,
    ) -> str:
        """实现见 gui.settings.appearance_actions。"""
        from gui.settings.appearance_actions import store_background_image as _impl
        return _impl(self, src_path, qimage, keep_source)
    def _apply_performance_preset(self) -> None:
        """实现见 gui.settings.appearance_actions。"""
        from gui.settings.appearance_actions import apply_performance_preset as _impl
        return _impl(self)
    def _save_display_settings(self):
        """实现见 gui.settings.apply_settings。"""
        from gui.settings.apply_settings import save_display_settings as _impl
        return _impl(self)
    def _save_render_settings(self):
        """实现见 gui.settings.save_shell。"""
        from gui.settings.save_shell import save_render_settings as _impl
        return _impl(self)

    
    def _save_color_settings(self):
        """实现见 gui.settings.save_shell。"""
        from gui.settings.save_shell import save_color_settings as _impl
        return _impl(self)

    def _on_custom_text_return_after_warning_toggled(self, checked: bool, minutes_spin):
        """实现见 gui.settings.save_shell。"""
        from gui.settings.save_shell import on_custom_text_return_after_warning_toggled as _impl
        return _impl(self, checked, minutes_spin)

    
    def _save_appearance_settings(self):
        """实现见 gui.settings.apply_settings。"""
        from gui.settings.apply_settings import save_appearance_settings as _impl
        return _impl(self)
    def update_weather_image(self, weather_data: Dict[str, Any]):
        """实现见 gui.settings.save_shell。"""
        from gui.settings.save_shell import update_weather_image as _impl
        return _impl(self, weather_data)

