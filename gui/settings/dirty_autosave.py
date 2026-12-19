#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""设置窗：脏标记与自动保存。"""
from __future__ import annotations

from PyQt5.QtWidgets import (
    QAbstractButton,
    QSpinBox,
    QDoubleSpinBox,
    QComboBox,
    QLineEdit,
    QPlainTextEdit,
    QSlider,
)

from utils.logger import get_logger

logger = get_logger()

def is_auto_save_enabled(win):
    """是否启用了「修改后自动保存」。"""
    cb = getattr(win, "auto_save_settings_cb", None)
    if cb is not None:
        return cb.isChecked()
    return getattr(win.config.gui_config, "auto_save_settings", False)
def mark_settings_dirty(win, *_args):
    """标记当前有未保存修改；若开启自动保存则调度延迟写入。"""
    win._settings_dirty = True
    if win._is_auto_save_enabled():
        win._schedule_auto_save()
def schedule_auto_save(win):
    """启动或重启自动保存防抖定时器。"""
    if getattr(win, "_auto_save_running", False):
        return
    timer = getattr(win, "_auto_save_timer", None)
    if timer is not None:
        timer.start()
def perform_auto_save(win):
    """定时器回调：在启用自动保存且有脏数据时静默保存全部设置。"""
    if not getattr(win, "_settings_dirty", False):
        return
    if not win._is_auto_save_enabled():
        return
    win._auto_save_running = True
    try:
        win._save_all_settings(show_success_message=False)
    finally:
        win._auto_save_running = False
def clear_settings_dirty(win):
    """清除未保存标记（保存成功或用户放弃修改后调用）。"""
    win._settings_dirty = False
def wire_dirty_tracking(win):
    """用户修改任意控件时标记为未保存。"""
    def _mark(*_a):
        """任意控件变更时标记设置页为脏。"""
        win._mark_settings_dirty()

    for w in win.findChildren(QAbstractButton):
        if w.isCheckable():
            w.toggled.connect(_mark)
    for w in win.findChildren(QSpinBox):
        w.valueChanged.connect(_mark)
    for w in win.findChildren(QDoubleSpinBox):
        w.valueChanged.connect(_mark)
    for w in win.findChildren(QComboBox):
        w.currentIndexChanged.connect(_mark)
    for w in win.findChildren(QLineEdit):
        w.textChanged.connect(_mark)
    for w in win.findChildren(QPlainTextEdit):
        w.textChanged.connect(_mark)
    for w in win.findChildren(QSlider):
        w.valueChanged.connect(_mark)
