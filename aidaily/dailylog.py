"""每日运行记录：试运行期间逐天填写，自动汇总成「试运行」验证记录（模板见 验证模板/）。

一天一条（同一生产流同一天只留一条）。字段按模板的每日记录表设计：
  抓取成功/总页数、变动条数、抽查几条、其中误报、漏报、一次通过与否、返工原因、人工分钟、当天花费。
汇总规则（全部由程序算，不经过模型）：
  - 一次通过率、误报率（误报 ÷ 抽查）、人工分钟合计与每天平均、花费合计；
  - 把还没汇总的天数合成一条试运行记录：覆盖次数 = 天数，成本 = 花费合计（每天都填了才写），
    人工工时 = 分钟合计 ÷ 60，一次通过 = 通过天数占比 ≥ 6/7；
  - 已汇总的天数标记对应的试运行编号，不会被重复汇总；对应试运行被删除后，这些天恢复为未汇总。
数据存放在 data/daily_log.json（数据资产，不进版本快照）。
"""
import json
import threading
from collections import Counter
from datetime import date as _date

from . import config, trials

FILE = config.DATA_DIR.parent / "daily_log.json"
_lock = threading.Lock()
REASONS = ["抽取错价", "把促销价当原价", "规格对不上", "页面改版", "被反爬/封禁", "超时", "误报非价格变动", "其他"]
FP_STOP, FP_ACCEPT = 0.10, 0.05      # 放弃线与验收线（来自 F-004 的最小验证方案）
PASS_RATIO = 6 / 7                    # 一周里至少这么多天一次通过，该周才记「一次通过」


def _s(v):
    return (str(v) if v is not None else "").strip()


def normalize(raw):
    r = raw or {}
    d = _s(r.get("date"))[:10]
    try:
        dd = _date.fromisoformat(d)
    except ValueError:
        raise ValueError("日期格式不对")
    if dd > _date.today():
        raise ValueError("不能记录未来的日期")
    out = {"flow_id": _s(r.get("flow_id")), "date": d, "first_pass": bool(r.get("first_pass")), "reason": _s(r.get("reason")) if _s(r.get("reason")) in REASONS else "",
           "note": _s(r.get("note"))[:400]}
    for k, hi in (("pages_ok", 10000), ("pages_total", 10000), ("changes", 100000), ("checked", 100000), ("false_pos", 100000), ("missed", 100000)):
        n = trials._num(r.get(k), 0, hi)
        out[k] = int(n) if n is not None else None
    out["minutes"] = trials._num(r.get("minutes"), 0, 24 * 60)
    out["cost"] = trials._num(r.get("cost"), 0)
    if not out["flow_id"]:
        raise ValueError("缺少生产流编号")
    if out["minutes"] is None:
        raise ValueError("人工分钟必须填写（没有就填 0），否则人工成本会被低估")
    if out["pages_ok"] is not None and out["pages_total"] is not None and out["pages_ok"] > out["pages_total"]:
        raise ValueError("抓取成功的页数不能超过总页数")
    if out["checked"] is not None and out["false_pos"] is not None and out["false_pos"] > out["checked"]:
        raise ValueError("误报条数不能超过抽查条数")
    if not out["first_pass"] and not out["reason"]:
        out["reason"] = "其他"
    return out


def _read():
    try:
        return json.loads(FILE.read_text("utf-8"))["entries"]
    except Exception:  # noqa: BLE001
        return []


def _write(items):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps({"entries": items}, ensure_ascii=False, indent=1), "utf-8")


def load(flow_id):
    live = {t["id"] for t in trials.load(flow_id)}
    with _lock:
        items = [e for e in _read() if e["flow_id"] == flow_id]
    for e in items:
        if e.get("rolled") and e["rolled"] not in live:
            e["rolled"] = ""
    return sorted(items, key=lambda e: e["date"])


def upsert(raw):
    e = normalize(raw)
    from . import flows
    if not any(f["id"] == e["flow_id"] for f in flows.load()):
        raise ValueError(f"生产流 {e['flow_id']} 不存在")
    with _lock:
        items = _read()
        live = {t["id"] for t in trials.load(e["flow_id"])}
        old = next((x for x in items if x["flow_id"] == e["flow_id"] and x["date"] == e["date"]), None)
        if old and old.get("rolled") in live:
            raise ValueError(f"{e['date']} 已汇总进 {old['rolled']}，要改的话请先删除那条试运行记录")
        items = [x for x in items if not (x["flow_id"] == e["flow_id"] and x["date"] == e["date"])]
        e["rolled"] = ""
        items.append(e)
        _write(items)
    return e


def delete(flow_id, day):
    with _lock:
        items = _read()
        keep = [x for x in items if not (x["flow_id"] == flow_id and x["date"] == day)]
        if len(keep) == len(items):
            return False
        _write(keep)
        return True


