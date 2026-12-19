#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""WeJet 适配器包。"""
from adapters.whews.adapter import WhewsAdapter
from adapters.whews.helpers import (
    WHEWS_DEDICATED_BOOTSTRAP_PATHS,
    WHEWS_PROVINCIAL_SOURCES,
    WHEWS_SKIP_SOURCES,
    WHEWS_SOURCE_FLAG_FIELD,
    WHEWS_SOURCE_TO_INTERNAL,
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
