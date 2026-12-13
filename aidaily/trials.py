"""验证记录：让生产流的置信度、成本与效率有实测依据（《项目公约》3.2、第五章最后一条、路线图 1 与 5）。

两种记录：
- 试运行：真的跑了一次，记录一次通过与否、实际花费、人工介入比例；
- 付费验证：拿给潜在付费方看了，对方的反应（愿意付费 / 有兴趣 / 拒绝）与报价。

统计与「置信度该不该升」的建议都由规则算出，不经过模型；是否采纳由使用者决定。
数据存放在 data/trials.json（数据资产，不进版本快照）。
"""
import json
import threading
from datetime import date

from . import config

FILE = config.DATA_DIR.parent / "trials.json"
_lock = threading.Lock()
KINDS = ["试运行", "付费验证"]
REACTIONS = ["愿意付费", "有兴趣", "拒绝"]


def _s(v):
    return (str(v) if v is not None else "").strip()


def _num(v, lo=None, hi=None):
    if v is None or v == "":
        return None
    try:
        n = float(v)
    except (TypeError, ValueError):
        return None
    if lo is not None:
        n = max(lo, n)
    if hi is not None:
        n = min(hi, n)
    return int(n) if n == int(n) else round(n, 4)


def normalize(raw):
    r = raw or {}
    kind = r.get("kind") if r.get("kind") in KINDS else "试运行"
    d = _s(r.get("date"))[:10]
    try:
        date.fromisoformat(d)
    except ValueError:
        d = date.today().isoformat()
    out = {"id": _s(r.get("id")), "flow_id": _s(r.get("flow_id")), "kind": kind, "date": d, "note": _s(r.get("note"))[:600], "url": _s(r.get("url"))[:300]}
    if kind == "试运行":
        runs = _num(r.get("runs_covered"), 1, 10000) or 1
        out.update(first_pass=bool(r.get("first_pass")), cost=_num(r.get("cost"), 0), human_pct=_num(r.get("human_pct"), 0, 100),
                   hours=_num(r.get("hours"), 0, 1000), runs_covered=int(runs))
    else:
        out.update(reaction=r.get("reaction") if r.get("reaction") in REACTIONS else "有兴趣", price=_num(r.get("price"), 0), who=_s(r.get("who"))[:120])
    return out


def _read():
    try:
        return json.loads(FILE.read_text("utf-8"))["trials"]
    except Exception:  # noqa: BLE001
        return []


def _write(items):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps({"trials": items}, ensure_ascii=False, indent=2), "utf-8")


def load(flow_id=None):
    with _lock:
        items = _read()
    items = [t for t in items if not flow_id or t["flow_id"] == flow_id]
    return sorted(items, key=lambda t: (t["date"], t["id"]), reverse=True)


def add(raw):
    t = normalize(raw)
    if not t["flow_id"]:
        raise ValueError("缺少生产流编号")
    from . import flows
    if not any(f["id"] == t["flow_id"] for f in flows.load()):
        raise ValueError(f"生产流 {t['flow_id']} 不存在")
    with _lock:
        items = _read()
        nums = [int(x["id"][2:]) for x in items if x["id"].startswith("T-") and x["id"][2:].isdigit()]
        t["id"] = f"T-{(max(nums) + 1 if nums else 1):03d}"
        items.append(t)
        _write(items)
    return t


def delete(tid):
    with _lock:
        items = _read()
        keep = [x for x in items if x["id"] != tid]
        if len(keep) == len(items):
            return False
        _write(keep)
        return True


def delete_for_flow(fid):
    with _lock:
        items = _read()
        _write([x for x in items if x["flow_id"] != fid])


# ---------------- 统计与建议 ----------------

def stats(items):
    runs = [t for t in items if t["kind"] == "试运行"]
    pays = [t for t in items if t["kind"] == "付费验证"]
    costed = [t for t in runs if t.get("cost") is not None]
    costs = costed   # 一条记录可覆盖多次运行，成本填的是这条记录的合计，单次成本 = 合计 ÷ 覆盖次数（按次数加权）
    humans = [t["human_pct"] for t in runs if t.get("human_pct") is not None]
    hrs = [t for t in runs if t.get("hours") is not None]
    h_total, h_runs = sum(t["hours"] for t in hrs), sum(t.get("runs_covered", 1) for t in hrs)
    prices = [t["price"] for t in pays if t["reaction"] == "愿意付费" and t.get("price")]
    return {"runs": len(runs), "first_pass": sum(1 for t in runs if t["first_pass"]),
            "first_pass_rate": round(sum(1 for t in runs if t["first_pass"]) / len(runs), 2) if runs else None,
            "avg_cost": round(sum(t["cost"] for t in costed) / sum(t.get("runs_covered", 1) for t in costed), 4) if costed else None, "cost_n": len(costed),
            "hours_n": len(hrs), "hours_total": round(h_total, 2), "hours_runs": h_runs,
            "hours_per_run": round(h_total / h_runs, 3) if h_runs else None,
            "avg_human_pct": round(sum(humans) / len(humans), 1) if humans else None,
            "pay_total": len(pays), "pay_yes": sum(1 for t in pays if t["reaction"] == "愿意付费"),
            "pay_no": sum(1 for t in pays if t["reaction"] == "拒绝"), "avg_price": round(sum(prices) / len(prices), 2) if prices else None}