def delete_for_flow(flow_id):
    with _lock:
        _write([x for x in _read() if x["flow_id"] != flow_id])


def summary(flow_id, flow=None, ev=None):
    items = load(flow_id)
    n = len(items)
    s = {"days": n, "target_days": 14, "reasons": [], "alerts": [], "unrolled": sum(1 for e in items if not e["rolled"])}
    if not n:
        return s
    ok_days = sum(1 for e in items if e["first_pass"])
    chk = sum(e["checked"] or 0 for e in items)
    fp = sum(e["false_pos"] or 0 for e in items)
    tot_pg = sum(e["pages_total"] or 0 for e in items)
    ok_pg = sum(e["pages_ok"] or 0 for e in items if e["pages_total"])
    mins = sum(e["minutes"] for e in items)
    costed = [e for e in items if e["cost"] is not None]
    s.update(first_pass_days=ok_days, first_pass_rate=round(ok_days / n, 2), checked=chk, false_pos=fp, fp_rate=round(fp / chk, 3) if chk else None,
             missed=sum(e["missed"] or 0 for e in items), fetch_ok_rate=round(ok_pg / tot_pg, 3) if tot_pg else None,
             minutes=round(mins, 1), minutes_per_day=round(mins / n, 1), cost=round(sum(e["cost"] for e in costed), 2), cost_days=len(costed),
             reasons=[{"name": k, "count": v} for k, v in Counter(e["reason"] for e in items if e["reason"]).most_common()])
    if chk >= 10 and s["fp_rate"] > FP_STOP:
        s["alerts"].append(f"误报率 {s['fp_rate'] * 100:.1f}% 已超过放弃线 {int(FP_STOP * 100)}%（抽查 {chk} 条）。按事先定的规则，该停下来查原因，而不是继续跑。")
    elif chk >= 10 and s["fp_rate"] > FP_ACCEPT:
        s["alerts"].append(f"误报率 {s['fp_rate'] * 100:.1f}%，高于验收线 {int(FP_ACCEPT * 100)}%，还没到放弃线 {int(FP_STOP * 100)}%。")
    elif chk < 10:
        s["alerts"].append(f"累计抽查 {chk} 条，不足 10 条，误报率还不能下结论。")
    if flow and n >= 3:
        price = (flow.get("monetization") or {}).get("price_per_month")
        runs = (flow.get("cost") or {}).get("runs_per_month") or 30
        from . import validation
        rate = validation.get_price()["hourly"]
        rate = validation.DEFAULT_HOURLY if rate is None else rate
        human = round(mins / n / 60 * runs * rate, 1)
        machine = round(s["cost"] / len(costed) * runs, 1) if costed else (ev or {}).get("monthly_cost")
        if machine is not None:
            total = round(machine + human, 1)
            line = f"按这 {n} 天，每天约 {s['minutes_per_day']} 分钟人工，折合每月 ¥{human}（¥{rate}/小时）；加机器 ¥{machine}，含人工约 ¥{total}/月"
            if price:
                line += f"，月报价 {price} 元" + ("，盖不住成本。" if price < total else f"，毛利约 {round((price - total) / price * 100)}%。")
            s["alerts"].append(line)
    return s


def rollup(flow_id, dates=None):
    """把未汇总的天数合成一条试运行记录。"""
    items = [e for e in load(flow_id) if not e["rolled"] and (not dates or e["date"] in dates)]
    if not items:
        raise ValueError("没有可汇总的天数")
    n = len(items)
    ok = sum(1 for e in items if e["first_pass"])
    cost = round(sum(e["cost"] for e in items), 4) if all(e["cost"] is not None for e in items) else None
    mins = sum(e["minutes"] for e in items)
    rng = items[0]["date"] if n == 1 else f"{items[0]['date']}～{items[-1]['date']}"
    chk = sum(e["checked"] or 0 for e in items)
    fp = sum(e["false_pos"] or 0 for e in items)
    note = f"[每日记录 {rng}] {n} 天，一次通过 {ok} 天" + (f"，抽查 {chk} 条、误报 {fp} 条" if chk else "") + ("" if cost is not None else "；有天数没填花费，成本未写入")
    t = trials.add({"flow_id": flow_id, "kind": "试运行", "date": items[-1]["date"], "first_pass": ok / n >= PASS_RATIO, "cost": cost, "hours": round(mins / 60, 2),
                    "runs_covered": n, "human_pct": round(sum(1 for e in items if e["minutes"] > 0) / n * 100), "note": note})
    with _lock:
        allitems = _read()
        days = {e["date"] for e in items}
        for x in allitems:
            if x["flow_id"] == flow_id and x["date"] in days:
                x["rolled"] = t["id"]
        _write(allitems)
    return t
