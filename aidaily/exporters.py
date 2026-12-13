"""导出：Markdown / 独立 HTML / PDF（无头 Chrome/Edge 打印）。"""
import html as H
import json
import shutil
import subprocess
from pathlib import Path

from . import config

TYPE_ZH = {"official": "官方", "media": "媒体", "community": "社区", "research": "研究"}
BROWSERS = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
]


def _items_by_id(r):
    return {i["id"]: i for i in r["items"]}


def _t(i):
    return i.get("title_zh") or i["title"]


def _s(i):
    return i.get("summary_zh") or i.get("summary") or ""


def _delta(en):
    d = en.get("delta_vs_prev")
    return "" if d is None else f"{d:+d}"


def to_json(r):
    return json.dumps(r, ensure_ascii=False, indent=2)


def to_markdown(r):
    idx = _items_by_id(r)
    a, s = r["analysis"], r["summary"]
    L = [f"# AI 日报 · {(r.get('range') or {}).get('label') or r['date']}", "",
         f"> 生成于 {r['generated_at']}（{r['timezone']}） · 时间窗口 {r['window']['hours']} 小时 · "
         f"收录 {s['total_items']} 条 · 信源 {s['sources_ok']}/{s['sources_total']} 正常", "",
         f"**今日头条：** {s['headline']}", "", "## 核心结论", ""]
    L += [f"- {x}" for x in s["insights"]]
    llm = a.get("llm", {})
    if llm.get("status") == "ok":
        L += ["", "## 分析综述", "", llm["overview"], ""]
        for kp in llm["key_points"]:
            refs = "、".join(f"[{idx[x]['source']['name']}]({idx[x]['url']})" for x in kp["refs"] if x in idx)
            L.append(f"- {kp['text']}" + (f"（来源：{refs}）" if refs else ""))
        L += ["", f"**趋势观察：** {llm['outlook']}"]
    L += ["", "## 数据概览", "", "| 类别 | 条数 | 占比 |", "|---|---:|---:|"]
    L += [f"| {c['name']} | {c['count']} | {c['share']*100:.1f}% |" for c in a["by_category"] if c["count"]]
    if a["entities"]:
        L += ["", "| 机构/产品 | 提及 | 较上期 |", "|---|---:|---:|"]
        L += [f"| {en['name']} | {en['count']} | {_delta(en)} |" for en in a["entities"][:10]]
    if r.get("events"):
        L += ["", "## 热点事件（多家信源同时报道）", ""]
        for e in r["events"]:
            L += [f"### {e['title']}", "",
                  f"{e['summary']}", "",
                  f"- 热度 {e['heat']} · {e['source_count']} 家信源 · {e['item_count']} 篇" + (" · 官方确认" if e["has_official"] else ""),
                  "- 报道时间线："]
            L += [f"  - {idx[i]['published_at'][5:16].replace('T', ' ')} · {idx[i]['source']['name']} · [{_t(idx[i])}]({idx[i]['url']})" for i in e["item_ids"]]
            L.append("")
    gh = (r.get("github") or {}).get("repos", [])
    if gh:
        L += ["", "## GitHub 技术池（日均新增星数前 12）", "",
              "> 变现思路由模型依据仓库信息推测，仅作选题参考；商用前请核对许可证。", "",
              "| 项目 | 说明 | 语言 | 总星数 | 日均增星 | 许可 | 变现思路（推测） |", "|---|---|---|---:|---:|---|---|"]
        for x in gh[:12]:
            m = x.get("monetization") or {}
            L.append(f"| [{x['full_name']}]({x['url']}) | {(x.get('desc_zh') or x['description'])[:60]} | {x.get('language') or '—'} | {x['stars']:,} | +{x['daily_rate']:,} | {x['license_info']['label']} | {m.get('potential', '—')}：{(m.get('idea') or '')[:50]} |")
        L.append("")
    L += ["", "## 重点资讯", ""]
    for n, iid in enumerate(s["top_story_ids"], 1):
        i = idx[iid]
        L += [f"{n}. **[{_t(i)}]({i['url']})** — {i['source']['name']} · {i['published_at'][:16].replace('T', ' ')}",
              f"   {_s(i)}", ""]
    for sec in r["sections"]:
        L += [f"## {sec['title']}（{sec['count']}）", ""]
        for iid in sec["item_ids"]:
            i = idx[iid]
            L.append(f"- [{_t(i)}]({i['url']}) · *{i['source']['name']}* · {i['published_at'][5:16].replace('T', ' ')}")
            if _s(i):
                L.append(f"  - {_s(i)}")
        L.append("")
    L += ["## 信源状态", "", "| 信源 | 类型 | 状态 | 抓取 | 窗口内 | 入选 |", "|---|---|---|---:|---:|---:|"]
    for src in r["sources"]:
        L.append(f"| {src['name']} | {TYPE_ZH.get(src['type'], src['type'])} | {'✓' if src['status']=='ok' else '✗'} | "
                 f"{src['items_fetched']} | {src['items_in_window']} | {src['items_selected']} |")
    L += ["", "## 数据说明", ""] + [f"- {x}" for x in r["integrity"]["notes"]] + \
         [f"- {r['integrity']['time_filter']}；去重 {r['integrity']['dedup_removed']} 条。", ""]
    return "\n".join(L)


