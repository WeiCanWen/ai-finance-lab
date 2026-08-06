# 基金组合诊断 H5 生成器

这是一个本地前后端程序，用于把基金组合诊断 JSON 或 DOCX 生成一张横版 H5 摘要页，并导出 PNG。

## 功能

- 上传 `.json`：直接标准化为摘要页数据。
- 上传 `.docx`：先本地抽取段落和表格，再尝试用 AI 结构化；没有 API Key 时使用本地规则兜底。
- 预览一张固定横版摘要页，默认画布 `1920 x 1280`。
- 在页面中校对标准化 JSON。
- 后端使用 Playwright 导出 PNG。

## 启动

```powershell
cd C:\Users\aaa\Documents\Codex\2026-06-05\new-chat\outputs\fund-diagnosis-h5-app
C:\Users\aaa\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe backend\server.py --port 8765
```

打开：

```text
http://127.0.0.1:8765/
```

## AI 配置

DOCX 模板不固定时，建议启用 AI 辅助结构化：

```powershell
$env:OPENAI_API_KEY="你的 key"
$env:OPENAI_MODEL="gpt-4.1-mini"
```

如果没有配置 `OPENAI_API_KEY`，程序仍会使用本地规则解析 DOCX，但复杂模板的准确度会低一些。

## 输出目录

- 上传文件：`data/uploads/`
- 标准化报告：`data/reports/`
- 导出图片：`exports/`

