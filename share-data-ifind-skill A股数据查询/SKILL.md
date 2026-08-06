---
name: share-data-ifind
description: 查询中国 A 股及相关指数的股票代码、基础资料、日行情、财务指标、资金流向和指数成分股。使用 iFinD Windows Python SDK，并可选用 iFinD 数据 MCP；当用户需要获取、筛选或分析 A 股市场数据时触发。
---

# iFinD A 股数据

本 Skill 将原 `ashare-data` 的 Wind/MySQL 数据访问方式替换为 iFinD。优先使用 `scripts/share_data_ifind.py` 的结构化命令；不要进行交易、写库或修改 iFinD 数据。

## 环境与鉴权

- SDK 工作目录：`D:\\codex\\skill\\ifind-sdk-runtime\\THSDataInterface_Windows\\bin\\x64`。
- 使用 SDK 前确保 iFinD 客户端已登录，并运行过官方 `installiFinDPy.py`；脚本也会尝试从 `IFIND_SDK_PATH` 加载 SDK。
- SDK 登录需要本机环境变量 `IFIND_USERNAME` 和 `IFIND_PASSWORD`。不要把凭证写进 Skill、命令行参数或输出。
- MCP 后端需要 `IFIND_MCP_CONFIG` 指向一个本地 JSON 文件，格式参考 `config.example.json`；不要打印 `auth_token`。
- 详细接口映射见 [references/ifind_sdk.md](references/ifind_sdk.md)。

## 选择后端

- 默认使用 `sdk`；股票搜索和缺少固定指标代码的财务、资金流向查询会自动调用 SDK 内置的 i问财接口。
- `mcp` 是可选备用后端，适合用户已配置 iFinD MCP Token 的环境。
- 用户明确要求字段代码、原始 iFinD 返回或批量结构化取数时，使用 `sdk` 或 `--backend sdk`，并在缺少字段代码时先查接口文档，不要猜测指标代码。

## 常用命令

```powershell
python scripts/share_data_ifind.py list
python scripts/share_data_ifind.py eod --code 600519.SH --start 2026-01-01 --end 2026-01-31
python scripts/share_data_ifind.py code --keyword 茅台
python scripts/share_data_ifind.py finance --code 600519.SH --period 2025-12-31
python scripts/share_data_ifind.py income --code 600519.SH --period 2025-12-31
python scripts/share_data_ifind.py balance --code 600519.SH --period 2025-12-31
python scripts/share_data_ifind.py cashflow --code 600519.SH --period 2025-12-31
python scripts/share_data_ifind.py moneyflow --code 600519.SH --start 2026-01-01 --end 2026-01-31
python scripts/share_data_ifind.py index --code 000300.SH --date 2026-01-01 --top 20
python scripts/share_data_ifind.py indexinfo --code 000300.SH
python scripts/share_data_ifind.py query --text "白酒行业市值前十"
```

默认输出表格；需要机器读取时加 `--format json`。查询范围应尽量限制代码、日期和字段，避免超出 iFinD 配额。

## 工作规则

1. 先确认股票代码和市场后再查询行情或财务数据。
2. 单次结构化 SDK 查询只调用一个 iFinD 数据函数，避免把多个不相关查询拼成一个请求。
3. 保留 iFinD 返回的日期、代码和字段名；若做中文化，只在结果层映射，不篡改原始值。
4. 取数失败时先检查客户端登录、SDK 路径、权限、日期格式和配额，再向用户说明具体错误。
5. 不显示、保存或传播 Token、密码、Cookie 等敏感信息。
