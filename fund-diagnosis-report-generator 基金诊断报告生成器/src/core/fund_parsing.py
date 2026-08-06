# -*- coding: utf-8 -*-
"""基金列表解析 / Token 规范化 等纯逻辑函数。

从 GUI 模块抽离出来, 让它不依赖 tkinter / customtkinter,
这样无 GUI 环境的 CI 和后端逻辑都能直接 import 并测试。
GUI 模块再 re-export 这些函数, 保持向后兼容。
"""
from __future__ import annotations

import json
import re


def parse_fund_list(text: str) -> list[tuple[str, str]]:
    """把 "014199:10,016755:20" 形式的文本解析成 [(code, value), ...]。

    兼容中英文逗号 / 换行 / 全角冒号; 缺省 value 为 "10"。
    """
    funds: list[tuple[str, str]] = []
    normalized = text.replace("，", ",").replace("\n", ",")
    for chunk in normalized.split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        if ":" in chunk:
            code, value = chunk.split(":", 1)
        elif "：" in chunk:
            code, value = chunk.split("：", 1)
        else:
            code, value = chunk, "10"
        code = code.strip()
        value = value.strip() or "10"
        if code:
            funds.append((code, value))
    return funds


def normalize_token(text: str) -> str:
    """从用户粘贴的文本中提取纯 Token。

    支持纯 token / JSON({"token":..} 或 {"access_token":..}) / key:value 形式。
    注意: 正则要求 key:value 的值用引号包裹才提取(安全设计, 避免误提取)。
    """
    token = text.strip()
    if not token:
        return ""
    try:
        parsed = json.loads(token)
        if isinstance(parsed, dict):
            return str(parsed.get("token") or parsed.get("access_token") or "").strip()
        if isinstance(parsed, str):
            return parsed.strip()
    except json.JSONDecodeError:
        pass
    match = re.search(r'["\']?(?:token|access_token)["\']?\s*[:=]\s*["\']([^"\']+)["\']', token, re.I)
    if match:
        return match.group(1).strip()
    return token.strip().strip('"').strip("'").strip()
