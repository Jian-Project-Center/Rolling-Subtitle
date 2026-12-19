#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""兼容旧导入：from gui.settings_window import SettingsWindow。"""
from gui.settings.window import (  # noqa: F401
    SettingsWindow,
    prefetch_settings_assets,
    _set_widget_style,
)
