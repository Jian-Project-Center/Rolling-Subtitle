#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""配置包：兼容旧 `from config import …`。"""
from __future__ import annotations

from config.app_meta import *  # noqa: F403
from config.constants import *  # noqa: F403
from config.providers import *  # noqa: F403
from config.schema import (  # noqa: F401
    GUIConfig,
    MessageConfig,
    AlertConfig,
    WebSocketConfig,
    TranslationConfig,
    LogConfig,
)
from config.app_config import Config

__all__ = [name for name in globals() if not name.startswith("_")]
