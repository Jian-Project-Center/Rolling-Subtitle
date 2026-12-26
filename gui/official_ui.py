#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""主窗：官方通知弹窗、通知中心、更新日志。"""
from __future__ import annotations

from PyQt5.QtWidgets import (
    QDialog, QLabel, QScrollArea, QPushButton, QFrame, QVBoxLayout, QHBoxLayout, QWidget,
)
from PyQt5.QtCore import Qt, QTimer

from config import APP_VERSION, CHANGELOG_TEXT, APP_DECLARATION_TEXT
from utils.logger import get_logger
from utils.official_notice import type_label as notice_type_label
from gui.qt_light_theme import apply_light_palette, light_dialog_stylesheet, LIGHT_SCROLLBAR_QSS

logger = get_logger()

def show_next_notice_popup(win):
    """弹出下一条未读官方通知（同时只开一个）。"""
    if win._notice_popup_open:
        return
    item = win.official_notices.pop_popup()
    if not item:
        return
    win._notice_popup_open = True
    try:
        dlg = QDialog(win)
        dlg.setWindowTitle(f"{notice_type_label(item.get('type', ''))} · {item.get('title', '')}")
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setWindowFlags(dlg.windowFlags() | Qt.WindowStaysOnTopHint)
        apply_light_palette(dlg, "#f5f5f5", "#333333")
        dlg.setStyleSheet(light_dialog_stylesheet("#f5f5f5") + LIGHT_SCROLLBAR_QSS)
        layout = QVBoxLayout(dlg)
        layout.setSpacing(10)
        layout.setContentsMargins(20, 16, 20, 14)
        meta = QLabel(str(item.get("created_at") or ""))
        meta.setStyleSheet("color:#888;font-size:12px;background:#f5f5f5;")
        layout.addWidget(meta)
        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidgetResizable(True)
        body = QLabel(str(item.get("content") or ""))
        body.setWordWrap(True)
        body.setTextInteractionFlags(Qt.TextSelectableByMouse)
        body.setStyleSheet(
            "font-size:14px;color:#333;line-height:1.6;padding:4px;background:#f5f5f5;"
        )
        scroll.setWidget(body)
        scroll.setMinimumHeight(120)
        scroll.setMaximumHeight(260)
        layout.addWidget(scroll)
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        ok_btn = QPushButton("知道了")
        ok_btn.setMinimumWidth(96)
        ok_btn.setMinimumHeight(34)
        ok_btn.setStyleSheet("""
            QPushButton { background-color: #4A90E2; color: white; border: none; border-radius: 4px; font-size: 14px; }
            QPushButton:hover { background-color: #357ABD; }
        """)
        ok_btn.clicked.connect(dlg.accept)
        btn_row.addWidget(ok_btn)
        btn_row.addStretch()
        layout.addLayout(btn_row)
        dlg.setMinimumWidth(360)
        dlg.adjustSize()
        dlg.exec_()
        win.official_notices.mark_read(int(item["id"]))
    except Exception as e:
        logger.error(f"显示官方通知弹窗失败: {e}")
    finally:
        win._notice_popup_open = False
        # 连续弹出队列中下一条
        QTimer.singleShot(80, win._show_next_notice_popup)


