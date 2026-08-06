"""不依赖浏览器的 Summary PNG 渲染器。"""
from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont


BLUE = "#0d447f"
NAVY = "#06356e"
GREEN = "#11915d"
RED = "#d6423a"
GOLD = "#dfa51f"
TEXT = "#12355b"
MUTED = "#61758e"
BG = "#f2f6fa"


def _font(size: int, bold: bool = False):
    names = ["msyhbd.ttc", "msyh.ttc"] if bold else ["msyh.ttc", "msyhbd.ttc"]
    roots = [Path(r"C:\Windows\Fonts"), Path(r"C:\WINNT\Fonts")]
    for root in roots:
        for name in names:
            path = root / name
            if path.exists():
                return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()


def _text(draw, xy, value, size, fill=TEXT, bold=False, anchor=None):
    draw.text(xy, str(value), font=_font(size, bold), fill=fill, anchor=anchor)


def _wrap(draw, value: str, font, max_width: int, max_lines: int = 2) -> list[str]:
    value = str(value or "")
    lines: list[str] = []
    current = ""
    for char in value:
        trial = current + char
        if current and draw.textlength(trial, font=font) > max_width:
            lines.append(current)
            current = char
            if len(lines) >= max_lines:
                break
        else:
            current = trial
    if current and len(lines) < max_lines:
        lines.append(current)
    consumed = sum(len(line) for line in lines)
    if consumed < len(value) and lines:
        while draw.textlength(lines[-1] + "…", font=font) > max_width and lines[-1]:
            lines[-1] = lines[-1][:-1]
        lines[-1] += "…"
    return lines


def _rounded(draw, box, radius=14, fill="white", outline=None, width=1):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def _number(value, default=0.0):
    import re
    match = re.search(r"-?\d+(?:\.\d+)?", str(value or ""))
    return float(match.group()) if match else default


