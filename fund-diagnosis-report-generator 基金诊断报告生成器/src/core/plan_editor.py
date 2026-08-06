# -*- coding: utf-8 -*-
"""四方案模板编辑器（customtkinter，内嵌进主程序）。

为 frontend/data/plan_1~4.json 提供结构化编辑界面：
  - 方案标题 / 适合人群 / 各区块标题（Entry）
  - theme 10 个色值（颜色块 + hex 输入 + 点击拾色）
  - products（可编辑表格，≤5 行）
  - metrics（2 行）
  - features（特点卡片，可增删）
  - actions（A/B/C 纪律卡片，items 可增删）
  - metric_note / metric_source / idea / communication / risk_notice（文本框）

字段契约以 frontend/templates/plan_renderer.js 为准（真正渲染生效的字段）。
products / metrics 在生成报告时会被后端数据覆盖，这里编辑的是"模板默认值"。
"""
from __future__ import annotations

import json
from pathlib import Path

import customtkinter as ctk
from tkinter import colorchooser

import paths
# renderer 在 frontend/ 子目录, ensure_on_path 后裸 import(与 plan_adapter 一致)。
paths.ensure_on_path(paths.FRONTEND_DIR)
import renderer

ROOT = paths.PROJECT_ROOT
PLAN_DATA_DIR = ROOT / "frontend" / "data"

# theme 的 10 个 key + 中文标签
THEME_KEYS = [
    ("accent", "主色"),
    ("accent_dark", "主色深"),
    ("accent_soft", "主色浅"),
    ("accent_pale", "主色极浅"),
    ("accent_line", "主色线"),
    ("feature_a", "特点A"),
    ("feature_b", "特点B"),
    ("feature_c", "特点C"),
    ("warm", "暖色(收益)"),
    ("safe", "安全色(回撤)"),
]

# icon_type 可选项（与 plan_renderer.js 的 ICONS 对齐）
ICON_OPTIONS = ["calendar", "trophy", "shield", "network", "pie", "bars", "rocket", "target", "bulb"]


def _load_plan(plan_id: int) -> dict:
    path = PLAN_DATA_DIR / f"plan_{plan_id}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return _empty_plan()


def _save_plan(plan_id: int, data: dict) -> None:
    path = PLAN_DATA_DIR / f"plan_{plan_id}.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _empty_plan() -> dict:
    return {
        "plan_label": "", "title": "", "suitability": "",
        "portfolio_title": "", "performance_title": "", "features_title": "",
        "theme": {k: "#0648c6" for k, _ in THEME_KEYS},
        "products": [], "metrics": [], "features": [], "actions": [],
        "metric_note": "", "metric_source": "", "idea": "",
        "communication": "", "risk_notice": "",
    }


class _ColorRow(ctk.CTkFrame):
    """一个颜色项：色块（点击拾色）+ hex 输入框。"""

    def __init__(self, master, label: str, initial: str = "#0648c6"):
        super().__init__(master, fg_color="transparent")
        self._hex = ctk.StringVar(value=initial)
        ctk.CTkLabel(self, text=label, width=90, anchor="e").pack(side="left", padx=(0, 8))
        self.swatch = ctk.CTkButton(self, width=36, height=28, text="",
                                    fg_color=initial, hover_color=initial,
                                    command=self._pick)
        self.swatch.pack(side="left", padx=(0, 8))
        self.entry = ctk.CTkEntry(self, textvariable=self._hex, width=90)
        self.entry.pack(side="left")
        self._hex.trace_add("write", self._sync_swatch)

    def _pick(self):
        color = colorchooser.askcolor(color=self._hex.get())
        if color and color[1]:
            self._hex.set(color[1])
            self._sync_swatch()

    def _sync_swatch(self, *_):
        v = self._hex.get()
        try:
            self.swatch.configure(fg_color=v, hover_color=v)
        except Exception:
            pass

    def get(self) -> str:
        return self._hex.get().strip()