def open_notice_center(win):
    """打开通知中心列表对话框。"""
    try:
        dlg = QDialog(win)
        dlg.setWindowTitle("通知中心")
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setWindowFlags(dlg.windowFlags() | Qt.WindowStaysOnTopHint)
        apply_light_palette(dlg, "#f5f5f5", "#333333")
        dlg.setStyleSheet(light_dialog_stylesheet("#f5f5f5") + LIGHT_SCROLLBAR_QSS)
        layout = QVBoxLayout(dlg)
        layout.setContentsMargins(16, 14, 16, 12)
        layout.setSpacing(10)
        unread = win.official_notices.unread_count()
        head = QLabel(f"未读 {unread} 条 · 每 15 秒自动同步")
        head.setStyleSheet("color:#666;font-size:12px;background:#f5f5f5;")
        layout.addWidget(head)
        toolbar = QHBoxLayout()
        mark_all = QPushButton("全部标为已读")
        mark_all.setEnabled(unread > 0)
        refresh_btn = QPushButton("立即刷新")
        toolbar.addWidget(mark_all)
        toolbar.addWidget(refresh_btn)
        toolbar.addStretch()
        layout.addLayout(toolbar)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        host = QWidget()
        host_layout = QVBoxLayout(host)
        host_layout.setSpacing(8)
        host_layout.setContentsMargins(0, 0, 4, 0)

        def rebuild():
            while host_layout.count():
                item = host_layout.takeAt(0)
                w = item.widget()
                if w is not None:
                    w.deleteLater()
            cur = win.official_notices.snapshot()
            if not cur:
                empty = QLabel("暂无通知")
                empty.setStyleSheet("color:#888;font-size:13px;padding:12px;background:#f5f5f5;")
                host_layout.addWidget(empty)
            for n in cur:
                card = QFrame()
                is_unread = not win.official_notices.is_read(int(n["id"]))
                card.setStyleSheet(
                    "QFrame{background:%s;border:1px solid #e5e5e5;border-radius:8px;}"
                    % ("#FFF8E7" if is_unread else "#ffffff")
                )
                cl = QVBoxLayout(card)
                cl.setContentsMargins(12, 10, 12, 10)
                row = QHBoxLayout()
                tag = QLabel(notice_type_label(n.get("type", "")))
                tag.setStyleSheet("color:#D97706;font-size:11px;font-weight:600;")
                row.addWidget(tag)
                if is_unread:
                    u = QLabel("未读")
                    u.setStyleSheet("color:#EF4444;font-size:11px;font-weight:700;")
                    row.addWidget(u)
                row.addStretch()
                ts = QLabel(str(n.get("created_at") or ""))
                ts.setStyleSheet("color:#999;font-size:11px;")
                row.addWidget(ts)
                cl.addLayout(row)
                title = QLabel(str(n.get("title") or ""))
                title.setStyleSheet("font-size:14px;font-weight:700;color:#222;")
                title.setWordWrap(True)
                cl.addWidget(title)
                body = QLabel(str(n.get("content") or ""))
                body.setWordWrap(True)
                body.setTextInteractionFlags(Qt.TextSelectableByMouse)
                body.setStyleSheet("font-size:13px;color:#444;line-height:1.5;")
                cl.addWidget(body)
                if is_unread:
                    btn = QPushButton("标为已读")
                    nid = int(n["id"])

                    def _mark(checked=False, _id=nid):
                        win.official_notices.mark_read(_id)
                        rebuild()
                        win._on_official_notice_updated()

                    btn.clicked.connect(_mark)
                    cl.addWidget(btn, 0, Qt.AlignLeft)
                host_layout.addWidget(card)
            host_layout.addStretch()
            mark_all.setEnabled(win.official_notices.unread_count() > 0)
            head.setText(
                f"未读 {win.official_notices.unread_count()} 条 · 每 15 秒自动同步"
            )

        mark_all.clicked.connect(
            lambda: (
                win.official_notices.mark_all_read(),
                rebuild(),
                win._on_official_notice_updated(),
            )
        )
        refresh_btn.clicked.connect(win._poll_official_notices)
        rebuild()
        scroll.setWidget(host)
        layout.addWidget(scroll)
        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(dlg.accept)
        layout.addWidget(close_btn, 0, Qt.AlignRight)
        dlg.resize(480, 520)
        dlg.exec_()
    except Exception as e:
        logger.error(f"打开通知中心失败: {e}")


