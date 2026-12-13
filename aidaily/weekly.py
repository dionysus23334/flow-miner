"""周报 / 月报：把一周（或最近 30 天）的资讯、事件、技术池、需求与生产流汇成一份 Markdown。全部由已有数据生成，不调用模型。"""
import json
from datetime import datetime, timedelta

from . import config, demands, flows, matrix, report


def _week_bounds(today=None, month=False):
    today = today or datetime.now()
    start = (today - timedelta(days=29 if month else 6)).strftime("%Y-%m-%d")
    return start, today.strftime("%Y-%m-%d"), today.strftime("%Y-%m" if month else "%G-W%V")


def build(today=None, period="week"):
    """period="month" 时统计最近 30 天，写法与周报一致（措辞在最后统一换成「近 30 天」「月报」）。"""
    month = period == "month"
    start, end, wk = _week_bounds(today, month)
    reps = [report.load_report(r["date"]) for r in report.list_reports() if start <= r["date"] <= end]
    reps = sorted((r for r in reps if r), key=lambda r: r["date"])
    L = [f"# 生产流挖掘平台 · {'月报' if month else '周报'} {wk}", "", f"> 统计区间 {start} 至 {end} · 共 {len(reps)} 期日报 · 自动生成，未调用模型", ""]

    # 1 资讯与事件
    items = sum(r["summary"]["total_items"] for r in reps)
    L += ["## 一、本周资讯", ""]
    if reps:
        ent = {}
        for r in reps:
            for e in r["analysis"]["entities"]:
                ent[e["name"]] = ent.get(e["name"], 0) + e["count"]
        top = sorted(ent.items(), key=lambda kv: -kv[1])[:6]
        L.append(f"本周共收录 **{items}** 篇资讯。被提及最多的是 " + "、".join(f"**{n}**（{c} 次）" for n, c in top) + "。")
        seen, evs = set(), []
        for r in reps:
            for e in r.get("events", []):
                if e["title"] not in seen:
                    seen.add(e["title"])
                    evs.append(e)
        evs.sort(key=lambda e: -e["heat"])
        if evs:
            L += ["", "### 多家信源同时报道的事件", ""] + [f"- **{e['title']}**：{e['source_count']} 家信源（{'、'.join(e['sources'][:4])}），热度 {e['heat']}。{e['summary']}" for e in evs[:6]]
    else:
        L.append("本周没有日报数据。")

    # 2 技术池
    L += ["", "## 二、技术池", ""]
    try:
        hist = json.loads((config.DATA_DIR.parent / "github_history.json").read_text("utf-8"))["repos"]
    except Exception:  # noqa: BLE001
        hist = {}
    latest = next((r["github"]["repos"] for r in reversed(reps) if (r.get("github") or {}).get("repos")), [])
    info = {x["full_name"]: x for x in latest}
    rows = []
    for name, h in hist.items():
        days = {d: v for d, v in h["days"].items() if start <= d <= end}
        if days:
            rows.append((name, len(days), max(v["rate"] for v in days.values()), h["first_seen"] >= start))
    rows.sort(key=lambda r: (-r[1], -r[2]))
    if rows:
        L += ["| 项目 | 本周上榜天数 | 最高日均增星 | 许可 | 变现潜力（推测） |", "|---|---:|---:|---|---|"]
        for name, n, rate, new in rows[:8]:
            x = info.get(name, {})
            L.append(f"| [{name}](https://github.com/{name}){' · 新晋' if new else ''} | {n} | +{rate:,} | {x.get('license_info', {}).get('label', '—')} | {(x.get('monetization') or {}).get('potential', '—')} |")
        L += ["", f"本周新进入跟踪的项目 {sum(1 for r in rows if r[3])} 个。变现潜力是模型依据仓库信息的推测，商用前请核对许可证。"]
    else:
        L.append("还没有技术池的跟踪记录。")

    # 3 需求
    L += ["", "## 三、需求动向", ""]
    dl = demands.listing()["demands"]
    if dl:
        for d in sorted(dl, key=lambda d: {"强": 0, "中": 1, "弱": 2}[d["strength"]]):
            t = d.get("track") or {}
            new = "（本周新增）" if d["created_at"][:10] >= start else ""
            L.append(f"- **{d['id']} {d['title']}**{new}：强度 {d['strength']}，" + (f"社区讨论 {t['trend']}" + (f"（动量 ×{t['momentum']}）" if t.get("momentum") else "") if t else "尚未跟踪") + f"，{len(d['flows'])} 条生产流挂靠。")
            for p in [p for p in (t.get("posts") or []) if p.get("is_new")][:2]:
                L.append(f"  - 新动态：[{p['title']}]({p['url']})（{p['platform']}，{p['date']}）")
    else:
        L.append("需求库还是空的。")

    # 4 生产流
    L += ["", "## 四、生产流", ""]
    fl = flows.listing()["flows"]
    recent = [f for f in fl if f["updated_at"][:10] >= start]
    L.append(f"生产流库共 {len(fl)} 条，其中推荐 {sum(1 for f in fl if f['eval']['recommended'])} 条，本周有改动 {len(recent)} 条。")
    L += [f"- **{f['id']} {f['name']}**：{f['status']}，置信度 {f['confidence']}，完整度 {int(f['eval']['completeness'] * 100)}%" + ("，优先验证" if f["eval"]["priority"] else "") for f in recent[:6]]

    # 5 下一步
    m = matrix.build()
    L += ["", "## 五、下周建议（按公约决策规则自动给出）", ""]
    L += [f"{i}. **{r['demand']['id']} {r['demand']['title']}**：{r['next']['text']}" for i, r in enumerate([r for r in m["rows"] if r["next"]["code"] in ("validate", "design", "fill")][:5], 1)] or ["暂无需要推进的事项。"]
    if m["orphans"]:
        L.append(f"\n另有 {len(m['orphans'])} 条生产流还没挂靠需求，按公约先不投入。")

    # 6 用量
    use = [(r["date"], r.get("llm_usage")) for r in reps if r.get("llm_usage")]
    if use:
        tot = sum(u["prompt_tokens"] + u["completion_tokens"] for _, u in use)
        L += ["", "## 六、模型用量", "", f"本周日报流水线累计使用 {tot:,} tokens（不含需求调研与生产流设计等手动任务）。"]
    md = "\n".join(L) + "\n"
    if month:
        md = md.replace("本周", "近 30 天").replace("下周建议", "下月建议")
    return {"week": wk, "period": period, "start": start, "end": end, "markdown": md}


def export(today=None, period="week"):
    w = build(today, period)
    config.EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    p = config.EXPORT_DIR / f"{'月报' if period == 'month' else '周报'}-{w['week']}.md"
    p.write_text(w["markdown"], "utf-8")
    return p
