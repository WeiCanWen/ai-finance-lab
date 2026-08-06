---
name: announcement-filter
description: |
  抓取 A 股每日公告标题并按股票池筛选。支持指定日期范围（内部循环每日调用），
  可通过 Excel 文件指定股票池（股票代码列），仅获取公告标题，不解析全文，
  输出结构化 Excel 或 CSV 文件。适用于定期批量监控特定股票公告的场景。
  触发词：抓取公告标题、批量获取公告、股票公告筛选、公告监控、按股票池筛选公告、
  日期范围公告、每日公告速览、公告标题汇总。
metadata: {"openclaw":{"emoji":"📋","requires":{"bins":["python3"]}}}
---

# Announcement Filter Skill

按股票池、日期范围批量抓取 A 股公告标题，不解析全文，输出 Excel 或 CSV。

## 核心脚本

`scripts/fetch_announcements.py` — 主入口，支持 CMD 直接调用。

## Codex / Windows 调用约定

本机 Python 使用 `E:\Anaconda3\python.exe`。在 Windows 上优先使用该解释器运行脚本：

```powershell
E:\Anaconda3\python.exe scripts\fetch_announcements.py --date 20260415 --output announcements.xlsx
```

用户用自然语言提出公告监控需求时，先确认股票池、日期范围和输出位置，再调用脚本；拿到结果后继续按公告类别、公司名称和关键词筛选，并可将重点公告整理成摘要。默认只抓取标题，不把标题当作公告全文结论。

## 使用方式

### 基础调用

```bash
# 抓取单日所有市场公告标题
python scripts/fetch_announcements.py --date 20260415 --output result.xlsx

# 指定日期范围（循环每日抓取）
python scripts/fetch_announcements.py --start-date 20260401 --end-date 20260415 --output result.xlsx

# 按股票池筛选（xlsx 格式，含「股票代码」列）
python scripts/fetch_announcements.py --start-date 20260401 --end-date 20260415 \
  --stock-pool stocks.xlsx --output result.xlsx

# 输出 CSV
python scripts/fetch_announcements.py --date 20260415 --stock-pool stocks.xlsx --output result.csv
```

### 参数说明

| 参数 | 说明 |
|------|------|
| `--date YYYYMMDD` | 指定单日（与 `--start-date`/`--end-date` 互斥） |
| `--start-date YYYYMMDD` | 起始日期，需配合 `--end-date` |
| `--end-date YYYYMMDD` | 结束日期 |
| `--stock-pool XLSX_PATH` | 股票池 Excel 路径，含「股票代码」列（支持 `000001.SZ` 或 `000001` 格式） |
| `--output OUTPUT_PATH` | 输出路径，支持 `.xlsx` 或 `.csv`（默认 `announcements.xlsx`） |
| `--no-header` | CSV 输出时不写表头 |

### 股票池 Excel 格式

Excel 文件需包含以下列之一（名称匹配其中之一即可）：

- `股票代码` / `代码` / `证券代码` / `code` / `Code`

代码格式支持：
- 带交易所后缀：`000001.SZ`
- 纯 6 位数字：`000001`

**示例（test.xlsx）：**

| 股票代码 | 股票名称 |
|----------|----------|
| 000001.SZ | 平安银行 |
| 000002.SZ | 万科A |

`股票名称` 列是可选的，不影响过滤逻辑。

## 输出字段

| 字段 | 说明 |
|------|------|
| 日期 | 公告日期（YYYYMMDD） |
| 代码 | 股票代码 |
| 名称 | 股票简称 |
| 公告标题 | 公告原始标题 |
| 类别 | 公告大类（持股变动/财务报告/重大事项/资产重组/风险提示/信息变更） |
| 公告链接 | 东财公告页 URL（如有） |

## 依赖

```
akshare
pandas
openpyxl
```

安装：
```bash
pip install akshare pandas openpyxl
```

## 典型工作流

1. 准备股票池 Excel（参考 `test.xlsx` 格式）
2. 调用脚本指定日期范围和股票池路径
3. 查看输出 Excel，按「类别」或「名称」筛选感兴趣的公告

## 注意事项

- 数据源为东财（东方财富）`ak.stock_notice_report`，需要网络连接
- 非交易日可能无公告数据，脚本会跳过并继续（不报错）
- 日期范围较大时（>30 天）建议分批运行，避免请求过于频繁
- 本 skill 只抓取标题，**不**解析 PDF 正文；如需全文分析请使用 `daily-announcement` skill
