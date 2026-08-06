#!/usr/bin/env python3
"""Small read-only CLI adapter for iFinD SDK and iFinD MCP."""

from __future__ import annotations

import argparse
import importlib
import io
import json
import os
import sys
from datetime import date
from pathlib import Path
from typing import Any


if os.name == "nt":
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(encoding="utf-8", errors="replace")


DEFAULT_SDK_PATH = Path(
    r"D:\codex\skill\ifind-sdk-runtime\THSDataInterface_Windows\bin\x64"
)
DEFAULT_MCP_SERVERS = {
    "stock": "https://api-mcp.51ifind.com:8643/ds-mcp-servers/hexin-ifind-ds-stock-mcp",
    "index": "https://api-mcp.51ifind.com:8643/ds-mcp-servers/hexin-ifind-ds-index-mcp",
}


def normalize_date(value: str | None) -> str | None:
    if value and len(value) == 8 and value.isdigit():
        return f"{value[:4]}-{value[4:6]}-{value[6:]}"
    return value


def jsonable(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if hasattr(value, "errorcode") and hasattr(value, "data"):
        return {
            "errorcode": getattr(value, "errorcode", None),
            "errmsg": getattr(value, "errmsg", ""),
            "data": jsonable(getattr(value, "data", None)),
        }
    if hasattr(value, "to_dict"):
        try:
            return value.to_dict(orient="records")
        except TypeError:
            return value.to_dict()
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    return str(value)


def emit(value: Any, output_format: str) -> None:
    value = jsonable(value)
    if output_format == "json":
        print(json.dumps(value, ensure_ascii=False, indent=2, default=str))
        return
    if isinstance(value, list) and value and all(isinstance(x, dict) for x in value):
        keys = list(dict.fromkeys(k for row in value for k in row))
        print("\t".join(keys))
        for row in value:
            print("\t".join(str(row.get(k, "")) for k in keys))
        return
    if isinstance(value, dict) and "tables" in value:
        emit(value["tables"], output_format)
        return
    print(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str))


def load_sdk():
    sdk_path = Path(os.getenv("IFIND_SDK_PATH", str(DEFAULT_SDK_PATH)))
    if not sdk_path.exists():
        raise RuntimeError(f"找不到 iFinD SDK 目录: {sdk_path}")
    if str(sdk_path) not in sys.path:
        sys.path.insert(0, str(sdk_path))
    try:
        # The vendor module prints its .pth path during import; keep CLI output clean.
        with io.StringIO() as sink:
            old_stdout = sys.stdout
            sys.stdout = sink
            try:
                return importlib.import_module("iFinDPy")
            finally:
                sys.stdout = old_stdout
    except Exception as exc:
        raise RuntimeError(
            "iFinD SDK 加载失败。请先运行 SDK 自带的 installiFinDPy.py，"
            f"并确认 IFIND_SDK_PATH 正确。原始错误: {exc}"
        ) from exc


def sdk_login(api):
    username = os.getenv("IFIND_USERNAME")
    password = os.getenv("IFIND_PASSWORD")
    if not username or not password:
        raise RuntimeError(
            "SDK 取数需要本机环境变量 IFIND_USERNAME 和 IFIND_PASSWORD；"
            "不要把密码写入命令行或 Skill 文件。"
        )
    result = api.THS_iFinDLogin(username, password)
    if result not in (0, -201):
        detail = ""
        try:
            detail = str(api.THS_GetErrorInfo(result))
        except Exception:
            pass
        raise RuntimeError(f"iFinD 登录失败，返回码 {result}。{detail}")


def ensure_sdk_success(value: Any) -> Any:
    errorcode = getattr(value, "errorcode", 0)
    if errorcode:
        raise RuntimeError(
            f"iFinD 查询失败，返回码 {errorcode}: {getattr(value, 'errmsg', '')}"
        )
    return value


def sdk_data_empty(value: Any) -> bool:
    data = getattr(value, "data", None)
    if data is None:
        return True
    if hasattr(data, "empty"):
        return bool(data.empty)
    return isinstance(data, (list, tuple, dict, str)) and len(data) == 0


def limit_sdk_rows(value: Any, limit: int | None) -> Any:
    if not limit:
        return value
    data = getattr(value, "data", None)
    if hasattr(data, "head"):
        value.data = data.head(limit)
    elif isinstance(data, list):
        value.data = data[:limit]
    return value


