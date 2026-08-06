# 🛠️ AI Finance Lab · AI 金融工具箱

> AI + 金融的练习与工具合集：把基金诊断、实时估值、A 股公告筛选、iFinD 数据查询等能力，做成可运行、可复用的项目。

> ## 👀 想看 PPT / 演示效果？点这里 ↓
>
> **不要**直接点开仓库里的 `.html` 文件（那样只会显示代码）。请点下面链接用浏览器看渲染好的效果：
>
> ### 🔗 https://weicanwen.github.io/ai-finance-lab/
>
> 这是「AI 金融项目介绍总汇」在线演示。手机 / 电脑浏览器打开即可翻看，无需下载。

![License](https://img.shields.io/badge/license-MIT-green)
![Visibility](https://img.shields.io/badge/visibility-public-blue)
![Topics](https://img.shields.io/badge/topics-ai%2Cfinance%2Cfund-orange)

> ⚠️ **免责声明**：本仓库仅用于学习与技术演示。所有金融数据均来自公开接口或第三方 CLI，基金代码与名称为公开示例数据，**不构成任何投资建议**。

## 📑 项目地图

| 项目 | 类型 | 路径 | 一句话说明 |
|------|------|------|------------|
| AI 金融实操指南 | 📚 文档 | [docs/playbook](./docs/playbook/)（[🌐 在线版](https://weicanwen.github.io/ai-finance-lab/playbook/)） | 各项目实操教程合集与演示说明（含 HTML 演示稿） |
| 基金诊断报告生成器 | 📊 工具 | [fund-diagnosis-report-generator](./fund-diagnosis-report-generator%20基金诊断报告生成器/README.md) | 输入基金组合，自动取数并生成手机竖版诊断 Summary |
| 基金实时估值看板 | 💹 工具 | [fund-realtime-estimation](./fund-realtime-estimation%20基金实时估值/README.md) | 自建估值引擎，盘中实时估算基金净值并生成 HTML 看板 |
| A 股公告筛选 Skill | 📢 Skill | [announcement-filter-skill](./announcement-filter-skill%20A股公告筛选/README.md) | 按股票池批量抓取 A 股公告标题 |
| A 股数据查询 Skill | 🔍 Skill | [share-data-ifind-skill](./share-data-ifind-skill%20A股数据查询/README.md) | 通过 iFinD 查询 A 股行情 / 财务 / 资金流 |

## 🗂️ 目录约定

每个项目尽量统一为：

```
项目名/
├── README.md      # 中文说明：是什么 + 怎么用
├── src/           # 源码
├── scripts/       # Skill 脚本
├── assets/        # 生成产物 / 示例文件
└── references/    # 接口文档等
```

## 🤝 如何一起做

这是一个 **public** 仓库，欢迎朋友协作：

1. 在 GitHub 上 `Fork` 或申请成为 collaborator；
2. 本地 `git clone` 后新建分支开发；
3. 提交 PR，描述清楚改动；
4. 涉及账号 / 凭证的内容一律走本机环境变量，**不要**提交到仓库。

## ⚠️ 通用免责声明

- 数据来自公开接口 / 第三方数据 CLI，仅供学习与技术演示；
- 基金名称与代码为公开示例数据，可自行替换为任意标的；
- 部分项目依赖商业数据客户端（需使用者自备账号与权限）；
- 诊断 / 估值结果均为量化辅助信息，**不构成投资建议**。
