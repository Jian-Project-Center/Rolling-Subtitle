#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""设置页：WeJet WAuth 浏览器统一登录。"""
from __future__ import annotations

from PyQt5.QtCore import QObject, QThread, pyqtSignal

from utils.logger import get_logger
from gui.qt_light_theme import show_info, show_warning

logger = get_logger()

class _WAuthLoginWorker(QObject):
    """后台执行 WeJet WAuth 浏览器登录，避免卡住设置窗口。"""

    finished = pyqtSignal(object)
    progress = pyqtSignal(str)

    def run(self) -> None:
        """执行浏览器登录流程。"""
        from utils.wauth_login import WAuthLoginResult, login_with_browser

        try:
            result = login_with_browser(
                timeout_seconds=180.0,
                on_status=lambda msg: self.progress.emit(str(msg or "")),
            )
        except Exception as e:
            result = WAuthLoginResult(False, f"登录失败：{e}")
        self.finished.emit(result)



def on_whews_unified_login(win) -> None:
    """打开浏览器完成 WeJet WAuth 统一登录，自动填入 wat_ 令牌。"""
    if getattr(win, "_whews_login_worker", None) is not None:
        show_info(
            win,
            "提示",
            "正在等待浏览器完成登录。\n"
            "请确认浏览器最终跳转到本地回调页：\n"
            "http://127.0.0.1:18765/callback\n"
            "（仅登录 WeJet 个人中心不算完成统一登录）",
        )
        return
    btn = getattr(win, "whews_login_btn", None)
    status = getattr(win, "whews_login_status", None)
    if btn is not None:
        btn.setEnabled(False)
    if status is not None:
        status.setText("正在打开浏览器，请在网页中完成登录…")

    thread = QThread(win)
    worker = _WAuthLoginWorker()
    worker.moveToThread(thread)
    thread.started.connect(worker.run)

    def _on_progress(msg: str) -> None:
        if status is not None and msg:
            status.setText(msg)

    def _on_finished(result) -> None:
        """登录结束后回填令牌；线程退出由 finished 信号链清理。"""
        try:
            if btn is not None:
                btn.setEnabled(True)
            ok = bool(getattr(result, "ok", False))
            message = str(getattr(result, "message", "") or "")
            token = str(getattr(result, "api_token", "") or "").strip()
            if status is not None:
                status.setText(message)
            if ok and token and hasattr(win, "whews_token_entry"):
                win.whews_token_entry.setText(token)
                win.config.ws_config.whews_token = token
                # 登录成功后立即落盘，避免用户只点保存但令牌尚未回填
                saved = False
                try:
                    saved = bool(win.config.save_config())
                except Exception as e:
                    logger.warning(f"统一登录后自动保存令牌失败: {e}")
                if saved:
                    win._clear_settings_dirty()
                    try:
                        win.config._notify_config_changed()
                    except Exception:
                        pass
                    if status is not None:
                        status.setText(f"{message}（令牌已自动保存）")
                    show_info(
                        win,
                        "成功",
                        f"{message}\n令牌已写入并保存；将主数据源选为 WeJet 并保存后即可生效。",
                    )
                else:
                    win._mark_settings_dirty()
                    show_info(
                        win,
                        "成功",
                        f"{message}\n令牌已填入，但自动保存失败，请再点一次「保存」。",
                    )
            elif not ok:
                show_warning(
                    win,
                    "登录失败",
                    message
                    + "\n\n若提示 redirect_uri 无效，请在 WAuth 开发者后台为本应用登记：\n"
                    "http://127.0.0.1:18765/callback",
                )
        finally:
            win._whews_login_worker = None
            win._whews_login_thread = None

    worker.progress.connect(_on_progress)
    worker.finished.connect(_on_finished)
    worker.finished.connect(thread.quit)
    thread.finished.connect(worker.deleteLater)
    thread.finished.connect(thread.deleteLater)
    win._whews_login_worker = worker
    win._whews_login_thread = thread
    thread.start()


