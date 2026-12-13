"""验证任务单：把「生产流从 C 走向 A」拆成能直接动手的事（《项目公约》3.2、路线图 1 与 5）。

全部由规则生成，不经过模型：
  1. 缺口：试运行还差几次、实际成本还差几次、有没有人愿意付费；
  2. 怎么做：用这条生产流自己的输入、交付物、付费方、报价填好的访谈提纲；
  3. 怎样算过：成本线（报价至少盖住单客户月成本）、一次通过率不低于自己声明的数；
  4. 平台自己运行的生产流（日报、技术趋势）：运行日志里已经有真实的运行记录，可以一键导入为试运行
     （只导入真实发生过的，不编数；成本需要先填模型单价）。
"""
import json
from datetime import datetime

from . import config, trials

PRICE_FILE = config.DATA_DIR.parent / "price.json"
# 平台自己跑的生产流 → 对应的智能体任务（见 harness 运行记录）
SYSTEM_TASKS = {"F-001": {"translate", "brief", "cluster_events"}, "F-002": {"analyse_repos"}}
GAP = 300  # 秒：同一条流水线的任务之间间隔不超过 5 分钟，算一次运行


DEFAULT_HOURLY = 40  # 元/小时：沿用生产流自己的价值估算所用的小时费率；可在验证任务单里改


def get_price():
    try:
        p = json.loads(PRICE_FILE.read_text("utf-8"))
    except Exception:  # noqa: BLE001
        p = {}
    ok = lambda v: v if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0 else None  # noqa: E731
    return {"input": ok(p.get("input")), "output": ok(p.get("output")), "hourly": ok(p.get("hourly"))}


def set_price(raw):
    """模型单价（元 / 百万 tokens）与人工小时费率（元 / 小时）。只更新传进来的字段，留空的字段不变。"""
    cur = get_price()
    for k, hi in (("input", 10000), ("output", 10000), ("hourly", 100000)):
        v = (raw or {}).get(k)
        if v in (None, ""):
            continue
        try:
            n = float(v)
        except (TypeError, ValueError):
            raise ValueError("单价与费率需要是数字")
        if n < 0 or n > hi:
            raise ValueError("数值超出合理范围")
        cur[k] = n
    PRICE_FILE.parent.mkdir(parents=True, exist_ok=True)
    PRICE_FILE.write_text(json.dumps(cur), "utf-8")
    return cur


def _ts(s):
    return datetime.fromisoformat(s).timestamp()


def system_runs(fid):
    """从运行日志里还原平台自己的运行：每次 = 一串间隔很近的相关任务。"""
    tasks = SYSTEM_TASKS.get(fid)
    if not tasks:
        return []
    try:
        rows = [json.loads(x) for x in (config.DATA_DIR.parent / "harness_log.jsonl").read_text("utf-8").splitlines() if x.strip()]
    except Exception:  # noqa: BLE001
        return []
    rows = sorted((r for r in rows if r.get("task") in tasks), key=lambda r: r["ts"])
    groups, cur, last = [], [], None
    for r in rows:
        t = _ts(r["ts"])
        if cur and t - last > GAP:
            groups.append(cur)
            cur = []
        cur.append(r)
        last = t
    if cur:
        groups.append(cur)
    price = get_price()
    out = []
    for g in groups:
        tin = sum((r.get("tokens") or {}).get("in", 0) for r in g)
        tout = sum((r.get("tokens") or {}).get("out", 0) for r in g)
        cost = round((tin * price["input"] + tout * price["output"]) / 1e6, 4) if price["input"] is not None and price["output"] is not None else None
        out.append({"mark": f"[运行日志 {g[0]['ts'][:19]}]", "date": g[0]["ts"][:10], "time": g[0]["ts"][11:16], "tasks": len(g), "tokens_in": tin, "tokens_out": tout,
                    "first_pass": all(r.get("ok") and r.get("attempts") == 1 for r in g), "cost": cost, "seconds": round(sum(r.get("ms") or 0 for r in g) / 1000, 1)})
    return out


def _recorded(fid):
    return {t["note"].split("]")[0] + "]" for t in trials.load(fid) if t["note"].startswith("[运行日志")}


def import_runs(fid):
    """把还没记录过的真实运行导入为试运行。人工介入比例没有依据，留空，不写 0。"""
    done = _recorded(fid)
    n = 0
    for r in system_runs(fid):
        if r["mark"] in done:
            continue
        trials.add({"flow_id": fid, "kind": "试运行", "date": r["date"], "first_pass": r["first_pass"], "cost": r["cost"],
                    "note": f"{r['mark']} {r['tasks']} 个任务，{r['tokens_in']:,} 入 / {r['tokens_out']:,} 出 tokens（自动导入）"})
        n += 1
    return n


def _pct(s):
    """从「0.7」「70%」「首月约 20%（…）」这类写法里取第一个数，换算成百分数。"""
    import re
    m = re.search(r"(\d+(?:\.\d+)?)\s*(%?)", str(s or ""))
    if not m:
        return None
    v = float(m.group(1))
    return v if m.group(2) or v > 1 else v * 100


