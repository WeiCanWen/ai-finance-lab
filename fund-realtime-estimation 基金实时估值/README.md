# 💹 基金实时估值看板（fund-realtime-estimation）

> 🔙 [返回仓库首页](../README.md) ｜ ![Type](https://img.shields.io/badge/type-Python%20脚本-blue) ![Deps](https://img.shields.io/badge/deps-无第三方包-brightgreen)

一个**基金盘中实时估值**工具：不再依赖第三方估值接口（已普遍下线），而是**自建估值引擎**，根据实时行情测算基金盘中估算净值，并生成一张 HTML 看板，可在浏览器查看、导出长图。

## 📌 这是什么

- 不再依赖已下线第三方估值接口；
- 自建估值引擎，盘中实时测算基金估算净值；
- 生成 HTML 看板，浏览器查看 / 导出长图。

## 🧮 估值怎么算

- **指数型 / ETF 联接基金**：取跟踪指数（或同指数场内 ETF）的实时涨跌幅 × 跟踪系数（默认 0.95）。联接基金约 95% 资产为目标 ETF，误差很小。
- **主动型基金**：取季报前十大重仓股的实时涨跌幅加权，再按股票总仓位外推到全部股票持仓（外推倍数封顶 3 倍防失真）。

## ⚙️ 前置依赖

- Python 3（标准库即可，无需第三方包）；
- 可访问行情接口（腾讯 `qt.gtimg.cn`、东方财富基金接口）。

## 🚀 怎么用

### 方式 A：直接运行 exe（无需 Python 环境）

仓库 `release/` 目录下提供了独立的 Windows 预编译程序：

```
release/
└── fund_realtime_estimation.exe
```

双击运行即可自动抓取数据并打开浏览器看板。适合没有 Python 环境的电脑。

### 方式 B：源码运行

```bash
python src/fetch_and_show.py
```

程序会：

1. 自动抓取最新净值、持仓与实时行情；
2. 计算盘中估算净值；
3. 生成 `assets/fund_estimation_dashboard.html` 并自动在浏览器打开。

点击页面右上角「保存长图」可导出完整 PNG。

## 🪜 三步上手

1. **运行脚本** —— 无需安装依赖，命令行运行；
2. **自动抓取与估算** —— 盘中实时刷新，收盘后展示确认净值；
3. **浏览器看板** —— 按债券型 / 混合型 / ETF 联接分区展示，标注置信等级。

## 📊 看板说明

- 顶部标题栏：更新时间、估值模式（盘中估算 / 确认净值）；
- 债券型区（9 只）、混合型区（5 只，前十大加权）、ETF 联接区（6 只，指数跟踪）；
- 置信等级：高（指数跟踪，误差小）/ 中·低（重仓股加权，季报滞后）。

## 🎯 精度参考（回测）

| 类型 | 平均绝对误差 |
|------|--------------|
| 指数型 | < 0.03% |
| 主动型 | ≈ 0.34% |

## 📂 目录结构

```
fund-realtime-estimation 基金实时估值/
├── README.md
├── src/
│   └── fetch_and_show.py              # 取数 + 估值引擎 + HTML 生成
├── release/
│   └── fund_realtime_estimation.exe   # Windows 预编译程序（无需 Python）
└── assets/
    ├── fund_estimation_dashboard.html  # 示例看板产物（由脚本运行生成）
    └── fund_estimation_usage_guide.html  # 使用说明（浏览器打开查看）
```

## ⚠️ 说明

基金代码与名称为**公开示例数据**，可自行替换为任意开放式基金。修改 `src/fetch_and_show.py` 顶部的 `FUND_GROUPS` 即可。