def sdk_query(args):
    api = load_sdk()
    sdk_login(api)
    try:
        if args.command == "eod":
            indicators = args.indicators or (
                "preClose;open;high;low;close;change;changeRatio;volume;amount;turnoverRatio"
            )
            params = args.params or "Interval:D,CPS:1,Fill:Previous"
            return ensure_sdk_success(
                api.THS_HQ(
                    args.code,
                    indicators,
                    params,
                    normalize_date(args.start),
                    normalize_date(args.end),
                    "format:dataframe",
                )
            )
        if args.command == "finance":
            if not args.indicators:
                period = f" {normalize_date(args.period)}" if args.period else " 最新报告期"
                return ensure_sdk_success(
                    api.THS_WC(
                        f"{args.code}{period} ROE ROA EPS 毛利率 净利率 资产负债率",
                        "stock",
                        "format:dataframe",
                    )
                )
            return ensure_sdk_success(
                api.THS_BD(args.code, args.indicators, args.params or "", "format:dataframe")
            )
        if args.command == "moneyflow":
            indicators = args.indicators or "inflow;outflow;netInflow;netInflowRatio"
            params = args.params or "Interval:D,CPS:1,Fill:Previous"
            start = normalize_date(args.start)
            end = normalize_date(args.end)
            result = ensure_sdk_success(
                api.THS_HQ(args.code, indicators, params, start, end, "format:dataframe")
            )
            if sdk_data_empty(result):
                result = ensure_sdk_success(
                    api.THS_WC(
                        f"{args.code} {start}至{end} 资金流向",
                        "stock",
                        "format:dataframe",
                    )
                )
            return result
        if args.command == "index":
            query_date = normalize_date(args.date) or date.today().isoformat()
            return limit_sdk_rows(ensure_sdk_success(
                api.THS_DP(
                    "index",
                    f"{query_date};{args.code}",
                    "date:Y,thscode:Y,security_name:Y",
                    "format:dataframe",
                )
            ), args.top)
        if args.command == "code":
            return limit_sdk_rows(
                ensure_sdk_success(api.THS_WC(args.keyword, "stock", "format:dataframe")),
                args.limit,
            )
        if args.command in ("income", "balance", "cashflow"):
            period = normalize_date(args.period) if args.period else "最新报告期"
            fields = {
                "income": "利润表 营业收入 营业利润 净利润",
                "balance": "资产负债表 资产总计 负债合计 股东权益",
                "cashflow": (
                    "现金流量表 经营活动产生的现金流量净额 "
                    "投资活动产生的现金流量净额 筹资活动产生的现金流量净额"
                ),
            }[args.command]
            return ensure_sdk_success(
                api.THS_WC(f"{args.code} {period} {fields}", "stock", "format:dataframe")
            )
        if args.command == "indexinfo":
            subject = " ".join(
                value
                for value in (args.code, args.name, args.publisher, args.index_type, args.market)
                if value
            )
            return limit_sdk_rows(ensure_sdk_success(
                api.THS_WC(
                    f"{subject} 指数代码 指数简称 发布机构 指数类型 交易市场 基日 基点",
                    "index",
                    "format:dataframe",
                )
            ), args.limit)
        if args.command == "query":
            return ensure_sdk_success(
                api.THS_WC(args.text, args.domain, "format:dataframe")
            )
        raise RuntimeError(f"SDK 暂不支持命令: {args.command}")
    finally:
        try:
            api.THS_iFinDLogout()
        except Exception:
            pass


class McpClient:
    def __init__(self, config_path: Path):
        try:
            import requests
        except ImportError as exc:
            raise RuntimeError("MCP 后端需要 requests，请先安装 requests。") from exc
        self.requests = requests
        config = json.loads(config_path.read_text(encoding="utf-8"))
        token = config.get("auth_token", "").strip()
        if not token or token.startswith("PASTE_"):
            raise RuntimeError(f"MCP 配置缺少有效 auth_token: {config_path}")
        self.token = token
        self.sessions: dict[str, str] = {}
        self.ids: dict[str, int] = {}

    def post(self, kind: str, payload: dict[str, Any], timeout: int = 60):
        url = DEFAULT_MCP_SERVERS[kind]
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "Authorization": self.token,
        }
        if kind in self.sessions:
            headers["Mcp-Session-Id"] = self.sessions[kind]
        response = self.requests.post(url, json=payload, headers=headers, timeout=timeout)
        try:
            data = response.json()
        except Exception:
            data = response.text
        return response, data

    def next_id(self, kind: str) -> int:
        self.ids[kind] = self.ids.get(kind, 0) + 1
        return self.ids[kind]

    def initialize(self, kind: str) -> None:
        if kind in self.sessions:
            return
        response, data = self.post(
            kind,
            {
                "jsonrpc": "2.0",
                "id": self.next_id(kind),
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "share-data-ifind", "version": "1.0"},
                },
            },
            timeout=30,
        )
        response.raise_for_status()
        session = response.headers.get("Mcp-Session-Id")
        if not session:
            raise RuntimeError(f"MCP 初始化没有返回会话 ID: {data}")
        self.sessions[kind] = session
        self.post(kind, {"jsonrpc": "2.0", "method": "notifications/initialized"}, timeout=10)

    def call(self, kind: str, tool: str, arguments: dict[str, Any]):
        self.initialize(kind)
        response, data = self.post(
            kind,
            {
                "jsonrpc": "2.0",
                "id": self.next_id(kind),
                "method": "tools/call",
                "params": {"name": tool, "arguments": arguments},
            },
        )
        response.raise_for_status()
        if isinstance(data, dict) and "error" in data:
            raise RuntimeError(str(data["error"]))
        return data