HTML_CSS = """
:root{--ink:#0d0d12;--muted:#6b6f7b;--line:#e8e9ee;--blue:#9cc3ff;--pink:#ffb8d2;--bg:#fbfbfd}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);
font:16px/1.75 -apple-system,"PingFang SC","Helvetica Neue","Hiragino Sans GB",sans-serif;-webkit-font-smoothing:antialiased}
.wrap{max-width:760px;margin:0 auto;padding:56px 28px 80px}
.eyebrow{letter-spacing:.24em;font-size:11px;text-transform:uppercase;color:var(--muted)}
h1{font-size:40px;line-height:1.15;margin:.3em 0 .2em;font-weight:650;letter-spacing:-.02em}
.bar{height:3px;width:72px;border-radius:3px;background:linear-gradient(90deg,var(--blue),var(--pink));margin:18px 0 26px}
.meta{color:var(--muted);font-size:13px}
h2{font-size:20px;margin:44px 0 14px;font-weight:620;letter-spacing:-.01em}
.head{font-size:22px;line-height:1.45;font-weight:600;margin:10px 0 0}
ul.ins{padding:0;list-style:none}ul.ins li{padding:10px 0 10px 18px;border-bottom:1px solid var(--line);position:relative}
ul.ins li:before{content:"";position:absolute;left:0;top:21px;width:6px;height:6px;border-radius:50%;background:var(--blue)}
.grid{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:22px 0}
.kpi{border:1px solid var(--line);border-radius:14px;padding:14px 16px;background:#fff}
.kpi b{display:block;font-size:26px;font-weight:650}.kpi span{font-size:12px;color:var(--muted)}
table{width:100%;border-collapse:collapse;font-size:14px}td,th{padding:8px 6px;border-bottom:1px solid var(--line);text-align:left}
th{color:var(--muted);font-weight:500}td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
.barc{height:6px;border-radius:6px;background:linear-gradient(90deg,var(--blue),var(--pink))}
.item{padding:16px 0;border-bottom:1px solid var(--line);break-inside:avoid}
.item a{color:var(--ink);text-decoration:none;font-weight:600}.item a:hover{text-decoration:underline}
.item p{margin:4px 0 0;color:#3b3e48;font-size:14.5px}.src{font-size:12px;color:var(--muted)}
.tag{display:inline-block;font-size:11px;padding:1px 8px;border-radius:99px;background:#eef4ff;color:#3a5a92;margin-right:6px}
.note{font-size:12.5px;color:var(--muted)}
@media print{.wrap{padding:0 6mm}h2{break-after:avoid}body{background:#fff}}
"""


