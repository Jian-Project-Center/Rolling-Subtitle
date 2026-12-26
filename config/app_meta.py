#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""程序版本、更新清单与声明文案（与 URL/业务常量分离）。"""
from __future__ import annotations

APP_VERSION = "2.11.1"

USER_AGENT = f"EarthquakeScroller/{APP_VERSION}"

AUTO_UPDATE_MANIFEST_URL_DEFAULT = (
    "https://gitee.com/jian0786/Rolling-Subtitle/raw/main/update/manifest.json"
)

CHANGELOG_TEXT = """版本 2.11.1

1、Jian Project API删除已下架数据源
2、配置迁移清理对应遗留项；优先级对齐现行公开 /all"""

APP_DECLARATION_TEXT = (
    "本软件依托第三方接口获取数据，内容时效性、准确性不作保证\n"
    "所有参考内容仅作娱乐查阅使用，官方公告为最终标准！\n"
    "严禁盗用、转载及各类商业化牟利使用！\n"
    "本软件为免费开源软件，严禁任何形式的收费行为！"
)
