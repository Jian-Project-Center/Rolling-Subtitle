#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""设置页：底栏按钮与应用重启。"""
from __future__ import annotations

import os
import sys

from PyQt5.QtWidgets import QWidget, QHBoxLayout, QPushButton, QCheckBox

from utils.logger import get_logger
from utils.resource_path import get_executable_path
from gui.qt_light_theme import show_warning
from gui.settings.ui_chrome import (
    _set_widget_style, STYLE_SECONDARY_BTN, STYLE_SAVE_BTN, STYLE_CANCEL_BTN,
    STYLE_CHECKBOX_SMALL,
)

logger = get_logger()

def create_bottom_buttons(win, main_layout):
    """创建底部按钮区域"""
    button_frame = QWidget()
    button_layout = QHBoxLayout(button_frame)
    button_layout.setContentsMargins(0, 2, 0, 0)
    button_layout.setSpacing(6)
    
    restore_btn = QPushButton("恢复默认")
    _set_widget_style(restore_btn, STYLE_SECONDARY_BTN)
    restore_btn.clicked.connect(win._restore_default_and_confirm)
    button_layout.addWidget(restore_btn)
    
    button_layout.addStretch(1)

    win.auto_save_settings_cb = QCheckBox("自动保存")
    win.auto_save_settings_cb.setChecked(
        getattr(win.config.gui_config, "auto_save_settings", False)
    )
    win.auto_save_settings_cb.setToolTip(
        "修改后约 0.8 秒自动写入配置；关闭窗口时不再询问是否保存。"
    )
    _set_widget_style(win.auto_save_settings_cb, STYLE_CHECKBOX_SMALL)
    button_layout.addWidget(win.auto_save_settings_cb)

    save_tab_btn = QPushButton("保存当前页")
    _set_widget_style(save_tab_btn, STYLE_SECONDARY_BTN)
    save_tab_btn.clicked.connect(win._save_current_tab_settings)
    button_layout.addWidget(save_tab_btn)

    save_all_btn = QPushButton("保存全部")
    _set_widget_style(save_all_btn, STYLE_SAVE_BTN)
    save_all_btn.clicked.connect(lambda: win._save_all_settings())
    button_layout.addWidget(save_all_btn)
    
    cancel_btn = QPushButton("取消")
    _set_widget_style(cancel_btn, STYLE_CANCEL_BTN)
    cancel_btn.clicked.connect(win._on_cancel_clicked)
    button_layout.addWidget(cancel_btn)
    
    main_layout.addWidget(button_frame)
    

def restart_application(win):
    """重启应用程序。exe 下通过延迟或批处理先退出再启动新进程，避免 PyInstaller 解压冲突。"""
    import subprocess
    from PyQt5.QtWidgets import QApplication
    from PyQt5.QtCore import QTimer
    try:
        exe_path = get_executable_path()
        if getattr(sys, 'frozen', False):
            # 打包后的 exe：先退出，再由批处理延迟启动新进程，避免与当前进程共用解压目录
            args = sys.argv[1:]
            try:
                import tempfile
                fd, bat_path = tempfile.mkstemp(suffix=".bat", prefix="restart_")
                os.close(fd)
                # Windows 下 cmd 按系统 ANSI(如 GBK) 解析 .bat，用 gbk 写入以便中文路径正确
                bat_encoding = "gbk" if os.name == "nt" else "utf-8"
                exe_dir = os.path.dirname(exe_path)
                with open(bat_path, "w", encoding=bat_encoding) as f:
                    f.write("@echo off\n")
                    f.write("ping 127.0.0.1 -n 3 > nul\n")  # 约 2 秒延迟
                    # 先切换到 exe 所在目录再启动，便于 onedir 下新进程正确找到同目录的 python313.dll 等
                    f.write(f'cd /d "{exe_dir}"\n')
                    arg_str = " ".join(f'"{a}"' for a in args)
                    f.write(f'start "" "{exe_path}" {arg_str}\n')
                    f.write("del \"%~f0\"\n")  # 批处理删除自身
                # 分离方式启动批处理，当前进程退出后批处理仍会执行
                subprocess.Popen(
                    ["cmd", "/c", bat_path],
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0,
                )
            except Exception as e:
                logger.warning(f"批处理重启失败，改用延迟 Popen: {e}")
                exe_dir = os.path.dirname(exe_path)
                def _delayed_start():
                    """批处理重启失败时的兜底：延迟启动新进程后退出。"""
                    try:
                        subprocess.Popen(
                            [exe_path] + sys.argv[1:],
                            cwd=exe_dir if exe_dir else None,
                        )
                    except Exception as e2:
                        logger.error(f"延迟启动失败: {e2}")
                    QApplication.instance().quit()
                QTimer.singleShot(2500, _delayed_start)
                return
            QApplication.instance().quit()
            return
        # Python 脚本：直接启动新进程并退出（解释器用 sys.executable，脚本用 exe_path 即 argv[0]）
        subprocess.Popen([sys.executable, exe_path] + sys.argv[1:])
        QApplication.instance().quit()
    except Exception as e:
        logger.error(f"重启应用程序失败: {e}")
        show_warning(
            win, "错误",
            f"无法自动重启程序：{e}\n\n请手动关闭程序后重新打开以使设置生效。"
        )
    