def to_html(r):
    e = H.escape
    idx = _items_by_id(r)
    a, s = r["analysis"], r["summary"]
    out = [f"<!DOCTYPE html><html lang='zh-CN'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
           f"<title>AI 日报 · {(r.get('range') or {}).get('label') or r['date']}</title><style>{HTML_CSS}</style></head><body><div class='wrap'>",
           f"<div class='eyebrow'>AI Daily Brief · {e(r['timezone'])}</div><h1>AI 日报 · {(r.get('range') or {}).get('label') or r['date']}</h1><div class='bar'></div>",
           f"<div class='meta'>生成于 {e(r['generated_at'].replace('T', ' '))} · 时间窗口 {r['window']['hours']} 小时</div>",
           f"<p class='head'>{e(s['headline'])}</p>",
           "<div class='grid'>"]
    for v, k in ((s["total_items"], "收录资讯"), (f"{s['sources_ok']}/{s['sources_total']}", "信源正常"),
                 (s["top_category"] or "—", "主导类别"), (s["top_entity"] or "—", "最高热度")):
        out.append(f"<div class='kpi'><b>{e(str(v))}</b><span>{k}</span></div>")
    out.append("</div><h2>核心结论</h2><ul class='ins'>" + "".join(f"<li>{e(x)}</li>" for x in s["insights"]) + "</ul>")
    llm = a.get("llm", {})
    if llm.get("status") == "ok":
        out.append(f"<h2>分析综述</h2><p>{e(llm['overview'])}</p><ul class='ins'>")
        for kp in llm["key_points"]:
            refs = "、".join(f"<a href='{e(idx[x]['url'])}'>{e(idx[x]['source']['name'])}</a>" for x in kp["refs"] if x in idx)
            out.append(f"<li>{e(kp['text'])} <span class='src'>{refs}</span></li>")
        out.append(f"</ul><p><b>趋势观察：</b>{e(llm['outlook'])}</p>")
    mx = max([c["count"] for c in a["by_category"]] + [1])
    out.append("<h2>数据概览</h2><table><tr><th>类别</th><th></th><th class='n'>条数</th><th class='n'>占比</th></tr>")
    for c in a["by_category"]:
        if c["count"]:
            out.append(f"<tr><td>{e(c['name'])}</td><td style='width:45%'><div class='barc' style='width:{c['count']/mx*100:.0f}%'></div></td>"
                       f"<td class='n'>{c['count']}</td><td class='n'>{c['share']*100:.1f}%</td></tr>")
    out.append("</table>")
    if a["entities"]:
        out.append("<table style='margin-top:18px'><tr><th>机构/产品</th><th class='n'>提及</th><th class='n'>较上期</th></tr>")
        for en in a["entities"][:10]:
            d = "" if en["delta_vs_prev"] is None else f"{en['delta_vs_prev']:+d}"
            out.append(f"<tr><td>{e(en['name'])}</td><td class='n'>{en['count']}</td><td class='n'>{d}</td></tr>")
        out.append("</table>")

    def item_html(i):
        return (f"<div class='item'><a href='{e(i['url'])}'>{e(_t(i))}</a>"
                f"<div class='src'><span class='tag'>{e(TYPE_ZH.get(i['source']['type'], ''))}</span>{e(i['source']['name'])} · "
                f"{e(i['published_at'][:16].replace('T', ' '))}</div><p>{e(_s(i))}</p></div>")

    if r.get("events"):
        out.append("<h2>热点事件（多家信源同时报道）</h2>")
        for ev in r["events"]:
            tl = "".join(f"<div class='src'>{e(idx[i]['published_at'][5:16].replace('T', ' '))} · {e(idx[i]['source']['name'])} · <a href='{e(idx[i]['url'])}'>{e(_t(idx[i]))}</a></div>" for i in ev["item_ids"])
            flag = " · 官方确认" if ev["has_official"] else ""
            out.append(f"<div class='item'><b>{e(ev['title'])}</b><div class='src'>热度 {ev['heat']} · {ev['source_count']} 家信源 · {ev['item_count']} 篇{flag}</div><p>{e(ev['summary'])}</p>{tl}</div>")
    gh = (r.get("github") or {}).get("repos", [])
    if gh:
        out.append("<h2>GitHub 技术池（日均新增星数前 12）</h2><p class='note'>变现思路由模型依据仓库信息推测，仅作选题参考；商用前请核对许可证。</p>")
        for x in gh[:12]:
            m = x.get("monetization") or {}
            idea = f"<p class='note'>变现思路（推测）· 潜力 {e(m.get('potential', '—'))}：{e(m.get('idea', ''))}</p>" if m.get("idea") else ""
            out.append(f"<div class='item'><a href='{e(x['url'])}'>{e(x['full_name'])}</a><div class='src'>{e(x.get('language') or '—')} · ★ {x['stars']:,} · 日均 +{x['daily_rate']:,} · {e(x['license_info']['label'])}</div><p>{e(x.get('desc_zh') or x['description'])}</p>{idea}</div>")
    out.append("<h2>重点资讯</h2>" + "".join(item_html(idx[x]) for x in s["top_story_ids"]))
    for sec in r["sections"]:
        out.append(f"<h2>{e(sec['title'])} <span class='src'>{sec['count']}</span></h2>")
        out += [item_html(idx[x]) for x in sec["item_ids"]]
    out.append("<h2>信源状态</h2><table><tr><th>信源</th><th>类型</th><th>状态</th><th class='n'>抓取</th><th class='n'>窗口内</th><th class='n'>入选</th></tr>")
    for src in r["sources"]:
        out.append(f"<tr><td>{e(src['name'])}</td><td>{TYPE_ZH.get(src['type'], '')}</td><td>{'正常' if src['status']=='ok' else '失败'}</td>"
                   f"<td class='n'>{src['items_fetched']}</td><td class='n'>{src['items_in_window']}</td><td class='n'>{src['items_selected']}</td></tr>")
    out.append("</table><h2>数据说明</h2>" + "".join(f"<p class='note'>{e(x)}</p>" for x in r["integrity"]["notes"]))
    out.append(f"<p class='note'>{e(r['integrity']['time_filter'])}；去重 {r['integrity']['dedup_removed']} 条。</p></div></body></html>")
    return "".join(out)


