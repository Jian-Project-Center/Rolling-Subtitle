#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""WeJet 适配器入口（实现见 adapters.whews）。"""
from __future__ import annotations

from adapters.whews import (  # noqa: F401
    WHEWS_DEDICATED_BOOTSTRAP_PATHS,
    WHEWS_PROVINCIAL_SOURCES,
    WHEWS_SKIP_SOURCES,
    WHEWS_SOURCE_FLAG_FIELD,
    WHEWS_SOURCE_TO_INTERNAL,
    WhewsAdapter,
    normalize_whews_source,
    resolve_whews_internal_source,
)

__all__ = [
    "WhewsAdapter",
    "WHEWS_SKIP_SOURCES",
    "WHEWS_PROVINCIAL_SOURCES",
    "WHEWS_SOURCE_TO_INTERNAL",
    "WHEWS_SOURCE_FLAG_FIELD",
    "WHEWS_DEDICATED_BOOTSTRAP_PATHS",
    "normalize_whews_source",
    "resolve_whews_internal_source",
]