def show_changelog_if_needed(win):
    """若当前版本未读过更新说明，则弹窗展示一次，关闭后记录已读版本并保存配置"""
    try:
        last_seen = getattr(win.config.gui_config, 'last_seen_changelog_version', '') or ''
        if last_seen == APP_VERSION:
            return
        dlg = QDialog(win)
        dlg.setWindowTitle("更新说明")
        # 使用窗口级模态，避免无父级 ApplicationModal 造成主窗口标题栏按钮灰化不可点
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setWindowFlags(dlg.windowFlags() | Qt.WindowStaysOnTopHint)
        dlg.setMinimumWidth(300)
        # 主窗口常为纯黑背景；Win 深色主题下子对话框易继承深色调色板。
        apply_light_palette(dlg, "#f5f5f5", "#333333")
        dlg.setStyleSheet(
            light_dialog_stylesheet("#f5f5f5")
            + LIGHT_SCROLLBAR_QSS
        )
        layout = QVBoxLayout(dlg)
        layout.setSpacing(12)
        layout.setContentsMargins(22, 16, 22, 14)
        title = QLabel(f"更新说明  v{APP_VERSION}")
        title.setStyleSheet(
            "font-size: 18px; font-weight: bold; color: #333333; padding-bottom: 2px; "
            "background-color: #f5f5f5;"
        )
        layout.addWidget(title)
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setFrameShadow(QFrame.Sunken)
        line.setStyleSheet("background-color: #e0e0e0; max-height: 1px;")
        layout.addWidget(line)
        declaration = QLabel(APP_DECLARATION_TEXT)
        declaration.setWordWrap(True)
        declaration.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        declaration.setTextInteractionFlags(Qt.TextSelectableByMouse)
        declaration.setStyleSheet(
            "color: #B22222; font-weight: bold; font-size: 15px; "
            "line-height: 1.55; padding: 8px 0 4px 0; margin: 0; background-color: #f5f5f5;"
        )
        layout.addWidget(declaration)
        sep_line = QFrame()
        sep_line.setFrameShape(QFrame.HLine)
        sep_line.setFrameShadow(QFrame.Sunken)
        sep_line.setStyleSheet("background-color: #e0e0e0; max-height: 1px;")
        layout.addWidget(sep_line)
        scroll = QScrollArea()
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.NoFrame)
        content = QLabel(CHANGELOG_TEXT)
        content.setWordWrap(True)
        content.setStyleSheet(
            "font-size: 15px; color: #333333; line-height: 1.7; padding: 8px 2px; background-color: #f5f5f5;"
        )
        content.setTextInteractionFlags(Qt.TextSelectableByMouse)
        scroll.setWidget(content)
        layout.addWidget(scroll)
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        ok_btn = QPushButton("确定")
        ok_btn.setMinimumWidth(96)
        ok_btn.setMinimumHeight(36)
        ok_btn.setStyleSheet("""
            QPushButton { background-color: #4A90E2; color: white; border: none; border-radius: 4px; font-size: 14px; }
            QPushButton:hover { background-color: #357ABD; }
            QPushButton:pressed { background-color: #2E5F8F; }
        """)
        ok_btn.clicked.connect(dlg.accept)
        btn_layout.addWidget(ok_btn)
        btn_layout.addStretch()
        layout.addLayout(btn_layout)
        # 按 CHANGELOG 正文与主窗所在屏可用区域动态决定宽度与滚动区高度
        from utils.screen_geometry import available_geometry_for
        geo = available_geometry_for(widget=win)
        dialog_w = min(560, max(360, geo.width() - 48))
        m = layout.contentsMargins()
        inner_w = max(280, dialog_w - m.left() - m.right())
        declaration.setFixedWidth(inner_w)
        declaration.adjustSize()
        _dh = declaration.sizeHint().height()
        if _dh > 0:
            declaration.setMaximumHeight(_dh)
        content.setFixedWidth(inner_w)
        scroll.setWidgetResizable(False)
        content.adjustSize()
        changelog_need_h = content.sizeHint().height()
        max_changelog_h = max(180, int(geo.height() * 0.45))
        scroll_h = min(changelog_need_h + 16, max_changelog_h)
        scroll_h = max(scroll_h, min(96, changelog_need_h + 16))
        scroll.setFixedHeight(scroll_h)
        dlg.setFixedWidth(dialog_w)
        dlg.adjustSize()
        max_dlg_h = int(geo.height() * 0.92)
        if dlg.height() > max_dlg_h:
            shrink = dlg.height() - max_dlg_h + 8
            scroll_h = max(100, scroll_h - shrink)
            scroll.setFixedHeight(scroll_h)
            dlg.adjustSize()

        try:
            from utils.screen_geometry import center_top_left_on_screen
            nx, ny = center_top_left_on_screen(dlg.width(), dlg.height(), geo)
            dlg.move(nx, ny)
        except Exception:
            pass

        dlg.exec_()
        win.config.gui_config.last_seen_changelog_version = APP_VERSION
        win.config.save_config()
        logger.debug(f"已记录更新说明已读版本: {APP_VERSION}")
    except Exception as e:
        logger.error(f"显示更新说明失败: {e}")
    