def find_browser():
    for p in BROWSERS:
        if Path(p).exists():
            return p
    return shutil.which("chromium") or shutil.which("google-chrome")


def to_pdf(r, out_path):
    browser = find_browser()
    if not browser:
        raise RuntimeError("未找到 Chrome/Edge，无法生成 PDF；可在浏览器中打开 HTML 版本后打印。")
    out_path = Path(out_path)
    html_path = out_path.with_suffix(".html")
    html_path.write_text(to_html(r), "utf-8")
    cmd = [browser, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
           "--no-pdf-header-footer", f"--print-to-pdf={out_path}", html_path.as_uri()]
    subprocess.run(cmd, check=True, capture_output=True, timeout=120)
    return out_path


def export(r, fmt):
    """返回 (Path, mime)。"""
    config.EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    base = config.EXPORT_DIR / f"AI日报-{(r.get('range') or {}).get('file') or r['date']}"
    if fmt == "json":
        p = base.with_suffix(".json"); p.write_text(to_json(r), "utf-8"); return p, "application/json"
    if fmt == "md":
        p = base.with_suffix(".md"); p.write_text(to_markdown(r), "utf-8"); return p, "text/markdown; charset=utf-8"
    if fmt == "html":
        p = base.with_suffix(".html"); p.write_text(to_html(r), "utf-8"); return p, "text/html; charset=utf-8"
    if fmt == "pdf":
        return to_pdf(r, base.with_suffix(".pdf")), "application/pdf"
    raise ValueError(f"不支持的格式：{fmt}")
