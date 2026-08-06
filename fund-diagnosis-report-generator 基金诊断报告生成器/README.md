# 📊 基金诊断报告生成器（fund-diagnosis-report-generator）

> 🔙 [返回仓库首页](../README.md) ｜ ![Type](https://img.shields.io/badge/type-Python%20CLI-blue) ![Dep](https://img.shields.io/badge/dep-ttskill-lightgrey)

输入一组「基金代码 + 持仓金额」的组合，工具自动从基金数据接口取数，对每只基金做量化诊断，并生成一张**手机竖版 Summary 长图**，给出「调出 / 保留」结论与综合评分。适合快速复核一个基金组合的整体性价比，输出可直接保存、分享的图片。

## 📌 这是什么

- **输入**：基金组合（代码 + 持仓金额）
- **处理**：自动取数 → 逐只量化诊断 → 综合评分
- **输出**：手机竖版 Summary 长图（含调出 / 保留结论）

## ✨ 核心特性

- 自动从 ttskill（天天基金数据 CLI）取数，无需手动整理；
- 输出**手机竖版长图**，便于保存与分享；
- 既可由 AI 一键跑通，也可本地命令行运行；
- 结论直观：🔴 红色 = 建议调出，🟢 绿色 = 建议保留。

## 📂 目录结构

```
fund-diagnosis-report-generator 基金诊断报告生成器/
├── README.md            # 项目说明与使用指南
├── SKILL.md             # AI 识别与运行规则
├── requirements.txt     # 源码运行依赖（exe 已自带）
├── release/             # Windows 预编译 exe + _internal 依赖
│   ├── 基金诊断报告生成器.exe
│   └── _internal/
└── src/
    ├── run_ttskill_summary.py   # 命令行 / AI 入口
    ├── ttskill_summary.py       # 摘要生成主逻辑
    ├── core/                    # 取数、渲染、报告构建等模块
    └── h5_report/               # 可交互 H5 诊断报告（网页版）
        ├── backend/             # Python 后端：解析/归一化/富化/本地服务
        ├── frontend/            # 前端页面：index.html / app.js / 样式
        └── scripts/             # 导出脚本 export_report.js
```

> 📁 与 5.0 源文件夹对照：`core/`、`run_ttskill_summary.py`、`ttskill_summary.py` 已整理到 `src/` 下；`_internal/` 已整理到 `release/_internal/` 下；`outputs/` 为运行时输出，按 `.gitignore` 不入库。

## 🚀 怎么用

### 方式 A：直接运行 exe（无需 Python 环境）

仓库 `release/` 目录下提供了 Windows 预编译包：

```
release/
├── 基金诊断报告生成器.exe
└── _internal/          # PyInstaller 运行时依赖，exe 必需
```

下载 ZIP 后，**保持 `release/` 文件夹结构不变**，双击 `基金诊断报告生成器.exe` 即可运行。输入基金组合后自动生成 Summary 长图。

> 如果只需要源码/交给 AI 使用，可忽略 `release/` 目录。

### 方式 B：交给 AI（推荐）

把整个项目文件夹交给已启用 ttskill 的 AI，说「帮我跑通一下」；跑通后直接发送基金组合：

```
007343:10000,017469:6000,007605:12000,014110:8000,011035:9000
```

AI 会自动调用 `src/run_ttskill_summary.py` 生成并返回 Summary 图片，无需指定 Python 文件或命令。

### 方式 C：本地运行源码

```bash
python src/run_ttskill_summary.py "007343:10000,017469:6000,007605:12000,014110:8000,011035:9000"
```

若已有标准后端 JSON，也可继续用：

```bash
python src/run_summary.py 输入报告.json
```

### 输入格式

每行一只基金，格式 `基金代码:持仓金额`（也可用逗号分隔）：

```
007343:10000
017469:6000
007605:12000
014110:8000
011035:9000
```

点击「生成 Summary」后，程序调用本机 ttskill 取数并逐只诊断。

### 分享给别人

可以直接发送整个项目文件夹；对方电脑需自行安装并登录 ttskill。若对方只是把文件夹交给已启用 ttskill 的 AI，AI 可直接按「方式 B」运行。

## 🪜 五步操作总览

1. **安装 ttskill** —— 首次使用配置基金数据能力；
2. **启动程序** —— 运行入口脚本（或双击打包后的 EXE）；
3. **输入组合** —— 输入基金代码与持仓金额；
4. **生成 Summary** —— 自动取数并完成逐只诊断；
5. **预览与保存** —— 弹窗查看完整竖版长图，保存为 PNG。

## 🖼️ Summary 长图包含什么

- **组合总览**：近一年收益、最大回撤、基金数量、调出 / 保留数量、核心建议；
- **逐只诊断**：综合评分、单位净值、诊断依据。🔴 红色区域 = 建议调出，🟢 绿色区域 = 建议保留。

## ⚙️ 前置依赖

- 本机安装并登录 **ttskill**（天天基金数据 CLI）。首次使用需安装基础包、同步业务 Skill 并扫码登录；
- 登录状态保存在本机，之后使用无需重复填写 Token；
- 若从源码运行，需安装 `Pillow`（见 `requirements.txt`）：

```bash
pip install -r requirements.txt
```

## ⚠️ 注意事项

数据来自 ttskill（天天基金），诊断结果为量化辅助信息，**不构成投资建议**。