def mcp_query(args):
    config = Path(os.getenv("IFIND_MCP_CONFIG", str(Path(__file__).parents[1] / "config.json")))
    client = McpClient(config)
    if args.command == "code":
        return client.call("stock", "search_stocks", {"query": args.keyword})
    if args.command == "finance":
        period = f"，报告期 {args.period}" if args.period else ""
        return client.call("stock", "get_stock_financials", {"query": f"{args.code}{period} 财务指标"})
    if args.command == "moneyflow":
        window = f"，{args.start} 至 {args.end}" if args.start and args.end else ""
        return client.call("stock", "get_stock_info", {"query": f"{args.code}{window} 资金流向"})
    if args.command == "index":
        query_date = args.date or "最新"
        return client.call("index", "index_data", {"query": f"{args.code} {query_date} 指数行情和成分股"})
    if args.command == "eod":
        return client.call("stock", "get_stock_info", {"query": f"{args.code} {args.start}至{args.end} 日行情"})
    if args.command in ("income", "balance", "cashflow"):
        labels = {"income": "利润表", "balance": "资产负债表", "cashflow": "现金流量表"}
        return client.call(
            "stock",
            "get_stock_financials",
            {"query": f"{args.code} {args.period or '最新报告期'} {labels[args.command]}"},
        )
    if args.command == "indexinfo":
        return client.call(
            "index",
            "index_data",
            {"query": f"{args.code or args.name or args.publisher or args.index_type or args.market} 指数基本信息"},
        )
    raise RuntimeError(f"MCP 暂不支持命令: {args.command}")


def add_common(parser):
    parser.add_argument("--backend", choices=("sdk", "mcp"), default="sdk")
    parser.add_argument("--format", choices=("table", "json"), default="table")


def build_parser():
    parser = argparse.ArgumentParser(description="iFinD A 股数据查询工具")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="列出支持的命令")

    code = sub.add_parser("code", help="查询股票代码")
    code.add_argument("--keyword", "-k", required=True)
    code.add_argument("--limit", "-l", type=int, default=20)
    add_common(code)

    eod = sub.add_parser("eod", help="查询历史日行情")
    eod.add_argument("--code", "-c", required=True)
    eod.add_argument("--start", "-s", required=True)
    eod.add_argument("--end", "-e", required=True)
    eod.add_argument("--indicators")
    eod.add_argument("--params")
    add_common(eod)

    finance = sub.add_parser("finance", help="查询财务数据")
    finance.add_argument("--code", "-c", required=True)
    finance.add_argument("--period", "-p")
    finance.add_argument("--indicators", help="SDK 指标代码，以分号分隔")
    finance.add_argument("--params")
    add_common(finance)

    for command, help_text in (
        ("income", "查询利润表关键项目"),
        ("balance", "查询资产负债表关键项目"),
        ("cashflow", "查询现金流量表关键项目"),
    ):
        statement = sub.add_parser(command, help=help_text)
        statement.add_argument("--code", "-c", required=True)
        statement.add_argument("--period", "-p")
        add_common(statement)

    money = sub.add_parser("moneyflow", help="查询资金流向")
    money.add_argument("--code", "-c", required=True)
    money.add_argument("--start", "-s", required=True)
    money.add_argument("--end", "-e", required=True)
    money.add_argument("--indicators")
    money.add_argument("--params")
    add_common(money)

    index = sub.add_parser("index", help="查询指数或板块成分")
    index.add_argument("--code", "-c", required=True)
    index.add_argument("--date", "-d")
    index.add_argument("--top", "-t", type=int)
    add_common(index)

    indexinfo = sub.add_parser("indexinfo", help="查询指数基本信息")
    indexinfo_subject = indexinfo.add_mutually_exclusive_group(required=True)
    indexinfo_subject.add_argument("--code", "-c")
    indexinfo_subject.add_argument("--name", "-n")
    indexinfo_subject.add_argument("--publisher", "-p")
    indexinfo_subject.add_argument("--type", "-t", dest="index_type")
    indexinfo_subject.add_argument("--market", "-m")
    indexinfo.add_argument("--limit", "-l", type=int, default=20)
    add_common(indexinfo)

    query = sub.add_parser("query", help="执行通用 i问财查询")
    query.add_argument("--text", "-q", required=True)
    query.add_argument("--domain", default="stock")
    add_common(query)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    if args.command == "list":
        print("code, eod, finance, income, balance, cashflow, moneyflow, index, indexinfo, query")
        print("backend: sdk, mcp")
        return 0
    try:
        result = sdk_query(args) if args.backend == "sdk" else mcp_query(args)
        emit(result, args.format)
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
