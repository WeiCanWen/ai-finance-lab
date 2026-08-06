# iFinD 接口映射

## SDK 函数

| 目标能力 | iFinD 函数 | 说明 |
|---|---|---|
| 基础资料 | `THS_BD` / `THS_BasicData` | 代码、简称和指定基础指标 |
| 日期序列 | `THS_DS` / `THS_DateSerial` | 日、周、月等时间序列 |
| 历史行情 | `THS_HQ` / `THS_HistoryQuotes` | 开高低收、成交量、成交额等 |
| 实时行情 | `THS_RQ` / `THS_RealtimeQuotes` | 当前行情和部分盘口字段 |
| 指数/板块成分 | `THS_DP` / `THS_DataPool` | 通过数据池获取成分代码和名称 |
| 财经数据库 | `THS_EDB` / `THS_EDBQuery` | 宏观或行业指标 |
| 自然语言查询 | `THS_WC` / `THS_iwencai` | 代码搜索、复杂筛选的备用方式 |

## 已确认的命令样式

```python
THS_BD("600519.SH", "ths_stock_short_name_stock", "")
THS_DS("600519.SH", "ths_close_price_stock", "0", "", "2026-07-24", "2026-07-27")
```

## 已验证能力

- `THS_HQ`：返回股票历史开高低收、成交量、成交额和换手率。
- `THS_BD`：返回 PE、PB 等指定指标。
- `THS_WC`：支持股票代码搜索、财务指标、三张财务报表和区间资金流向。
- `THS_DP("index", ...)`：返回沪深300等指数成分代码和名称。
- 输入日期兼容 `YYYYMMDD` 与 `YYYY-MM-DD`，脚本会统一转换。

资金流向先尝试历史行情字段；若 SDK 返回空表，脚本自动改用 `THS_WC` 查询区间资金流向。

## 鉴权

官方 SDK 示例使用：

```python
THS_iFinDLogin(username, password)
```

登录返回 `0` 或 `-201` 通常表示可继续执行；其他返回值应先调用 `THS_GetErrorInfo` 或提示用户检查权限。退出时调用 `THS_iFinDLogout()`。

## 返回处理

SDK 的 `THS_*` 函数可返回 iFinD 原始字典；需要表格时使用 `THS_Trans2DataFrame`。脚本对 DataFrame、字典和列表统一转换为 JSON 或表格输出。

## MCP 备用后端

现有 iFinD MCP 服务按 `stock`、`index` 等服务类型提供工具。配置文件只应放在本机，脚本从 `IFIND_MCP_CONFIG` 读取。常用工具包括 `search_stocks`、`get_stock_financials`、`get_stock_info`、`index_data` 和 `sector_data`。MCP 查询应限制主体和指标数量，避免超长自然语言查询。
