"""需求库：市场「要什么」。存取、规范化、与生产流的关联，以及调研智能体的调用。

字段与强度分级见《项目公约》第四章。数据存放在 data/demands.json（数据资产，不进版本快照）。
"""
import json
import re
import threading
from datetime import datetime

from . import config, harness

FILE = config.DATA_DIR.parent / "demands.json"
_lock = threading.Lock()
STRENGTH = ["强", "中", "弱"]
STATUS = ["待验证", "验证中", "已验证", "放弃"]


def _s(v):
    return (str(v) if v is not None else "").strip()


def _list(v):
    if isinstance(v, str):
        v = re.split(r"[,，\n]", v)
    return [_s(x) for x in (v or []) if _s(x)]


def normalize(raw, old=None):
    d = raw or {}
    sources = []
    for x in d.get("sources") or []:
        if isinstance(x, dict) and (_s(x.get("url")) or _s(x.get("title"))):
            sources.append({"title": _s(x.get("title")), "url": _s(x.get("url")), "platform": _s(x.get("platform")),
                            "quote": _s(x.get("quote")), "verified": bool(x.get("verified"))})
    now = datetime.now().isoformat(timespec="minutes")
    return {
        "id": _s(d.get("id")) or (old or {}).get("id", ""),
        "title": _s(d.get("title")), "who": _s(d.get("who")), "problem": _s(d.get("problem")),
        "how_solved_today": _s(d.get("how_solved_today")), "gap": _s(d.get("gap")),
        "payer": _s(d.get("payer")), "willingness": _s(d.get("willingness")), "scale": _s(d.get("scale")),
        "ai_approach": _s(d.get("ai_approach")),
        "strength": d.get("strength") if d.get("strength") in STRENGTH else "弱",
        "status": d.get("status") if d.get("status") in STATUS else "待验证",
        "sources": sources, "tags": _list(d.get("tags"))[:6], "notes": _s(d.get("notes")),
        "keywords": [k for k in _list(d.get("keywords")) if 2 <= len(k) <= 60][:4],
        "origin": d.get("origin") if isinstance(d.get("origin"), dict) else (old or {}).get("origin", {"type": "manual", "topic": ""}),
        "created_at": (old or {}).get("created_at") or _s(d.get("created_at")) or now, "updated_at": now,
    }


def _read():
    try:
        return json.loads(FILE.read_text("utf-8"))["demands"]
    except Exception:  # noqa: BLE001
        return []


def _write(items):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps({"demands": items}, ensure_ascii=False, indent=2), "utf-8")


def load():
    with _lock:
        return _read()


def check(d):
    """需求自身的可信度提示：强度要有证据支撑。"""
    verified = sum(1 for s in d["sources"] if s["verified"])
    warns = []
    if d["strength"] == "强" and not (d["willingness"] and d["willingness"] != "无"):
        warns.append("标为「强」，但没有写付费意愿证据")
    if d["strength"] == "强" and not verified:
        warns.append("标为「强」，但没有一条经过核对的原帖摘录")
    if not d["sources"]:
        warns.append("没有来源帖子，无法溯源")
    return {"verified_quotes": verified, "warnings": warns}


def listing():
    from . import flows
    from . import demand_track
    fl = flows.load()
    out = []
    for d in load():
        linked = [{"id": f["id"], "name": f["name"], "confidence": f["confidence"], "status": f["status"]} for f in fl if d["id"] in f["demand_links"]]
        out.append(dict(d, flows=linked, check=check(d), track=demand_track.summary_for(d['id'])))
    return {"demands": out}


def create(raw):
    with _lock:
        items = _read()
        nums = [int(x["id"][2:]) for x in items if x["id"].startswith("D-") and x["id"][2:].isdigit()]
        d = normalize(raw)
        d["id"] = f"D-{(max(nums) + 1 if nums else 1):03d}"
        items.append(d)
        _write(items)
        return d


def update(did, raw):
    with _lock:
        items = _read()
        for i, old in enumerate(items):
            if old["id"] == did:
                items[i] = normalize(dict(raw, id=did), old)
                _write(items)
                return items[i]
    return None


def delete(did):
    with _lock:
        items = _read()
        keep = [x for x in items if x["id"] != did]
        if len(keep) == len(items):
            return False
        _write(keep)
        return True


def research(topic, on_step=None):
    """调研智能体：去社区里看帖子，提炼出有来源、有原文摘录的需求候选（不入库，由使用者挑选保存）。"""
    from . import ai_tasks
    topic = _s(topic)
    if len(topic) < 2:
        raise RuntimeError("请先写一个调研主题或方向（至少 2 个字）")
    res, trace = ai_tasks.research_demands(topic, [{"id": d["id"], "title": d["title"]} for d in load()], on_step)
    seen_titles = [d["title"] for d in load()]
    for d in res["demands"]:
        d["origin"] = {"type": "research", "topic": topic}
        d["dup_of"] = next((t for t in seen_titles if t and (t in d["title"] or d["title"] in t)), "")
    res["trace"] = trace
    return res