def render_summary_png(report: dict, output_path: Path, width: int = 1080, height: int | None = None) -> Path:
    actions = list(report.get("fundActions") or [])
    reduce_rows = [row for row in actions if row.get("actionClass") == "reduce"]
    hold_rows = [row for row in actions if row.get("actionClass") != "reduce"]
    base_row_h = 190
    height = max(height or 0, 990 + len(actions) * base_row_h)
    image = Image.new("RGB", (width, height), BG)
    draw = ImageDraw.Draw(image)

    # 顶部标题区
    draw.rectangle((0, 0, width, 168), fill=BLUE)
    draw.rectangle((0, 164, width, 168), fill="#edb528")
    title = (report.get("meta") or {}).get("title") or "基金组合诊断摘要"
    date = (report.get("meta") or {}).get("reportDate") or "--"
    _text(draw, (40, 28), title, 48, "white", True)
    _text(draw, (40, 106), f"数据截至：{date}    |    图形化行动建议版", 23, "white", True)
    _rounded(draw, (805, 58, 1040, 110), 26, "#174f8c", "#4f7daf")
    _text(draw, (830, 74), "● 建议调出", 18, "#f05b52", True)
    _text(draw, (940, 74), "● 建议保留", 18, "#42ad73", True)

    metrics = report.get("metrics") or []
    ret = metrics[0].get("value", "--") if len(metrics) > 0 else "--"
    dd = metrics[1].get("value", "--") if len(metrics) > 1 else "--"
    cards = [
        (40, 190, 525, 300, "近一年收益", ret, GREEN),
        (548, 190, 1040, 300, "最大回撤", dd, RED),
        (40, 316, 525, 440, "当前基金", f"{len(actions)}只基金", NAVY),
        (548, 316, 1040, 440, "调整结论", f"{len(reduce_rows)}只调出 · {len(hold_rows)}只保留", NAVY),
    ]
    for x1, y1, x2, y2, label, value, color in cards:
        _rounded(draw, (x1, y1, x2, y2), 15, "white", "#cfdae7")
        _text(draw, (x1 + 20, y1 + 29), label, 23, MUTED, True)
        _text(draw, (x2 - 22, y1 + 29), value, 38 if label != "调整结论" else 34, color, True, "ra")
        if label in ("近一年收益", "最大回撤"):
            draw.rounded_rectangle((x1 + 20, y2 - 30, x2 - 20, y2 - 20), 5, fill="#e2e9f0")
            pct = min(1, abs(_number(value)) / 100)
            draw.rounded_rectangle((x1 + 20, y2 - 30, x1 + 20 + int((x2 - x1 - 40) * pct), y2 - 20), 5, fill=color)
        elif label == "当前基金":
            _text(draw, (x1 + 20, y2 - 35), f"评分样本 {len(actions)} 只", 16, MUTED)
        else:
            _text(draw, (x1 + 20, y2 - 35), "调出＝降低或退出配置；保留＝维持现有配置", 15, MUTED)

    _rounded(draw, (40, 460, 1040, 560), 12, "#fff6df")
    draw.rounded_rectangle((40, 460, 47, 560), 4, fill=GOLD)
    _text(draw, (68, 494), "核心建议", 25, "#986000", True)
    summary = f"本组合共{len(actions)}只基金：建议调出{len(reduce_rows)}只、保留{len(hold_rows)}只；下方逐只列明调出与保留依据。"
    _text(draw, (210, 500), summary, 19, TEXT, True)

    panel_top = 580
    _rounded(draw, (40, panel_top, 1040, height - 28), 14, "white", "#cdd9e7")
    draw.rounded_rectangle((40, panel_top, 1040, panel_top + 90), 14, fill=BLUE)
    draw.rectangle((40, panel_top + 70, 1040, panel_top + 90), fill=BLUE)
    _text(draw, (62, panel_top + 15), "逐只基金量化诊断", 15, "white", True)
    _text(draw, (62, panel_top + 42), "基金调出与保留建议", 31, "white", True)
    _rounded(draw, (820, panel_top + 20, 1018, panel_top + 70), 25, "#174f8c", "#5a86b5")
    _text(draw, (919, panel_top + 45), f"{len(reduce_rows)} 调出 / {len(hold_rows)} 保留", 20, "white", True, "mm")

    y = panel_top + 104
    row_h = max(base_row_h, (height - y - 30) // max(1, len(actions)))
    for row in reduce_rows + hold_rows:
        is_reduce = row in reduce_rows
        color = RED if is_reduce else GREEN
        tint = "#fff7f5" if is_reduce else "#f2fbf6"
        symbol = "×" if is_reduce else "✓"
        action = "调出" if is_reduce else "保留"
        draw.rectangle((41, y, 1039, min(height - 30, y + row_h - 6)), fill=tint)
        draw.ellipse((62, y + 48, 106, y + 92), fill=color)
        if is_reduce:
            draw.line((76, y + 61, 92, y + 79), fill="white", width=4)
            draw.line((92, y + 61, 76, y + 79), fill="white", width=4)
        else:
            draw.line((73, y + 70, 81, y + 79), fill="white", width=4)
            draw.line((81, y + 79, 96, y + 59), fill="white", width=4)
        _text(draw, (132, y + 30), row.get("fundName") or "基金名称暂缺", 25, TEXT, True)
        _rounded(draw, (882, y + 24, 1012, y + 74), 15, "#ffecea" if is_reduce else "#e6f7ee")
        _text(draw, (947, y + 49), action, 22, color, True, "mm")
        score = row.get("score") or "--"
        _text(draw, (132, y + 84), "综合评分", 17, MUTED, True)
        _text(draw, (850, y + 84), score, 18, TEXT, True, "ra")
        draw.rounded_rectangle((132, y + 112, 860, y + 132), 9, fill="#dfe7ef")
        score_value = max(0, min(100, _number(score)))
        draw.rounded_rectangle((132, y + 112, 132 + int(728 * score_value / 100), y + 132), 9, fill=color)
        draw.line((677, y + 106, 677, y + 138), fill="#47708f", width=2)
        _text(draw, (882, y + 91), "单位净值", 14, MUTED)
        _text(draw, (1015, y + 98), row.get("nav") or "--", 25, TEXT, True, "ra")
        reason = row.get("reason") or "根据收益、质量与风险指标综合判断。"
        reason_font = _font(15, True)
        prefix = "调出原因：" if is_reduce else "保留原因："
        lines = _wrap(draw, prefix + reason, reason_font, 870, 2)
        for index, line in enumerate(lines):
            _text(draw, (132, y + 144 + index * 20), line, 15, color if index == 0 else TEXT, True)
        y += row_h

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    image.save(output_path, "PNG", optimize=True)
    return output_path