class _EditableTable(ctk.CTkFrame):
    """通用可编辑表格：每行一组 Entry，可增删行。"""

    def __init__(self, master, columns: list[tuple[str, str, int]], max_rows: int,
                 initial: list[dict] | None = None):
        """columns: [(字段key, 显示标签, 宽度), ...]; max_rows: 最大行数(0=不限)。"""
        super().__init__(master, fg_color="transparent")
        self._cols = columns
        self._max = max_rows
        self._rows: list[dict] = []  # 每项 {frame, vars: {key: StringVar}}
        # 表头
        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.pack(fill="x", pady=(0, 2))
        for _key, label, width in columns:
            ctk.CTkLabel(hdr, text=label, width=width, anchor="w",
                         font=ctk.CTkFont(size=12, weight="bold")).pack(side="left", padx=(0, 6))
        # 先创建增行按钮(避免 _add_row_data 调 _update_add_btn 时还没该属性)
        self.add_btn = ctk.CTkButton(self, text="+ 添加行", width=90, height=26,
                                     command=self._add_row_empty)
        # 加载初始行
        if initial:
            for item in initial:
                self._add_row_data(item)
        self.add_btn.pack(anchor="w", pady=(4, 0))
        self._update_add_btn()

    def _update_add_btn(self):
        if self._max and len(self._rows) >= self._max:
            self.add_btn.configure(state="disabled")
        else:
            self.add_btn.configure(state="normal")

    def _add_row_data(self, data: dict):
        frame = ctk.CTkFrame(self, fg_color="transparent")
        frame.pack(fill="x", pady=2)
        vars_ = {}
        for key, _label, width in self._cols:
            sv = ctk.StringVar(value=str(data.get(key, "")))
            vars_[key] = sv
            ctk.CTkEntry(frame, textvariable=sv, width=width).pack(side="left", padx=(0, 6))
        rm = ctk.CTkButton(frame, text="−", width=28, height=24,
                           command=lambda f=frame: self._del(f))
        rm.pack(side="left")
        self._rows.append({"frame": frame, "vars": vars_})
        self._update_add_btn()

    def _add_row_empty(self):
        self._add_row_data({key: "" for key, _, _ in self._cols})

    def _del(self, frame):
        frame.destroy()
        self._rows = [r for r in self._rows if r["frame"] is not frame]
        self._update_add_btn()

    def collect(self) -> list[dict]:
        return [{key: r["vars"][key].get().strip() for key, _, _ in self._cols} for r in self._rows]


