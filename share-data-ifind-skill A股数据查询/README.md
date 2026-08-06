# 🔍 A 股数据查询 Skill（share-data-ifind-skill）

> 🔙 [返回仓库首页](../README.md) ｜ ![Type](https://img.shields.io/badge/type-WorkBuddy%20Skill-purple) ![Deps](https://img.shields.io/badge/data-iFinD-blue)

一个 WorkBuddy / Codex **Skill**：通过 **iFinD Windows SDK / MCP**，用自然语言查询 A 股的行情、财务、资金流向与指数成分股。让使用者只关注问题本身，接口细节交给 Skill 处理。

## ⚙️ 前置依赖

- 已安装并可登录的 **iFinD** 客户端，且拥有数据接口权限；
- 已下载的 **iFinD Windows SDK**；
- 本机环境变量 `IFIND_USERNAME` / `IFIND_PASSWORD`（通过 PowerShell 配置，**不要**写入代码或聊天框）。

## 🪜 四步上手

1. **准备 SDK** —— iFinD 客户端「工具 → 数据接口」下载 Windows SDK；
2. **交给 AI** —— 把 Skill 与 SDK 交给 AI，让它检查并配置路径（告诉它 SDK 在哪、产物输出到哪）；
3. **本机授权** —— 按 AI 指引在 PowerShell（管理员）写入本机凭据。密码仅存于本机环境变量，不上传服务器；
4. **开始提问** —— 用自然语言查询行情、财务、资金流。

## 💬 常用提问示例

- 查询宁德时代 2026 年以来的成交量和换手率；
- 找出市盈率低于 20、ROE 高于 15% 的银行股；
- 查询贵州茅台最近 20 个交易日的收盘价和成交额；
- 对比工商银行和建设银行最近一个月涨跌幅；
- 查询沪深 300 指数的成分股；
- 查询比亚迪最近一个月的资金流向。

## 🔄 数据源切换

底层数据适配器可在 iFinD / Wind 间替换，使用者的自然语言提问方式保持不变。

## 📂 目录结构

```
share-data-ifind-skill A股数据查询/
├── README.md
├── SKILL.md
├── requirements.txt         # 说明：iFinDPy 需通过 SDK 安装，pip 无法直接安装
├── 使用教程.md              # 详细图文教程
├── config.example.json      # MCP 配置示例（不含真实凭证）
├── agents/
│   └── openai.yaml           # Agent 配置（模型/行为约束）
├── scripts/
│   └── share_data_ifind.py
└── references/
    ├── ifind_sdk.md              # iFinD 接口映射
    └── share-data-ifind-章节.md   # 原 PPT 中对应章节的 Markdown 源稿
```

## ⚠️ 说明

- 数据来自 iFinD 商业接口，可用范围取决于使用者自身的权限与额度；
- 账号密码仅存于本机环境变量，不上传任何服务器；演示稿中已隐去真实账号。
