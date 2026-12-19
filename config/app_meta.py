#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""程序版本、更新清单与声明文案（与 URL/业务常量分离）。"""
from __future__ import annotations

APP_VERSION = "2.11.0"

USER_AGENT = f"EarthquakeScroller/{APP_VERSION}"

AUTO_UPDATE_MANIFEST_URL_DEFAULT = (
    "https://gitee.com/jian0786/Rolling-Subtitle/raw/main/update/manifest.json"
)

CHANGELOG_TEXT = """版本 2.11.0

1、新增CAPQHT API
2、WeJet 移除鉴权，并移除部分已下架数据源
3、Wolfx 新增 JMA 海啸信息与南海海槽/北海道三陆情报
4、EQSC 适配 wss://equake.top/v1 与 authenticate 鉴权格式
5、Jian Project 删除已下架数据源
6、同步设置项、迁移旧 EQSC 地址与相关清理
7、NowQuake 烈度速报更新
8、消息过滤去掉速报最低震级与关注区域过滤
9、修复一直停在加载提示
10、WeJet 支持自动切换主/备服务器"""

APP_DECLARATION_TEXT = (
    "本软件依托第三方接口获取数据，内容时效性、准确性不作保证\n"
    "所有参考内容仅作娱乐查阅使用，官方公告为最终标准！\n"
    "严禁盗用、转载及各类商业化牟利使用！\n"
    "本软件为免费开源软件，严禁任何形式的收费行为！"
)