class _ProductTable(_EditableTable):
    """产品表：在通用表格基础上加 锁定列 + 权重合计校验 + 一键平分。

    约定: 列里必须有 "weight" 字段(百分比, 如 "20%")。
    - 锁定: 每行一个勾选框。锁定的产品在生成报告时保留你的设置(不被诊断数据覆盖)。
    - 权重合计: 底部显示"权重合计 XX%", 不等于 100% 红色提示; "一键平分"按行数均分。
    """

    def __init__(self, master, columns, max_rows, initial=None):
        super().__init__(master, columns, max_rows, initial)
        # 在 add_btn 同一行插入合计标签 + 平分按钮
        self._sum_label = ctk.CTkLabel(self.add_btn.master, text="权重合计：--",
                                       font=ctk.CTkFont(size=12, weight="bold"))
        self._sum_label.pack(side="left", padx=(16, 0))
        self._split_btn = ctk.CTkButton(self.add_btn.master, text="一键平分",
                                        width=90, height=26, command=self._split_evenly)
        self._split_btn.pack(side="left", padx=(8, 0))
        self._refresh_sum()

    def _add_row_data(self, data: dict):
        super()._add_row_data(data)
        # 给最新一行追加"锁定"勾选框 + weight 的 trace
        if not self._rows:
            return
        row = self._rows[-1]
        frame = row["frame"]
        # 锁定状态(从 data.locked 读取, 默认 False)
        locked_var = ctk.BooleanVar(value=bool(data.get("locked", False)))
        row["locked_var"] = locked_var
        lock_cb = ctk.CTkCheckBox(frame, text="🔒", variable=locked_var, width=44)
        lock_cb.pack(side="left", padx=(4, 0))
        # weight 列 trace 实时刷新合计
        if "weight" in row["vars"]:
            row["vars"]["weight"].trace_add("write", lambda *_: self._refresh_sum())

    def _del(self, frame):
        super()._del(frame)
        self._refresh_sum()

    def collect(self) -> list[dict]:
        """收集每行数据, 含 locked 字段。"""
        result = []
        for r in self._rows:
            item = {key: r["vars"][key].get().strip() for key, _, _ in self._cols}
            item["locked"] = bool(r.get("locked_var") and r["locked_var"].get())
            result.append(item)
        return result

    @staticmethod
    def _parse_pct(text: str) -> float:
        """解析 "20%" / "20" 为 20.0; 无法解析返回 0。"""
        import re as _re
        m = _re.search(r"(\d+(?:\.\d+)?)", text or "")
        return float(m.group(1)) if m else 0.0

    def _refresh_sum(self):
        total = 0.0
        n = 0
        for r in self._rows:
            w = r["vars"].get("weight")
            if w is not None:
                total += self._parse_pct(w.get())
                n += 1
        ok = abs(total - 100.0) < 0.01
        color = "#0a8f3a" if ok else "#d6332f"
        hint = "（合计应为 100%）" if not ok and n > 0 else ""
        self._sum_label.configure(text=f"权重合计：{total:g}%{hint}", text_color=color)

    def _split_evenly(self):
        n = len(self._rows)
        if n == 0:
            return
        each = round(100.0 / n)
        diff = 100 - each * n
        for i, r in enumerate(self._rows):
            w = r["vars"].get("weight")
            if w is not None:
                val = each + (diff if i == n - 1 else 0)
                w.set(f"{val}%")
        self._refresh_sum()


class _ActionCard(ctk.CTkFrame):
    """A/B/C 纪律卡片：badge + title + items（可增删的多行文本）。"""

    def __init__(self, master, initial: dict | None = None):
        super().__init__(master, fg_color=("gray92", "gray20"), corner_radius=8)
        initial = initial or {}
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=10, pady=(8, 4))
        ctk.CTkLabel(top, text="徽标", width=40).pack(side="left", padx=(0, 6))
        self.var_badge = ctk.StringVar(value=initial.get("badge", ""))
        ctk.CTkEntry(top, textvariable=self.var_badge, width=50).pack(side="left", padx=(0, 12))
        ctk.CTkLabel(top, text="标题", width=40).pack(side="left", padx=(0, 6))
        self.var_title = ctk.StringVar(value=initial.get("title", ""))
        ctk.CTkEntry(top, textvariable=self.var_title).pack(side="left", fill="x", expand=True)
        # items 列表
        self._item_entries: list[ctk.CTkEntry] = []
        self._items_host = ctk.CTkFrame(self, fg_color="transparent")
        self._items_host.pack(fill="x", padx=10, pady=(0, 4))
        for item in initial.get("items", []):
            self._add_item_entry(item)
        bf = ctk.CTkFrame(self, fg_color="transparent")
        bf.pack(fill="x", padx=10, pady=(0, 8))
        ctk.CTkButton(bf, text="+ 条目", width=70, height=24, command=self._add_item_entry).pack(side="left")

    def _add_item_entry(self, value: str = ""):
        row = ctk.CTkFrame(self._items_host, fg_color="transparent")
        row.pack(fill="x", pady=2)
        sv = ctk.StringVar(value=value)
        ent = ctk.CTkEntry(row, textvariable=sv)
        ent.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ctk.CTkButton(row, text="−", width=28, height=22,
                      command=lambda r=row: self._del_item(r, ent)).pack(side="left")
        self._item_entries.append(ent)

    def _del_item(self, row, ent):
        row.destroy()
        self._item_entries = [e for e in self._item_entries if e is not ent]

    def collect(self) -> dict:
        return {
            "badge": self.var_badge.get().strip(),
            "title": self.var_title.get().strip(),
            "items": [e.get().strip() for e in self._item_entries if e.get().strip()],
        }


