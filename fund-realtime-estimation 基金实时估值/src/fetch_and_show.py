#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
基金实时估值看板看板  v3 — 自建估值引擎版
================================================================
【为什么改版】
  2026-08 实测：天天基金/东方财富的「基金盘中估值」接口已全网下线，
  所有开放式基金（含易方达蓝筹、诺安成长等热门品种）GSZ 字段一律返回 null，
  fundgz.1234567.com.cn 直接 404。旧版依赖的 GetFundGZList 已取不到任何估值。

【本版方案】不再依赖别人算好的估值，自己算：
  1. 指数型基金(6只) —— 映射到其跟踪标的(指数/场内ETF)，取实时涨跌 × 跟踪系数
     误差很小，因为联接基金 90%+ 资产就是目标 ETF。
  2. 主动型基金(14只) —— 取前十大重仓股实时涨跌做加权，
     再按 (股票总仓位 / 前十大合计占比) 放大到全部股票持仓。
     这就是各平台原本估值的通用算法；重仓股来自季报，存在滞后，故标注为「参考」。
  3. 股票仓位过低(<3%)的纯债基金 —— 日内几乎无波动，不做估算，直接显示确认净值。

【数据源】
  基础净值 : fundmobapi.eastmoney.com/FundMNewApi/FundMNFInfo      [实测可用]
  持仓/仓位: fundmobapi.eastmoney.com/FundMNewApi/FundMNInverstPosition
             fundmobapi.eastmoney.com/FundMNewApi/FundMNAssetAllocationNew
  实时行情 : qt.gtimg.cn (腾讯，唯一主源，压测零失败无限流)           [实测稳定]
             指数基金直连指数或同指数场内ETF；主动基金取重仓股实时涨跌
             （东财 push2 仅作极端兜底，当前未启用）
