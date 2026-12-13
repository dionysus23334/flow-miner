"""匹配矩阵：把「市场需要什么 / 我们有什么 / 我们实际能提供什么」放在一张表里（《项目公约》第五章）。

每一行是一条需求：它的强度与趋势、已经有的最佳生产流、该生产流的置信度/难度/成本/价值/许可风险，
最后按公约 5.2 的决策规则给出确定性的「下一步」，没有任何一步依赖模型。
"""
from . import demands, flows

CONF_RANK = {"A": 3, "B": 2, "C": 1}


def _best(fl):
    return max(fl, key=lambda f: (f["eval"]["priority"], f["eval"]["recommended"], CONF_RANK[f["confidence"]], f["eval"]["completeness"]))


def next_step(d, best):
    trend = (d.get("track") or {}).get("trend")
    if best is None:
        if d["strength"] == "弱":
            return {"code": "watch", "text": "需求偏弱且还没有方案：继续观察，不急着投入"}
        hot = "，而且讨论在升温" if trend == "升温" else ""
        return {"code": "design", "text": f"需求{d['strength']}{hot}，但还没有对应生产流：去设计一条"}
    e = best["eval"]
    if e["priority"]:
        mvp = (best.get("fit") or {}).get("mvp")
        return {"code": "validate", "text": "优先做小成本验证" + (f"：{mvp}" if mvp else "")}
    if e["recommended"]:
        return {"code": "validate", "text": "条件已达标，可以进入小成本验证"}
    if d["strength"] == "弱":
        return {"code": "watch", "text": "需求偏弱：先别在这条生产流上投入，等需求证据变强"}
    gap = e["gaps"][0] if e["gaps"] else "补全字段"
    return {"code": "fill", "text": f"先补：{gap}"}


def build():
    dl = demands.listing()["demands"]
    fl = flows.listing()["flows"]
    rows, covered_ids = [], set()
    for d in dl:
        linked = [f for f in fl if d["id"] in f["demand_links"]]
        best = _best(linked) if linked else None
        for f in linked:
            covered_ids.add(f["id"])
        tr = d.get("track") or {}
        rows.append({
            "demand": {k: d[k] for k in ("id", "title", "strength", "status")}, "trend": tr.get("trend"), "momentum": tr.get("momentum"),
            "flow": None if not best else {
                "id": best["id"], "name": best["name"], "confidence": best["confidence"], "status": best["status"],
                "difficulty": best["productization"]["difficulty"], "per_run": best["cost"]["per_run"], "monthly_value": best["value"]["monthly"],
                "coverage": (best.get("fit") or {}).get("coverage"), "license_risk": any("许可" in w or "license" in w.lower() for w in best["eval"]["warnings"]),
                "recommended": best["eval"]["recommended"], "priority": best["eval"]["priority"], "count": len(linked)},
            "next": next_step(d, best)})
    order = {"validate": 0, "design": 1, "fill": 2, "watch": 3}
    srank = {"强": 0, "中": 1, "弱": 2}
    rows.sort(key=lambda r: (order[r["next"]["code"]], srank[r["demand"]["strength"]]))
    orphans = [{"id": f["id"], "name": f["name"], "confidence": f["confidence"], "status": f["status"]} for f in fl if f["id"] not in covered_ids and f["status"] != "停用"]
    return {"rows": rows, "orphans": orphans,
            "summary": {"demands": len(rows), "covered": sum(1 for r in rows if r["flow"]), "validate": sum(1 for r in rows if r["next"]["code"] == "validate"),
                        "design": sum(1 for r in rows if r["next"]["code"] == "design"), "orphans": len(orphans)}}