class _PlanEditor(ctk.CTkFrame):
    """单个方案的编辑器（挂在某个父容器内）。"""

    def __init__(self, master, plan_id: int, log_func=None):
        super().__init__(master, fg_color="transparent")
        self.plan_id = plan_id
        self.log_func = log_func or (lambda m: None)
        self._data = _load_plan(plan_id)
        self._build()
        self._load_into_ui()

    def _build(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)  # 让 scroll 区纵向填满整个方案 Tab
        scroll = ctk.CTkScrollableFrame(self, fg_color="transparent")
        scroll.grid(row=0, column=0, sticky="nsew")
        scroll.grid_columnconfigure(0, weight=1)
        self._scroll = scroll
        r = 0

        # 标题区
        ctk.CTkLabel(scroll, text="基本信息", font=ctk.CTkFont(size=14, weight="bold")).grid(
            row=r, column=0, sticky="w", pady=(0, 4)); r += 1
        self.ent_label = self._entry_row(scroll, r, "方案标签", self._data.get("plan_label", "")); r += 1
        self.ent_title = self._entry_row(scroll, r, "标题", self._data.get("title", "")); r += 1
        self.ent_suit = self._entry_row(scroll, r, "适合人群", self._data.get("suitability", "")); r += 1
        self.ent_portfolio = self._entry_row(scroll, r, "产品表标题", self._data.get("portfolio_title", "")); r += 1
        self.ent_perf = self._entry_row(scroll, r, "表现标题", self._data.get("performance_title", "")); r += 1
        self.ent_feat = self._entry_row(scroll, r, "特点标题", self._data.get("features_title", "")); r += 1

        # 主题色
        ctk.CTkLabel(scroll, text="主题配色", font=ctk.CTkFont(size=14, weight="bold")).grid(
            row=r, column=0, sticky="w", pady=(12, 4)); r += 1
        theme_wrap = ctk.CTkFrame(scroll, fg_color="transparent")
        theme_wrap.grid(row=r, column=0, sticky="ew"); r += 1
        self._color_rows: dict[str, _ColorRow] = {}
        theme = self._data.get("theme", {})
        for i, (key, label) in enumerate(THEME_KEYS):
            cr = _ColorRow(theme_wrap, label, theme.get(key, "#0648c6"))
            cr.grid(row=i // 2, column=i % 2, sticky="w", padx=(0, 12), pady=2)
            self._color_rows[key] = cr

        # 产品表(锁定 + 图标/评级/备注 + 权重合计校验 + 一键平分)
        ctk.CTkLabel(scroll, text="产品构成（≤5只）",
                     font=ctk.CTkFont(size=14, weight="bold")).grid(
            row=r, column=0, sticky="w", pady=(12, 4)); r += 1
        prod_tip = ctk.CTkLabel(
            scroll,
            text="🔒 勾选锁定的产品：生成报告时原样保留你的设置，不被诊断数据覆盖；未锁定的按诊断数据生成。\n"
                 "图标可选: shield/pie/bars/rocket/network/balance/target/bulb   评级可选: 优秀/良好/一般/稍差/较差",
            text_color="gray60", font=ctk.CTkFont(size=11), justify="left")
        prod_tip.grid(row=r, column=0, sticky="w", padx=4, pady=(0, 2)); r += 1
        self.tbl_products = _ProductTable(
            scroll,
            columns=[("name", "名称", 190), ("code", "代码", 70), ("role", "定位", 150),
                     ("weight", "权重", 55), ("icon_type", "图标", 80),
                     ("rating", "评级", 70), ("note", "备注", 160)],
            max_rows=5, initial=self._data.get("products", []))
        self.tbl_products.grid(row=r, column=0, sticky="ew"); r += 1

        # 指标
        ctk.CTkLabel(scroll, text="核心指标（2条，会被当次诊断数据覆盖）",
                     font=ctk.CTkFont(size=14, weight="bold")).grid(
            row=r, column=0, sticky="w", pady=(12, 4)); r += 1
        self.tbl_metrics = _EditableTable(
            scroll,
            columns=[("icon_type", "图标", 90), ("label", "标签", 180), ("value", "数值", 100), ("tone", "色调", 70)],
            max_rows=2, initial=self._data.get("metrics", []))
        self.tbl_metrics.grid(row=r, column=0, sticky="ew"); r += 1

        # 特点
        ctk.CTkLabel(scroll, text="组合特点（图标|标题|描述|颜色）",
                     font=ctk.CTkFont(size=14, weight="bold")).grid(
            row=r, column=0, sticky="w", pady=(12, 4)); r += 1
        self.tbl_features = _EditableTable(
            scroll,
            columns=[("icon_type", "图标", 90), ("title", "标题", 140), ("desc", "描述", 200), ("color", "颜色", 80)],
            max_rows=5, initial=self._data.get("features", []))
        self.tbl_features.grid(row=r, column=0, sticky="ew"); r += 1

        # 纪律卡片
        ctk.CTkLabel(scroll, text="操作纪律（A/B/C 卡片）",
                     font=ctk.CTkFont(size=14, weight="bold")).grid(
            row=r, column=0, sticky="w", pady=(12, 4)); r += 1
        self._action_cards: list[_ActionCard] = []
        self._action_host = ctk.CTkFrame(scroll, fg_color="transparent")
        self._action_host.grid(row=r, column=0, sticky="ew"); r += 1
        for act in self._data.get("actions", [])[:3]:
            card = _ActionCard(self._action_host, act)
            card.pack(fill="x", pady=4)
            self._action_cards.append(card)

        # 文本字段
        ctk.CTkLabel(scroll, text="说明文本", font=ctk.CTkFont(size=14, weight="bold")).grid(
            row=r, column=0, sticky="w", pady=(12, 4)); r += 1
        self.txt_note = self._textbox(scroll, r, "指标说明", self._data.get("metric_note", "")); r += 1
        self.txt_source = self._textbox(scroll, r, "数据来源", self._data.get("metric_source", "")); r += 1
        self.txt_idea = self._textbox(scroll, r, "方案思路", self._data.get("idea", "")); r += 1
        self.txt_comm = self._textbox(scroll, r, "沟通要点", self._data.get("communication", "")); r += 1
        ctk.CTkLabel(scroll, text="风险提示（留空则用默认风险文案）", text_color="gray60").grid(
            row=r, column=0, sticky="w", padx=14); r += 1
        self.txt_risk = self._textbox(scroll, r, "", self._data.get("risk_notice", "")); r += 1

        # 保存 + 预览
        bf = ctk.CTkFrame(scroll, fg_color="transparent")
        bf.grid(row=r, column=0, sticky="w", pady=(12, 8))
        ctk.CTkButton(bf, text="💾 保存模板", width=140, command=self.save).pack(side="left", padx=(0, 8))
        ctk.CTkButton(bf, text="生成预览 PNG", width=140, command=self.preview).pack(side="left")

    def _entry_row(self, parent, row, label, value) -> ctk.CTkEntry:
        f = ctk.CTkFrame(parent, fg_color="transparent")
        f.grid(row=row, column=0, sticky="ew", padx=4, pady=3)
        f.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(f, text=label, width=90, anchor="e").grid(row=0, column=0, padx=(0, 8))
        ent = ctk.CTkEntry(f, textvariable=ctk.StringVar(value=value))
        ent.grid(row=0, column=1, sticky="ew")
        return ent

    def _textbox(self, parent, row, label, value) -> ctk.CTkTextbox:
        if label:
            ctk.CTkLabel(parent, text=label, anchor="w").grid(row=row, column=0, sticky="w", padx=4, pady=(4, 0))
            row += 1
        tb = ctk.CTkTextbox(parent, height=60)
        tb.grid(row=row, column=0, sticky="ew", padx=4, pady=2)
        if value:
            tb.insert("1.0", value)
        return tb

    def _load_into_ui(self):
        pass  # 已在 _build 时直接用 _data 填充

    def collect(self) -> dict:
        products = self.tbl_products.collect()
        for i, p in enumerate(products, 1):
            p["index"] = str(i)
        return {
            "plan_label": self.ent_label.get(),
            "title": self.ent_title.get(),
            "suitability": self.ent_suit.get(),
            "portfolio_title": self.ent_portfolio.get(),
            "performance_title": self.ent_perf.get(),
            "features_title": self.ent_feat.get(),
            "theme": {k: cr.get() for k, cr in self._color_rows.items()},
            "products": products,
            "metrics": self.tbl_metrics.collect(),
            "features": self.tbl_features.collect(),
            "actions": [c.collect() for c in self._action_cards],
            "metric_note": self.txt_note.get("1.0", "end").strip(),
            "metric_source": self.txt_source.get("1.0", "end").strip(),
            "idea": self.txt_idea.get("1.0", "end").strip(),
            "communication": self.txt_comm.get("1.0", "end").strip(),
            "risk_notice": self.txt_risk.get("1.0", "end").strip(),
        }

    def save(self):
        try:
            data = self.collect()
            _save_plan(self.plan_id, data)
            self.log_func(f"方案{self.plan_id} 模板已保存。")
            from tkinter import messagebox
            messagebox.showinfo("已保存", f"方案{self.plan_id} 模板已保存。")
        except Exception as exc:
            from tkinter import messagebox
            messagebox.showerror("保存失败", str(exc))

    def preview(self):
        try:
            data = self.collect()
            import tempfile
            tmp = Path(tempfile.gettempdir()) / f"plan_{self.plan_id}_preview.png"
            html_tmp = Path(tempfile.gettempdir()) / f"plan_{self.plan_id}_preview.html"
            renderer.render_plan_html(self.plan_id, data=data, output_path=html_tmp)
            ok = renderer.export_png(html_tmp, tmp, data=data)
            if ok and tmp.exists():
                import webbrowser
                webbrowser.open(tmp.resolve().as_uri())
                self.log_func(f"方案{self.plan_id} 预览已生成。")
            else:
                from tkinter import messagebox
                messagebox.showwarning("预览", "预览图生成失败，请检查浏览器/截图工具。")
        except Exception as exc:
            from tkinter import messagebox
            messagebox.showerror("预览失败", str(exc))


def build_plan_editor_into(parent, log_func=None):
    """在 parent 内构建四方案编辑器（4 个 Tab + 一键保存全部）。返回宿主 frame。"""
    host = ctk.CTkFrame(parent, fg_color="transparent")
    host.pack(fill="both", expand=True)
    host.grid_rowconfigure(1, weight=1)
    host.grid_columnconfigure(0, weight=1)

    top = ctk.CTkFrame(host, fg_color="transparent")
    top.grid(row=0, column=0, sticky="ew", pady=(0, 6))

    tabview = ctk.CTkTabview(host)
    tabview.grid(row=1, column=0, sticky="nsew")
    editors: list[_PlanEditor] = []
    for plan_id in renderer.plan_ids():
        tab = tabview.add(f"方案{plan_id}")
        ed = _PlanEditor(tab, plan_id, log_func=log_func)
        ed.pack(fill="both", expand=True)
        editors.append(ed)

    def save_all():
        for ed in editors:
            data = ed.collect()
            _save_plan(ed.plan_id, data)
        log_func("全部方案模板已保存。")
        from tkinter import messagebox
        messagebox.showinfo("已保存", "4 个方案模板已全部保存。")

    ctk.CTkButton(top, text="💾 一键保存全部方案", width=180, command=save_all).pack(side="left")
    return host
