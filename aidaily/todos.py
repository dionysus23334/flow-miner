"""今天该做什么：把分散在各页的「还差一步」汇成一张按轻重排序的待办清单。

全部由规则算出（不经过模型）；每条都带跳转目标，点一下就到该处理的地方。
"""
from datetime import date

from . import dailylog, demands, flows, matrix, report, trials


def build():
    today = date.today().isoformat()
    items = []
    def add(level, text, go, label):
        items.append({"level": level, "text": text, "go": go, "label": label})

    lst = report.list_reports()
    if not lst or lst[0]["date"] != today:
        add(1, f"今天（{today}）的日报还没有生成，最新一期是 {lst[0]['date'] if lst else '（无）'}", {"act": "refresh"}, "立即更新")

    fl = flows.listing()["flows"]
    tr = trials.load()
    log_today = {e["flow_id"] for e in dailylog._read() if e["date"] == today}
    for f in fl:
        if f["status"] == "停用":
            continue
        if f["status"] == "试运行" and f["id"] not in log_today and (f.get("source") or {}).get("type") != "system":
            add(1, f"{f['id']} 正在试运行，今天还没有记录（人工分钟、抽查、误报）", {"view": "flows", "flow": f["id"], "tab": "trial"}, "去记录")
        must = [x for x in f["eval"].get("lint", []) if x["sev"] == "must"]
        if must:
            add(2, f"{f['id']} {f['name'][:16]} 有 {len(must)} 条必改：{must[0]['text'][:30]}…", {"view": "flows", "flow": f["id"], "tab": "eval"}, "去看")
        if f["status"] in ("原型", "试运行") and f["demand_links"] and not any(t["flow_id"] == f["id"] for t in tr):
            add(2, f"{f['id']} 已经是「{f['status']}」，但没有任何验证记录，置信度无法上调", {"view": "flows", "flow": f["id"], "tab": "trial"}, "去验证")
        up = [u for u in (f.get("upgrades") or []) if u.get("type") == "replace"]
        if up:
            add(3, f"{f['id']} 的技术依赖有更合适的替代：{up[0]['text'][:36]}…", {"view": "flows", "flow": f["id"], "tab": "link"}, "去看")

    design = []
    for r in matrix.build()["rows"]:
        c = r["next"]["code"]
        if c == "validate":
            add(1, f"{r['demand']['id']} {r['demand']['title'][:18]}：{r['next']['text'][:40]}", {"view": "flows", "flow": r["flow"]["id"], "tab": "trial"}, "去验证")
        elif c == "design":
            design.append(r["demand"])
    for i, d in enumerate(design):
        if i < 2:
            add(2, f"{d['id']} {d['title'][:20]}：需求{d['strength']}，还没有对应生产流", {"view": "demands", "demand": d["id"], "tab": "solve"}, "去设计")
    if len(design) > 2:
        rest = design[2:]
        add(2, f"另有 {len(rest)} 条需求还没有生产流（{'、'.join(x['id'] for x in rest[:5])}{'…' if len(rest) > 5 else ''}）", {"view": "demands", "demand": rest[0]["id"], "tab": "solve"}, "去看")

    dl = demands.listing()["demands"]
    stale = [d for d in dl if d["strength"] != "弱" and d["status"] != "放弃" and any("跟踪" in x["text"] for x in d["check"]["lint"])]
    if stale:
        add(3, f"{len(stale)} 条中强需求没有跟踪数据或已过期（{'、'.join(d['id'] for d in stale[:4])}{'…' if len(stale) > 4 else ''}）", {"view": "demands", "demand": stale[0]["id"], "tab": "track"}, "去更新")
    items.sort(key=lambda x: x["level"])
    return items