def suggest(flow, st):
    """按公约 3.2 给出置信度建议（只会建议上调）。B：原型可跑、小样本；A：核心环节测过、成本效果有实测、至少一条付费意愿证据。"""
    rank = {"C": 1, "B": 2, "A": 3}
    cur = flow["confidence"]
    notes = []
    if st["runs"] >= 5 and st["cost_n"] >= 3 and st["pay_yes"] >= 1:
        target = "A"
    elif st["runs"] >= 3:
        target = "B"
    else:
        target = cur
    if target == "B":
        notes.append(f"已有 {st['runs']} 次试运行记录，满足 B 级「原型可跑、小样本数据」")
    if target == "A":
        notes.append(f"{st['runs']} 次试运行（其中 {st['cost_n']} 次记录了成本）且有 {st['pay_yes']} 条愿意付费的记录，满足 A 级条件")
    if rank[target] <= rank[cur]:
        gaps = []
        if cur != "A":
            if st["runs"] < 5:
                gaps.append(f"试运行再记 {max(0, (3 if cur == 'C' else 5) - st['runs'])} 次")
            if cur == "B":
                if st["cost_n"] < 3:
                    gaps.append(f"至少 3 次试运行记录实际成本（现在 {st['cost_n']} 次）")
                if st["pay_yes"] < 1:
                    gaps.append("至少 1 条「愿意付费」的验证记录")
        return {"to": None, "current": cur, "notes": [], "next": gaps}
    return {"to": target, "current": cur, "notes": notes, "next": []}


def demand_hints(flow, st, dem):
    """付费验证反写需求：愿意付费的记录出现后，提示可以把挂靠需求的强度上调（需要该需求有已核对的原帖摘录，见公约 4.3.1）。"""
    hints = []
    if not st["pay_yes"]:
        return hints
    for did in flow["demand_links"]:
        d = dem.get(did)
        if d and d["strength"] != "强" and any(s.get("verified") for s in d["sources"]):
            hints.append({"demand_id": did, "title": d["title"], "from": d["strength"],
                          "text": f"生产流 {flow['id']} 有 {st['pay_yes']} 条「愿意付费」验证，需求 {did} 现在是「{d['strength']}」，可在需求库里把强度上调为「强」并补上付费意愿证据"})
    return hints


def summary_for(flow, dem=None):
    items = load(flow["id"])
    st = stats(items)
    return {"stats": st, "suggest": suggest(flow, st), "demand_hints": demand_hints(flow, st, dem or {}), "count": len(items)}


def apply_to_flow(fid):
    """把实测数据写回生产流：单次成本、一次通过率、人工介入；置信度仅在满足规则时才上调。"""
    from . import demands, flows
    f = next((x for x in flows.load() if x["id"] == fid), None)
    if not f:
        return None
    items = load(fid)
    st = stats(items)
    new = json.loads(json.dumps(f))
    changed = []
    if st["avg_cost"] is not None:
        new["cost"]["per_run"] = st["avg_cost"]
        new["cost"]["assumption"] = f"实测：{st['cost_n']} 条试运行记录按覆盖的运行次数折算的单次花费（见验证记录）"
        changed.append(f"单次成本 {st['avg_cost']} 元（{st['cost_n']} 条记录按覆盖次数折算）")
    if st["runs"]:
        new["efficiency"]["first_pass_rate"] = f"{int(st['first_pass_rate'] * 100)}%（{st['first_pass']}/{st['runs']} 次）"
        changed.append(f"一次通过率 {new['efficiency']['first_pass_rate']}")
    if st["hours_per_run"] is not None:
        from . import validation
        hourly = validation.get_price()["hourly"]
        rate = hourly if hourly is not None else validation.DEFAULT_HOURLY
        new["cost"]["human_hours_per_run"] = st["hours_per_run"]
        new["cost"]["hourly"] = rate
        note = (f"【人工工时实测】{st['hours_n']} 条试运行共 {st['hours_total']} 小时、覆盖 {st['hours_runs']} 次运行 = {st['hours_per_run']} 小时/次，"
                f"按 ¥{rate}/小时{'（默认值，可在验证任务单里改）' if hourly is None else ''}折算")
        base = new["cost"]["assumption"]
        base = base.split("【人工工时实测】")[0].rstrip() if "【人工工时实测】" in base else base
        new["cost"]["assumption"] = (base + " " + note).strip()
        changed.append(f"人工工时 {st['hours_per_run']} 小时/次（{st['hours_n']} 条记录）")
    if st["avg_human_pct"] is not None:
        new["efficiency"]["human_touch"] = f"{st['avg_human_pct']}%（试运行平均）"
        changed.append(f"人工介入 {new['efficiency']['human_touch']}")
    sg = suggest(f, st)
    if sg["to"]:
        new["confidence"] = sg["to"]
        changed.append(f"置信度 {f['confidence']} → {sg['to']}")
        new["evidence"] = list(new["evidence"]) + [{"note": f"置信度上调为 {sg['to']}：" + "；".join(sg["notes"]), "url": ""}]
    if not changed:
        return {"flow": f, "changed": []}
    saved = flows.update(fid, new)
    return {"flow": saved, "changed": changed}
