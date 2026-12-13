"""技术池 → 生产流的升级提示（《项目公约》路线图 4）。

生产流依赖的开源项目（技术依赖，或设计师选用的技术）在技术池里出现了「同类、许可证更宽松、或增长明显更快」的项目时，
提示「可以考虑替换」。全部由规则算出，不经过模型；只是提示，不会改动生产流。
"""
import re

from . import report

SAFE = ("permissive",)


def _pool():
    lst = report.list_reports()
    if not lst:
        return []
    return (report.load_report(lst[0]["date"]) or {}).get("github", {}).get("repos", [])


def _deps(f):
    """生产流依赖的项目名：技术依赖里的，加上设计师选用技术里写成 owner/name 的。"""
    names = list(f.get("tech_links") or [])
    for t in (f.get("fit") or {}).get("tech_choices", []):
        m = re.search(r"[\w.-]+/[\w.-]+", t.get("name", ""))
        if m:
            names.append(m.group(0))
    seen, out = set(), []
    for n in names:
        if n.lower() not in seen:
            seen.add(n.lower())
            out.append(n)
    return out


def for_flow(f, pool=None):
    pool = _pool() if pool is None else pool
    by = {r["full_name"].lower(): r for r in pool}
    hints = []
    if f.get("status") == "停用":
        return hints
    for dep in _deps(f):
        a = by.get(dep.lower())
        if not a:
            hints.append({"type": "missing", "dep": dep, "text": f"依赖的 {dep} 已不在当前技术池里（不在趋势榜上了）。建议确认它是否仍在维护、许可证有没有变化。"})
            continue
        acode = a["license_info"]["code"]
        cands = []
        for b in pool:
            if b is a or not a.get("kind") or b.get("kind") != a.get("kind") or a["kind"] == "其他" or b["license_info"]["code"] not in SAFE:
                continue
            why = []
            if acode not in SAFE:
                why.append(f"许可证更宽松（{b['license_info']['label']}；现用的是{a['license_info']['label']}）")
            if b["daily_rate"] >= 1.5 * max(a["daily_rate"], 1):
                why.append(f"同类里增长更快（日均 +{b['daily_rate']:,} ★，现用的 +{a['daily_rate']:,} ★）")
            if why:
                cands.append((len(why), b["daily_rate"], b, why))
        cands.sort(key=lambda x: (-x[0], -x[1]))
        for _, _, b, why in cands[:2]:
            hints.append({"type": "replace", "dep": a["full_name"], "alt": b["full_name"], "url": b["url"], "kind": a["kind"], "reasons": why,
                          "text": f"{a['full_name']} 可以考虑换成 {b['full_name']}：" + "；".join(why) + "。换之前仍需核对它是否真能胜任这个角色。"})
    return hints