def plan(flow, st, ev):
    """flow：生产流；st：trials.stats；ev：flows.evaluate 的结果。"""
    fid = flow["id"]
    mon, eff = flow.get("monetization") or {}, flow.get("efficiency") or {}
    system = fid in SYSTEM_TASKS
    sysruns = system_runs(fid)
    recorded = _recorded(fid)
    importable = [r for r in sysruns if r["mark"] not in recorded]
    price = mon.get("price_per_month")
    monthly = ev.get("monthly_cost")
    tasks = []
    claim = _pct(eff.get("first_pass_rate"))
    bar_pass = f"一次通过率不低于你自己写的 {int(claim)}%" if claim else "一次通过率要自己定个线（建议 ≥70%）"
    if system:
        how = (f"平台自己每天在跑这条流，运行日志里已有 {len(sysruns)} 次真实运行，其中 {len(importable)} 次还没记录；点下面的「导入 N 次运行」即可。"
               "注意：里面可能含开发调试时手动触发的运行，导入后可逐条删除。")
    else:
        i = flow.get("input")
        inp = (i.get("data") if isinstance(i, dict) else str(i or "")).strip().replace("\n", " ")[:90]
        how = f"拿 2–3 份真实输入（{inp or '见生产流的「输入」'}）按编排真的跑一遍，每次记：一次是否通过、实际花了多少钱、人工改了百分之几。"
    tasks.append({"code": "runs", "title": "试运行达到 5 次", "have": st["runs"], "need": 5, "how": how, "done": f"累计 5 次；{bar_pass}。"})
    tasks.append({"code": "cost", "title": "其中 3 次记录实际成本", "have": st["cost_n"], "need": 3,
                  "how": "成本 = 这次运行的模型用量 × 单价 + 抓取、视频生成等外部花费。" + ("模型单价填在下面后，导入的运行会自动算出成本。" if system else "按账单或接口返回的用量如实填，不要用估算。"),
                  "done": "3 次有实测成本，写回后会替换生产流里的估算值。"})
    tasks.append({"code": "hours", "title": "其中 3 次记录人工工时", "have": st.get("hours_n", 0), "need": 3,
                  "how": "每次试运行结束后，记下你自己花的小时数（抽检、改错、处理报错、接入新页面都算），以及这条记录覆盖了几次运行（跑了 2 周每天一次就填 14）。",
                  "done": "3 条有工时；写回后会算出「每次运行的人工小时」和含人工的月成本，这通常比机器成本大得多。"})
    payer = mon.get("payer") or "潜在付费方"
    if "假设" in payer:
        payer = payer.replace("（假设，未验证）", "")
    tasks.append({"code": "pay", "title": "至少 1 位付费方明确愿意付费", "have": st["pay_yes"], "need": 1,
                  "how": f"找 5 位 {payer}，按下面的提纲各聊一次（10 分钟即可）。只把「说了具体金额，或愿意预付/预约」的记成「愿意付费」；只说「不错」「有意思」记成「有兴趣」。",
                  "done": ("报价不低于单客户月成本约 %s 元" % monthly if monthly else "报价要高于单客户的月成本（先把成本测出来）") + "；5 位里至少 1 位愿意，2 位以上才算强信号。"})
    script = [
        f"你现在是怎么解决这件事的？（对比：{mon.get('alternatives') or '人工、通用工具'}）每次花多少时间或钱？",
        "上一次遇到这个问题是什么时候？当时具体怎么处理的？（没发生过 = 需求不真实）",
        f"我给你看一份样品（{(flow.get('delivery') or '').strip()[:80]}）。哪里有用、哪里不对？",
        f"如果每月 {price} 元，你今天会订吗？" if price else "你愿意为它每月付多少钱？（让对方先报，不要先给价）",
        "如果下周就能开通，你愿意先预付或先预约吗？",
        "你会推荐给谁？能帮我介绍一位吗？",
    ]
    warn = []
    if price and monthly and price < monthly:
        warn.append(f"按现在的假设，每月报价 {price} 元还盖不住单客户月成本约 {monthly} 元（估算值）。先测出真实成本，再决定是降成本还是调价，否则验证出「愿意付费」也是亏的。")
    ht = _pct(eff.get("human_touch"))
    hpr = st.get("hours_per_run")
    if hpr is not None and (flow.get("cost") or {}).get("runs_per_month"):
        rate = get_price()["hourly"]
        rate = DEFAULT_HOURLY if rate is None else rate
        hm = round(hpr * flow["cost"]["runs_per_month"] * rate, 1)
        total = round((monthly or 0) + hm, 1)
        line = f"按实测工时，人工约 {hpr} 小时/次，折算每月 ¥{hm}（¥{rate}/小时），含人工的月成本约 ¥{total}"
        if price:
            line += f"，月报价 {price} 元" + ("，已经盖不住成本。" if price < total else "，能盖住成本，毛利约 %d%%。" % round((price - total) / price * 100))
        warn.append(line)
    elif not system and ht and monthly:
        warn.append(f"月成本约 {monthly} 元只含机器（模型、抓取）；生产流写了人工介入约 {int(ht)}%，维护与抽检的工时要另算。工时往往是最大的一项，试运行时请把花的小时数也记下来。")
    if not price:
        warn.append("还没有写月报价：访谈时让对方先报价，并把数字记在验证记录里。")
    return {"warn": warn, "tasks": tasks, "script": script, "system": system, "runs": sysruns, "importable": len(importable), "price": get_price(), "default_hourly": DEFAULT_HOURLY,
            "rules": "记录要如实：被拒绝、没兴趣的也要记，否则统计没有意义。记完回到上面点「写回生产流」，置信度只会在满足公约 3.2 时才建议上调。"}