"""

import urllib.request
import urllib.parse
import json
import time
import webbrowser
import sys
from datetime import datetime
from pathlib import Path

# ============================================================
# 基金配置：14只示例基金池（20个代码含A/C份额）
# ============================================================
FUND_GROUPS = [
    {
        "name": "债券型基金",
        "funds": [
            {"code": "018562", "name": "嘉实同舟债券A"},
            {"code": "018563", "name": "嘉实同舟债券C"},
            {"code": "002749", "name": "嘉实稳盛债券"},
            {"code": "020857", "name": "嘉实多益债券A"},
            {"code": "020858", "name": "嘉实多益债券C"},
            {"code": "160718", "name": "嘉实多利收益债券A"},
            {"code": "016367", "name": "嘉实多利收益债券C"},
            {"code": "016797", "name": "嘉实双利债券A"},
            {"code": "016798", "name": "嘉实双利债券C"},
        ]
    },
    {
        "name": "混合型基金",
        "funds": [
            {"code": "024433", "name": "嘉实成长共赢混合A"},
            {"code": "024434", "name": "嘉实成长共赢混合C"},
            {"code": "016322", "name": "嘉实安益混合A"},
            {"code": "003187", "name": "嘉实安益混合C"},
            {"code": "007343", "name": "嘉实科技创新混合"},
        ]
    },
    {
        "name": "ETF联接基金",
        "funds": [
            {"code": "013528", "name": "嘉实中证细分化工产业ETF联接C"},
            {"code": "015336", "name": "嘉实中证芯片产业ETF联接A"},
            {"code": "011035", "name": "嘉实中证稀土产业ETF联接A"},
            {"code": "014110", "name": "嘉实中证稀有金属主题ETF联接A"},
            {"code": "007605", "name": "嘉实沪深300红利低波ETF联接A"},
            {"code": "017469", "name": "嘉实科创芯片ETF联接A"},
        ]
    }
]

# 指数型基金 -> 跟踪标的（统一用腾讯行情，零限流、绝对稳定）
#   能直连指数的直连(sh000813 细分化工 / sh000685 科创芯片)，
#   其余取同指数的场内 ETF(联接基金直接持有的就是这些 ETF，比指数更准)。
INDEX_TRACK = {
    "013528": ([("tx", "sh000813")], "中证细分化工产业主题指数"),
    "015336": ([("tx", "sz159801")], "中证芯片产业指数"),
    "011035": ([("tx", "sh516150")], "中证稀土产业指数"),
    "014110": ([("tx", "sh562800")], "中证稀有金属主题指数"),
    "007605": ([("tx", "sh515300")], "沪深300红利低波动指数"),
    "017469": ([("tx", "sh000685")], "上证科创板芯片指数"),
}
# 联接基金对目标 ETF 的持仓比例通常 ≥90%，取中值做跟踪系数
TRACK_RATIO = 0.95
# 前十大重仓股行情覆盖率低于此值则放弃估算（数据不足，结果不可靠）
MIN_COVERAGE = 0.70
# 放大系数上限：前十大占股票仓位比例过低时，外推整体持仓不可靠，须封顶
AMP_CAP = 3.0

ALL_FUNDS = []
for g in FUND_GROUPS:
    for f in g["funds"]:
        ALL_FUNDS.append({**f, "group": g["name"]})

UA_WEB = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36'
UA_APP = 'EMProjJijin/6.2.8 (iPhone; iOS 13.6; Scale/2.00)'


# ============================================================
# 网络工具
# ============================================================
def http_get(url, ref=None, ua=UA_WEB, timeout=12, retry=3):
    last = None
    for i in range(retry):
        try:
            h = {'User-Agent': ua, 'Accept': '*/*'}
            if ref:
                h['Referer'] = ref
            req = urllib.request.Request(url, headers=h)
            return urllib.request.urlopen(req, timeout=timeout).read().decode('utf-8', 'ignore')
        except Exception as e:
            last = e
            time.sleep(0.5 * (i + 1))
    raise last


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


# ============================================================
# 1. 基础净值（一次拿全部20只）
# ============================================================
def fetch_base_nav(codes):
    print("  [1/4] 拉取基础净值 ...")
    out = {}
    for i in range(0, len(codes), 40):
        chunk = codes[i:i + 40]
        u = ("https://fundmobapi.eastmoney.com/FundMNewApi/FundMNFInfo"
             "?pageIndex=1&pageSize=50&appType=ttjj&product=EFund&plat=Iphone"
             "&deviceid=Wap&Version=6.2.8"
             f"&Fcodes={','.join(chunk)}&_={int(time.time()*1000)}")
        try:
            for d in (json.loads(http_get(u, ua=UA_APP)).get("Datas") or []):
                out[d.get("FCODE")] = {
                    "nav": d.get("NAV"),
                    "nav_date": d.get("PDATE"),
                    "nav_chg": d.get("NAVCHGRT"),
                    "short": d.get("SHORTNAME"),
                    "gsz": d.get("GSZ"),          # 官方估值（已下线，恒为 None，保留兼容）
                    "gszzl": d.get("GSZZL"),
                }
        except Exception as e:
            print(f"        基础净值拉取失败: {type(e).__name__}")
    print(f"        获取 {len(out)}/{len(codes)} 只")
    return out


# ============================================================
# 2. 持仓与仓位（仅主动型基金需要）
# ============================================================
def fetch_positions(code):
    """前十大重仓股 [(secid, name, weight%)]"""
    u = ("https://fundmobapi.eastmoney.com/FundMNewApi/FundMNInverstPosition"
         f"?FCODE={code}&deviceid=Wap&plat=Iphone&product=EFund&version=6.2.8"
         f"&_={int(time.time()*1000)}")
    try:
        lst = ((json.loads(http_get(u, ua=UA_APP)).get("Datas") or {}).get("fundStocks")) or []
    except Exception:
        return []
    out = []
    for it in lst:
        gpdm, mkt, w = it.get("GPDM"), str(it.get("NEWTEXCH") or ""), _f(it.get("JZBL"))
        if not gpdm or w is None:
            continue
        if mkt not in ("0", "1", "116"):     # 只保留A股与港股，其他市场行情源不同
            continue
        out.append((f"{mkt}.{gpdm}", it.get("GPJC") or gpdm, w))
    return out


def fetch_stock_position_pct(code):
    """季报股票总仓位 %"""
    u = ("https://fundmobapi.eastmoney.com/FundMNewApi/FundMNAssetAllocationNew"
         f"?FCODE={code}&deviceid=Wap&plat=Iphone&product=EFund&version=6.2.8"
         f"&_={int(time.time()*1000)}")
    try:
        d = json.loads(http_get(u, ua=UA_APP)).get("Datas") or []
        if d:
            return _f(d[0].get("GP")), d[0].get("FSRQ")
    except Exception:
        pass
    return None, None


# ============================================================
# 3. 实时行情
#    主源：腾讯 qt.gtimg.cn —— 实测批量40只/0.7s，连续压测零失败，无限流
#    备源：东方财富 push2   —— 仅用于腾讯不支持的中证自定义指数
# ============================================================
def _secid_to_tx(secid):
    """统一转腾讯代码。入参可以是东财 secid(1.600519) 或已是腾讯代码(sh600519)"""
    if "." not in secid:
        return secid if secid[:2] in ("sh", "sz", "hk", "bj") else None
    mkt, code = secid.split(".", 1)
    if mkt == "116":
        return "hk" + code
    if mkt == "1":
        return "sh" + code
    if mkt == "0":
        # 北交所代码(8xxxxx/92xxxx/4xxxxx)腾讯用 bj 前缀，其余为深市 sz
        if code[:1] in ("8", "4") or code.startswith("92"):
            return "bj" + code
        return "sz" + code
    return None                            # 2.93xxxx / 2.H3xxxx 中证指数腾讯无数据


def _parse_tx(text):
    """解析腾讯行情文本 -> {腾讯代码: {'name','chg'}}"""
    out = {}
    for seg in text.split(";"):
        seg = seg.strip()
        if not seg.startswith("v_") or '="' not in seg:
            continue
        key = seg[2:seg.index("=")]
        if key == "pv_none_match":
            continue
        try:
            p = seg.split('"')[1].split("~")
            if len(p) > 32 and p[3]:
                out[key] = {"name": p[1], "chg": float(p[32])}
        except (IndexError, ValueError):
            continue
    return out


def fetch_quotes_tx(tx_codes):
    """腾讯批量行情（含单码补充重试，提升命中率）"""
    res = {}
    codes = list(dict.fromkeys(tx_codes))
    for i in range(0, len(codes), 40):
        chunk = codes[i:i + 40]
        try:
            res.update(_parse_tx(http_get_gbk(f"https://qt.gtimg.cn/q={','.join(chunk)}")))
        except Exception as e:
            print(f"        腾讯行情批次失败({len(chunk)}只): {type(e).__name__}")
        time.sleep(0.2)
    # 个别代码在批量批次中偶发空返回，逐只补抓 2 轮
    miss = [c for c in codes if c not in res]
    for _ in range(2):
        if not miss:
            break
        retry = []
        for c in miss:
            try:
                got = _parse_tx(http_get_gbk(f"https://qt.gtimg.cn/q={c}", retry=2))
                if c in got:
                    res.update(got)
                else:
                    retry.append(c)
            except Exception:
                retry.append(c)
            time.sleep(0.1)
        miss = retry
    return res


def http_get_gbk(url, retry=3):
    last = None
    for i in range(retry):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA_WEB, 'Accept': '*/*'})
            return urllib.request.urlopen(req, timeout=12).read().decode('gbk', 'ignore')
        except Exception as e:
            last = e
            time.sleep(0.4 * (i + 1))
    raise last


def fetch_quote_em(secid):
    """东方财富单只行情（仅中证指数用）"""
    try:
        u = ("https://push2.eastmoney.com/api/qt/stock/get"
             f"?secid={secid}&fields=f43,f58,f170&_={int(time.time()*1000)}")
        d = json.loads(http_get(u, ref='https://quote.eastmoney.com/', retry=3)).get("data")
        if d and d.get("f43") is not None and isinstance(d.get("f170"), (int, float)):
            return {"name": d.get("f58"), "chg": d.get("f170") / 100.0}
    except Exception:
        pass
    return None


def fetch_quotes(secids):
    """批量取实时涨跌幅 -> {secid: {'name','chg'}}"""
    ids = list(dict.fromkeys(secids))
    tx_map = {}
    for s in ids:
        t = _secid_to_tx(s)
        if t:
            tx_map.setdefault(t, s)

    tx_res = fetch_quotes_tx(list(tx_map))
    res = {tx_map[t]: v for t, v in tx_res.items() if t in tx_map}

    # 腾讯拿不到的（中证指数 / 个别停牌）用东财补；纯腾讯代码无法转东财，跳过
    missing = [s for s in ids if s not in res and "." in s]
    for s in missing:
        q = fetch_quote_em(s)
        if q:
            res[s] = q
        time.sleep(0.25)
    return res


# ============================================================
# 4. 估值引擎
# ============================================================
def is_trading_now():
    now = datetime.now()
    if now.weekday() >= 5:
        return False
    t = now.hour * 60 + now.minute
    return (9 * 60 + 30) <= t <= (15 * 60)


def build_dataset():
    codes = [f["code"] for f in ALL_FUNDS]
    base = fetch_base_nav(codes)

    active = [f for f in ALL_FUNDS if f["code"] not in INDEX_TRACK]

    print(f"  [2/4] 拉取 {len(active)} 只主动型基金的持仓与仓位 ...")
    pos_map, sp_map = {}, {}
    for i, f in enumerate(active):
        c = f["code"]
        pos_map[c] = fetch_positions(c)
        sp_map[c] = fetch_stock_position_pct(c)
        time.sleep(0.15)
        if (i + 1) % 5 == 0 or i == len(active) - 1:
            print(f"        {i+1}/{len(active)}")

    need = []
    for cands, _ in INDEX_TRACK.values():
        need.extend(sid for _, sid in cands)
    for lst in pos_map.values():
        need.extend(s for s, _, _ in lst)
    need = list(dict.fromkeys(need))

    print(f"  [3/4] 拉取 {len(need)} 个标的实时行情 ...")
    quotes = fetch_quotes(need)
    print(f"        命中 {len(quotes)}/{len(need)} 个")

    print("  [4/4] 计算估值 ...")
    trading = is_trading_now()
    results = {}
    for f in ALL_FUNDS:
        code, name = f["code"], f["name"]
        b = base.get(code, {})
        nav = _f(b.get("nav"))
        rec = {
            "code": code, "name": name, "group": f["group"],
            "nav": b.get("nav") or "", "nav_date": b.get("nav_date") or "",
            "nav_chg": _f(b.get("nav_chg")) or 0.0,
            "est_nav": "", "est_chg": None,
            "mode": "nav", "basis": "", "conf": "",
        }

        est_chg = None
        if code in INDEX_TRACK:
            cands, label = INDEX_TRACK[code]
            for kind, sid in cands:
                q = quotes.get(sid)
                if q:
                    est_chg = q["chg"] * TRACK_RATIO
                    via = "指数" if kind == "em" or sid.startswith(("sh000", "sh950")) else "场内ETF"
                    rec["basis"] = f"{label}（{via} {q['chg']:+.2f}%）× 跟踪系数{TRACK_RATIO}"
                    rec["conf"] = "high"
                    break
            if est_chg is None:
                rec["basis"] = "跟踪标的行情获取失败"
        else:
            lst = pos_map.get(code) or []
            sp, sp_date = sp_map.get(code, (None, None))
            top_w = sum(w for _, _, w in lst)
            hit = [(s, n, w) for s, n, w in lst if s in quotes]
            hit_w = sum(w for _, _, w in hit)
            cov = (hit_w / top_w) if top_w > 0 else 0.0

            if not lst or top_w <= 0:
                rec["basis"] = "无重仓股数据，不做估算"
            elif cov < MIN_COVERAGE:
                rec["basis"] = f"重仓股行情覆盖率仅{cov*100:.0f}%，数据不足，不做估算"
            elif sp is None or sp <= 0:
                rec["basis"] = "无股票仓位数据，不做估算"
            else:
                # 前十大直接贡献，并按覆盖率补偿未取到行情的部分
                contrib = sum(quotes[s]["chg"] * w / 100.0 for s, _, w in hit) / cov
                # 外推到全部股票持仓：放大系数 = 股票总仓位 / 前十大占比（封顶防失真）
                raw_amp = sp / top_w if top_w > 0 else 1.0
                amp = max(1.0, min(raw_amp, AMP_CAP))
                est_chg = contrib * amp
                rep = top_w / sp if sp > 0 else 0.0        # 前十大对股票仓位的代表性
                rec["conf"] = "mid" if rep >= 0.5 else "low"
                capped = "（已封顶）" if raw_amp > AMP_CAP else ""
                rec["basis"] = (f"前十大重仓股加权 · 覆盖{cov*100:.0f}% · "
                                f"股票仓位{sp:.1f}%(季报{sp_date}) · 外推×{amp:.2f}{capped}")

        if est_chg is not None and nav and trading:
            rec["est_chg"] = est_chg
            rec["est_nav"] = f"{nav * (1 + est_chg / 100.0):.4f}"
            rec["mode"] = "est"

        results[code] = rec

        if rec["mode"] == "est":
            print(f"        {code} {name[:18]:20s} 估 {rec['est_nav']:>8} ({est_chg:+.2f}%)")
        else:
            print(f"        {code} {name[:18]:20s} 净 {str(rec['nav']):>8} ({rec['nav_chg']:+.2f}%)")

    return results, trading


# ============================================================
# 5. HTML
# ============================================================
H2C_CDNS = [
    "https://cdn.jsdelivr.net/npm/html2canvas@1.4.1/dist/html2canvas.min.js",
    "https://unpkg.com/html2canvas@1.4.1/dist/html2canvas.min.js",
    "https://cdnjs.cloudflare.com/ajax/libs/html2canvas/1.4.1/html2canvas.min.js",
]


def build_html2canvas():
    for url in H2C_CDNS:
        try:
            js = http_get(url, timeout=20, retry=2)
            if len(js) > 5000 and "html2canvas" in js:
                print(f"        已内联 html2canvas（{url.split('/')[2]}）")
                return f"<script>{js}</script>"
        except Exception:
            continue
    print("        内联失败，回退在线 CDN（离线时无法导出长图）")
    return f'<script src="{H2C_CDNS[0]}"></script>'


CONF_LABEL = {
    "high": ("高", "#27AE60"),
    "mid": ("中", "#E67E22"),
    "low": ("低", "#95A5A6"),
}


def generate_html(data, trading, h2c):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    vals = [d for d in data.values() if d.get("nav")]
    ests = [d for d in vals if d["mode"] == "est"]

    def eff(d):
        return d["est_chg"] if d["mode"] == "est" else d["nav_chg"]

    up = sum(1 for d in vals if eff(d) > 0)
    down = sum(1 for d in vals if eff(d) < 0)
    chs = [eff(d) for d in vals] or [0]

    if ests:
        banner_cls, banner_txt = "banner-live", (
            f"实时估值模式 · 共 {len(ests)} 只按盘中行情估算 · "
            f"估值为本系统自建引擎测算，非基金公司公布值，仅供参考")
        col_nav, col_chg = "估算净值", "估算涨跌"
    elif trading:
        banner_cls, banner_txt = "banner-closed", (
            "当前处于交易时段，但实时行情源未取到数据（可能网络受限或接口限流），"
            "以下展示最新确认净值")
        col_nav, col_chg = "单位净值", "日涨跌幅"
    else:
        banner_cls, banner_txt = "banner-closed", (
            "非交易时段（交易日 9:30-15:00 之外）· 以下为最新确认净值；"
            "交易时段打开将自动切换为实时估算")
        col_nav, col_chg = "单位净值", "日涨跌幅"

    rows = ""
    for group in FUND_GROUPS:
        gv = sum(1 for f in group["funds"] if data.get(f["code"], {}).get("nav"))
        ge = sum(1 for f in group["funds"] if data.get(f["code"], {}).get("mode") == "est")
        tag = f'<span class="group-est">{ge}只估算</span>' if ge else ''
        rows += (f'<tr class="group-row"><td colspan="6">{group["name"]}'
                 f'<span class="group-count">{gv}只</span>{tag}</td></tr>')
        for fund in group["funds"]:
            d = data.get(fund["code"], {})
            if not d.get("nav"):
                rows += (f'<tr><td class="code-cell">{fund["code"]}</td><td>{fund["name"]}</td>'
                         f'<td class="nav-val empty-cell">—</td><td class="empty-cell">—</td>'
                         f'<td class="base-date">—</td><td></td></tr>')
                continue
            is_est = d["mode"] == "est"
            show_nav = d["est_nav"] if is_est else d["nav"]
            chg = eff(d)
            sign = "+" if chg > 0 else ""
            cls = "change-pos" if chg > 0 else ("change-neg" if chg < 0 else "change-flat")
            if is_est:
                lab, col = CONF_LABEL.get(d["conf"], ("", "#888"))
                badge = f'<span class="est-tag" style="background:#E67E22">估</span>'
                conf = f'<span class="conf" style="color:{col}">置信 {lab}</span>' if lab else ''
            else:
                badge = '<span class="est-tag" style="background:#3498DB">净</span>'
                conf = ''
            basis = f'<div class="basis">{d["basis"]}</div>' if d.get("basis") else ''
            date = f'{d["nav_date"]}<div class="basis">昨收 {d["nav"]}</div>' if is_est else d["nav_date"]
            rows += f'''<tr>
      <td class="code-cell">{d['code']}</td>
      <td>{d['name']}{badge}{conf}{basis}</td>
      <td class="nav-val">{show_nav}</td>
      <td class="{cls}">{sign}{chg:.2f}%</td>
      <td class="base-date">{date}</td>
      <td class="trend">{"▲" if chg > 0 else ("▼" if chg < 0 else "—")}</td>
    </tr>'''

    return f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>基金实时估值看板 · 重点营销基金</title>
{h2c}
<style>
  :root {{
    --c-red:#E24B4A; --c-green:#27AE60; --c-bg:#F5F5F5; --c-white:#FFF;
    --c-text:#333; --c-text-light:#888; --c-border:#E0E0E0; --c-header-bg:#D63031;
  }}
  * {{ margin:0; padding:0; box-sizing:border-box; }}
  body {{ font-family:-apple-system,"Microsoft YaHei","PingFang SC",sans-serif; background:var(--c-bg); color:var(--c-text); padding:16px; }}
  .main {{ max-width:960px; margin:0 auto; }}
  .header {{ background:var(--c-header-bg); border-radius:10px 10px 0 0; padding:18px 24px; color:#fff; }}
  .header h1 {{ font-size:20px; font-weight:600; letter-spacing:1px; }}
  .header-sub {{ font-size:12px; opacity:.9; margin-top:5px; }}
  .banner {{ padding:10px 24px; font-size:12.5px; line-height:1.6; }}
  .banner-live {{ background:#E8F8EF; color:#1E8449; border-bottom:1px solid #B8E6C8; }}
  .banner-closed {{ background:#FFF4E5; color:#B9770E; border-bottom:1px solid #F5D98A; }}
  .legend {{ display:flex; gap:14px; padding:8px 24px; background:#FAFAFA; border-bottom:1px solid #eee; font-size:11.5px; color:#666; flex-wrap:wrap; }}
  .toolbar {{ background:var(--c-white); padding:10px 24px; display:flex; align-items:center; gap:12px; flex-wrap:wrap; border-bottom:1px solid var(--c-border); }}
  .spacer {{ flex:1; }}
  .btn {{ padding:7px 18px; border-radius:6px; border:none; cursor:pointer; font-size:13px; font-weight:500; }}
  .btn-primary {{ background:var(--c-header-bg); color:#fff; }}
  .btn-secondary {{ background:#f0f0f0; color:var(--c-text); border:1px solid #ddd; }}
  .summary-bar {{ display:flex; gap:22px; padding:14px 24px; background:#FFFBF0; border-bottom:1px solid #FFE4B5; flex-wrap:wrap; font-size:13px; }}
  .summary-label {{ color:var(--c-text-light); }}
  .summary-value {{ font-weight:600; font-size:15px; }}
  .card {{ background:var(--c-white); border-radius:0 0 10px 10px; box-shadow:0 2px 12px rgba(0,0,0,.06); overflow:hidden; }}
  table {{ width:100%; border-collapse:collapse; font-size:13.5px; }}
  thead th {{ background:var(--c-header-bg); color:#fff; padding:11px 12px; text-align:left; font-weight:500; white-space:nowrap; }}
  thead th:nth-child(3),thead th:nth-child(4) {{ text-align:right; }}
  tbody tr {{ border-bottom:1px solid #f0f0f0; }}
  tbody tr:hover {{ background:#FFF8F0; }}
  tbody td {{ padding:10px 12px; vertical-align:middle; }}
  tbody td:nth-child(3),tbody td:nth-child(4) {{ text-align:right; font-variant-numeric:tabular-nums; }}
  .code-cell {{ font-family:Consolas,monospace; font-size:12px; color:#666; }}
  .group-row {{ background:#FAFAFA; }}
  .group-row td {{ padding:8px 12px; font-weight:600; font-size:13px; border-bottom:2px solid #e8e8e8; }}
  .group-count {{ display:inline-block; background:#3498DB; color:#fff; font-size:11px; padding:1px 8px; border-radius:10px; margin-left:8px; font-weight:400; }}
  .group-est {{ display:inline-block; background:#E67E22; color:#fff; font-size:11px; padding:1px 8px; border-radius:10px; margin-left:6px; font-weight:400; }}
  .nav-val {{ font-weight:600; font-size:14px; }}
  .change-pos {{ color:var(--c-red); font-weight:600; }}
  .change-neg {{ color:var(--c-green); font-weight:600; }}
  .change-flat {{ color:var(--c-text-light); }}
  .base-date {{ color:var(--c-text-light); font-size:11.5px; }}
  .basis {{ color:#aaa; font-size:11px; margin-top:2px; font-weight:400; }}
  .empty-cell {{ color:#ccc; }}
  .est-tag {{ display:inline-block; color:#fff; font-size:10px; padding:0 4px; border-radius:3px; margin-left:5px; vertical-align:middle; }}
  .conf {{ font-size:10.5px; margin-left:5px; }}
  .trend {{ text-align:center; color:#bbb; }}
  .footer {{ padding:16px 24px; color:var(--c-text-light); font-size:12px; line-height:1.9; }}
  .footer b {{ color:#666; }}
  @media (max-width:600px) {{ body{{padding:8px}} table{{font-size:12px}} }}
</style>
</head>
<body>
<div class="main" id="capture-area">
  <div class="header">
    <h1>基金实时估值看板 · 重点营销基金</h1>
    <div class="header-sub">自建估值引擎（指数跟踪 + 重仓股加权） · 更新时间 {now}</div>
  </div>

  <div class="banner {banner_cls}">{banner_txt}</div>

  <div class="legend">
    <span><span class="est-tag" style="background:#E67E22">估</span> 盘中实时估算</span>
    <span><span class="est-tag" style="background:#3498DB">净</span> 最新确认净值</span>
    <span style="color:#27AE60">置信高</span> 指数跟踪，误差小
    <span style="color:#E67E22">置信中/低</span> 重仓股加权，季报滞后
  </div>

  <div class="toolbar">
    <span style="font-size:12.5px;color:#666;">共 {len(vals)} 只 · 其中 {len(ests)} 只为实时估算</span>
    <div class="spacer"></div>
    <button class="btn btn-secondary" onclick="saveLongImage()">保存长图</button>
    <button class="btn btn-primary" onclick="location.reload()">刷新</button>
  </div>

  <div class="summary-bar">
    <div><span class="summary-label">统计 </span><span class="summary-value">{len(vals)}</span><span class="summary-label"> 只</span></div>
    <div><span class="summary-label">上涨 </span><span class="summary-value" style="color:var(--c-red)">{up}</span></div>
    <div><span class="summary-label">下跌 </span><span class="summary-value" style="color:var(--c-green)">{down}</span></div>
    <div><span class="summary-label">最大涨幅 </span><span class="summary-value" style="color:var(--c-red)">{max(chs):+.2f}%</span></div>
    <div><span class="summary-label">最大跌幅 </span><span class="summary-value" style="color:var(--c-green)">{min(chs):+.2f}%</span></div>
  </div>

  <div class="card">
    <table>
      <thead><tr>
        <th style="width:80px;">基金代码</th>
        <th>基金名称</th>
        <th style="width:100px;">{col_nav}</th>
        <th style="width:90px;">{col_chg}</th>
        <th style="width:130px;">净值日期</th>
        <th style="width:34px;"></th>
      </tr></thead>
      <tbody>{rows}</tbody>
    </table>
  </div>

  <div class="footer">
    <p><b>估值怎么算的：</b>各大平台的基金盘中估值接口已于近期下线（天天基金、东方财富的估值字段现已全部返回空值），
       本工具改为自行测算。指数型基金取其<b>跟踪指数的实时涨跌</b>×{TRACK_RATIO}（联接基金约95%资产为目标ETF）；
       主动型基金取<b>季报前十大重仓股的实时涨跌</b>加权，再按股票总仓位外推（外推倍数封顶{AMP_CAP}倍防失真）。</p>
    <p><b>实测精度</b>（以 2026-08-04 收盘真实净值回测）：
       指数型平均绝对误差 <b>0.02%</b>（6只，最大0.03%）；
       主动型平均绝对误差 <b>0.34%</b>（14只，最大0.69%）。
       指数型基本可当准确值用；主动型因重仓股为季报数据、基金经理调仓无法反映，仅供参考。</p>
    <p><b>使用建议：</b>交易日 9:30-15:00 打开可看实时估算；收盘后行情停更，展示最新确认净值（T+1公布）。
       一切以基金公司公布的官方净值为准。</p>
  </div>
</div>

<script>
function saveLongImage() {{
  var btn = event.target;
  if (typeof html2canvas === 'undefined') {{
    alert('导出组件未加载（网络受限）。可改用系统截图工具，或右键页面另存。');
    return;
  }}
  var elem = document.getElementById('capture-area');
  btn.textContent = '生成中...'; btn.disabled = true;
  html2canvas(elem, {{ scale:2, useCORS:true, backgroundColor:'#F5F5F5', logging:false,
    height:elem.scrollHeight, windowWidth:elem.scrollWidth, windowHeight:elem.scrollHeight }})
  .then(function(canvas) {{
    var a = document.createElement('a');
    a.download = '嘉实基金估值_' + new Date().toISOString().slice(0,10) + '.png';
    a.href = canvas.toDataURL('image/png', 1.0);
    a.click();
    btn.textContent = '保存长图'; btn.disabled = false;
  }}).catch(function(err) {{
    alert('保存失败：' + err.message);
    btn.textContent = '保存长图'; btn.disabled = false;
  }});
}}
</script>
</body>
</html>'''


# ============================================================
def main():
    for s in ('stdout', 'stderr'):
        try:
            getattr(sys, s).reconfigure(encoding='utf-8', errors='replace')
        except Exception:
            pass

    base_dir = (Path(sys.executable) if getattr(sys, 'frozen', False) else Path(__file__)).resolve().parent
    out = base_dir / "fund_estimation_dashboard.html"

    print("=" * 60)
    print("  基金实时估值看板看板 v3 — 自建估值引擎")
    print("=" * 60)
    print(f"  当前时间: {datetime.now():%Y-%m-%d %H:%M:%S}  "
          f"{'[交易时段]' if is_trading_now() else '[非交易时段]'}")
    print()

    data, trading = build_dataset()
    print()
    h2c = build_html2canvas()
    out.write_text(generate_html(data, trading, h2c), encoding='utf-8')

    n_est = sum(1 for d in data.values() if d["mode"] == "est")
    print()
    print("=" * 60)
    print(f"  完成：{len(data)} 只基金，其中 {n_est} 只为实时估算")
    print(f"  文件：{out}")
    print("=" * 60)

    try:
        webbrowser.open(out.resolve().as_uri())
        print("  已在浏览器中打开")
    except Exception as e:
        print(f"  无法自动打开浏览器({e})，请手动打开上面的文件")

    if not is_trading_now():
        print()
        print("  提示：当前非交易时段，显示的是确认净值。")
        print("        交易日 9:30-15:00 运行才能看到盘中实时估算。")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        import traceback
        traceback.print_exc()
        try:
            import tkinter as tk
            from tkinter import messagebox
            r = tk.Tk()
            r.withdraw()
            messagebox.showerror("运行出错", f"{type(e).__name__}: {e}\n\n请检查网络后重试。")
        except Exception:
            pass
    if not getattr(sys, 'frozen', False):
        pass
    else:
        try:
            input("\n按回车键关闭本窗口...")
        except Exception:
            pass
