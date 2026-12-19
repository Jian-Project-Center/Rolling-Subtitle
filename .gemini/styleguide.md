# Rolling Subtitle · Gemini 审查风格指南

本仓库是 Windows 桌面端「地震情报实况栏」（PyQt5）。审查时请按下列纪律，不要建议换栈或大推倒。

## 硬约束

1. **行为不变优先**：字幕文案、数据源互斥、融合/鉴权优先级禁止「顺手改产品语义」。
2. **单文件**：软上限约 500 行，硬警告约 800 行；新功能禁止再堆进神文件。
3. **只维护现有栈**：禁止建议迁到 Tauri / Electron / Qt6 等。
4. **配置入口**：对外保持 `from config import …`；实现落在 `config/` 包（`constants` / `providers` / `migrate` / `persist` / `app_meta` / `schema`）。
5. **禁止无中生有数据**：上游缺失字段不要用 0/空串/猜测值补全。
6. **测试**：改互斥、URL 规范化、文案/解析纯函数时，优先要求或补充 `tests/` 下 pytest。

## 架构落点

| 能力 | 应落目录 |
|------|----------|
| 设置页 | `gui/settings/` |
| 消息缓冲 | `gui/messages/` |
| 滚动绘制 | `gui/scrolling/`、`gui/scrolling_text.py`（壳） |
| WebSocket | `data_sources/ws_*.py`、`websocket_manager.py`（薄编排） |
| 字幕模板 | `utils/formatters/`、`message_processor.py`（分发） |
| TTS | `utils/tts_alert/` |
| WeJet 适配 | `adapters/whews/`（入口 `whews_adapter.py` shim） |

## 审查重点

- 循环导入、委托壳空转、死兼容代码。
- 过宽的 `except Exception` 与无必要的 `sys.path.insert`。
- 把业务逻辑塞回 `main_window` / 巨型 adapter 单文件。
- 密钥、`credentials.json`、本机路径写入仓库。

更完整方案见 `docs/降屎山优化.md`。
