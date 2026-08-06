# 📢 A 股公告筛选 Skill（announcement-filter-skill）

> 🔙 [返回仓库首页](../README.md) ｜ ![Type](https://img.shields.io/badge/type-WorkBuddy%20Skill-purple) ![Deps](https://img.shields.io/badge/deps-akshare-orange)

一个 WorkBuddy / Codex **Skill**：按**股票池**和**日期范围**，批量抓取 A 股每日公告**标题**，输出结构化 Excel / CSV。适用于定期监控特定股票公告。

## ✨ 功能特性

- 只抓取**标题**，不解析 PDF 正文；
- 支持指定**日期范围**（内部循环每日调用）；
- 支持用 **Excel** 指定股票池；
- 输出结构化 Excel / CSV，便于二次分析。

## ⚙️ 前置依赖

```
akshare pandas openpyxl
```

```bash
pip install akshare pandas openpyxl
```

## 🚀 怎么用

详见 [SKILL.md](./SKILL.md)。核心命令：

```bash
# 单日全部市场公告标题
python scripts/fetch_announcements.py --date 20260415 --output result.xlsx

# 指定日期范围（循环每日抓取）
python scripts/fetch_announcements.py --start-date 20260401 --end-date 20260415 --output result.xlsx

# 按股票池筛选（xlsx 需含「股票代码」列）
python scripts/fetch_announcements.py --start-date 20260401 --end-date 20260415 --stock-pool stocks.xlsx --output result.xlsx

# 输出 CSV
python scripts/fetch_announcements.py --date 20260415 --stock-pool stocks.xlsx --output result.csv
```

## 📋 输出字段

日期、代码、名称、公告标题、类别（持股变动 / 财务报告 / 重大事项 / 资产重组 / 风险提示 / 信息变更）、公告链接。

## 📂 目录结构

```
announcement-filter-skill A股公告筛选/
├── README.md
├── SKILL.md
├── scripts/
│   └── fetch_announcements.py
└── agents/
    └── openai.yaml
```

## ⚠️ 说明

- 数据源为东方财富，需网络连接；非交易日无公告数据，脚本会跳过并继续；
- 日期范围较大（> 30 天）建议分批运行，避免请求过于频繁；
- 本 Skill 只抓取标题，**不**解析 PDF 正文。
