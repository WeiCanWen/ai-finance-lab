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

## 🔐 本机凭据配置（PowerShell）

不要把 iFinD 账号、密码或 Token 写入 Skill 文件或发送到聊天框。按 AI 提示在 **本机 PowerShell** 中配置环境变量：

```powershell
$ifindUser = Read-Host "请输入 iFinD 用户名"
$ifindSecurePassword = Read-Host "请输入 iFinD 密码" -AsSecureString
$ifindPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($ifindSecurePassword)

try {
    $ifindPlainPassword = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ifindPointer)
    [Environment]::SetEnvironmentVariable("IFIND_USERNAME", $ifindUser, "User")
    [Environment]::SetEnvironmentVariable("IFIND_PASSWORD", $ifindPlainPassword, "User")
}
finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ifindPointer)
    Remove-Variable ifindPlainPassword -ErrorAction SilentlyContinue
}
```

配置完成后，关闭并重新打开 Codex，同时保持 iFinD 客户端处于登录状态。

## 🔄 数据源切换

底层数据适配器可在 iFinD / Wind 间替换，使用者的自然语言提问方式保持不变。

## 🗑️ 卸载与清理

如不再使用，可让 Codex 卸载 Skill，或手动删除 `share-data-ifind-skill` 文件夹。如需清除本机保存的凭据与 SDK 路径：

```powershell
[Environment]::SetEnvironmentVariable("IFIND_USERNAME", $null, "User")
[Environment]::SetEnvironmentVariable("IFIND_PASSWORD", $null, "User")
[Environment]::SetEnvironmentVariable("IFIND_SDK_PATH", $null, "User")
```

卸载 Skill 不会删除 iFinD 客户端或 SDK 文件夹。

## 📂 目录结构

```
share-data-ifind-skill A股数据查询/
├── README.md
├── SKILL.md                 # Agent 行为与接口规则
├── requirements.txt         # 说明：iFinDPy 需通过 SDK 安装，pip 无法直接安装
├── config.example.json      # MCP 配置示例（不含真实凭证）
├── agents/
│   └── openai.yaml          # Agent 配置（模型/行为约束）
├── scripts/
│   └── share_data_ifind.py
└── references/
    ├── ifind_sdk.md              # iFinD 接口映射
    └── share-data-ifind-章节.md   # 原 PPT 中对应章节的 Markdown 源稿
```

## ⚠️ 说明

- 数据来自 iFinD 商业接口，可用范围取决于使用者自身的权限与额度；
- 账号密码仅存于本机环境变量，不上传任何服务器；演示稿中已隐去真实账号。
