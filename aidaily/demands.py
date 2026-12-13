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
# 证据档位：从弱到强。强度由最高档位决定，而不是由谁来「觉得」
TIERS = ["抱怨", "凑合", "已付费", "已成交"]


def tier_rank(t):
    return TIERS.index(t) if t in TIERS else -1


def auto_strength(sources):
    """按来源的证据档位算强度；来源都没标档位时返回 None（不干预）。
    已成交 → 强；两个以上来源达到「已付费」→ 强；一个「已付费」或有「凑合」→ 中；只有「抱怨」→ 弱。"""
    ranks = [tier_rank(s.get("tier")) for s in sources if tier_rank(s.get("tier")) >= 0]
    if not ranks:
        return None
    if max(ranks) >= 3 or sum(1 for r in ranks if r >= 2) >= 2:
        return "强"
    if max(ranks) >= 1:
        return "中"
    return "弱"


def max_tier(sources):
    r = max((tier_rank(s.get("tier")) for s in sources), default=-1)
    return TIERS[r] if r >= 0 else ""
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
                            "quote": _s(x.get("quote")), "verified": bool(x.get("verified")),
                            "tier": x.get("tier") if x.get("tier") in TIERS else ""})
    now = datetime.now().isoformat(timespec="minutes")
    return {
        "id": _s(d.get("id")) or (old or {}).get("id", ""),
        "title": _s(d.get("title")), "who": _s(d.get("who")), "problem": _s(d.get("problem")),
        "how_solved_today": _s(d.get("how_solved_today")), "gap": _s(d.get("gap")),
        "payer": _s(d.get("payer")), "willingness": _s(d.get("willingness")), "scale": _s(d.get("scale")),
        "ai_approach": _s(d.get("ai_approach")), "paid_alternatives": _s(d.get("paid_alternatives")),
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


def _grams(t):
    t = re.sub(r"\s+", "", t.lower())
    return {t[i:i + 2] for i in range(len(t) - 1)}


def similar(a, b):
    """两条需求标题的字面相似度（二字片段的重合比例），用来提醒可能重复。"""
    ga, gb = _grams(a), _grams(b)
    return len(ga & gb) / len(ga | gb) if ga and gb else 0.0


def check(d, others=None, track=None):
    """需求自身的可信度提示：强度要有证据支撑。lint 给出可点击去修改的具体问题（field 对应编辑器里的字段）。"""
    verified = sum(1 for s in d["sources"] if s["verified"])
    warns, lint = [], []
    def add(sev, text, field):
        lint.append({"sev": sev, "text": text, "field": field})
    if d["strength"] == "强" and not (d["willingness"] and d["willingness"] != "无"):
        warns.append("标为「强」，但没有写付费意愿证据")
    if d["strength"] == "强" and not verified:
        warns.append("标为「强」，但没有一条经过核对的原帖摘录")
    if not d["sources"]:
        warns.append("没有来源帖子，无法溯源")
    top, auto = max_tier(d["sources"]), auto_strength(d["sources"])
    if auto and STRENGTH.index(d["strength"]) < STRENGTH.index(auto):
        add("must", f"强度标成「{d['strength']}」，但来源里最高的证据档位只是「{top}」，按档位只配得上「{auto}」；补上更高档位的证据，或降级", "strength")
    if d["sources"] and not auto:
        add("tip", "来源还没有标证据档位（抱怨 / 凑合 / 已付费 / 已成交），强度只能靠感觉；逐个来源标一下", "sources")
    if d["strength"] != "弱" and not d.get("paid_alternatives"):
        add("tip", "没写现有付费替代品和价格：有人已经在花钱买别的方案，才说明这件事值钱", "paid_alternatives")
    nourl = [s for s in d["sources"] if not s["url"]]
    if nourl:
        add("must", f"{len(nourl)} 个来源没有链接，别人无法核对", "sources")
    if d["sources"] and not verified and d["strength"] != "弱":
        add("tip", "没有一条逐字核对的原文摘录；把帖子里的原话复制进「摘录」，保存时会自动核对", "sources")
    if len(d["sources"]) == 1 and d["strength"] != "弱":
        add("tip", "只有 1 个来源，「" + d["strength"] + "」可能被高估；再找一个独立来源，或降为「弱」", "sources")
    if d["strength"] != "弱" and not d["payer"]:
        add("tip", "没写付费主体：谁会为此付钱？写不出来通常说明它还不是生意", "payer")
    if not d["how_solved_today"]:
        add("tip", "没写「现在怎么解决」：没有现状就看不出替代方案和切换成本", "how_solved_today")
    if not d["gap"]:
        add("tip", "没写「现有方案的缺口」：这是我们能不能做出差异的关键", "gap")
    if len(d["title"]) < 8:
        add("tip", "一句话需求太短，写清「谁 + 什么场景 + 什么问题」", "title")
    dup = [o for o in (others or []) if o["id"] != d["id"] and similar(d["title"], o["title"]) >= 0.45]
    if dup:
        add("tip", "和 " + "、".join(f"{o['id']}（{o['title'][:14]}）" for o in dup[:2]) + " 很像，考虑合并", "title")
    if track is None and d["status"] != "放弃" and d["strength"] != "弱":
        add("tip", "还没有做过需求跟踪：点「更新跟踪」看看社区里这件事是升温还是降温", "")
    elif track:
        from datetime import date
        try:
            age = (date.today() - date.fromisoformat(track["date"])).days
        except Exception:  # noqa: BLE001
            age = 0
        if age > 14:
            add("tip", f"跟踪数据已经 {age} 天没更新，趋势可能过时", "")
    return {"verified_quotes": verified, "warnings": warns, "lint": lint, "tier": top, "auto_strength": auto}


def listing():
    from . import flows
    from . import demand_track
    fl = flows.load()
    out = []
    items = load()
    for d in items:
        linked = [{"id": f["id"], "name": f["name"], "confidence": f["confidence"], "status": f["status"]} for f in fl if d["id"] in f["demand_links"]]
        tr = demand_track.summary_for(d['id'])
        out.append(dict(d, flows=linked, check=check(d, items, tr), track=tr))
    return {"demands": out}


def create(raw):
    if not _s((raw or {}).get("title")):
        raise ValueError("需求必须写一句话标题")
    with _lock:
        items = _read()
        nums = [int(x["id"][2:]) for x in items if x["id"].startswith("D-") and x["id"][2:].isdigit()]
        d = normalize(raw)
        d["id"] = f"D-{(max(nums) + 1 if nums else 1):03d}"
        items.append(d)
        _write(items)
        return d


def update(did, raw):
    if not _s((raw or {}).get("title")):
        raise ValueError("需求必须写一句话标题")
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


_PLATFORMS = ("X（推特）", "小红书", "微信群或朋友圈", "访谈或客户对话", "其他")


def import_clues(clues, on_step=None):
    """手动导入线索：X、小红书等需要登录的平台不自动抓取，由使用者复制原文贴进来，智能体只在这些原文里整理需求（不入库，由使用者挑选保存）。"""
    from . import ai_tasks
    clean = []
    for c in (clues or [])[:12]:
        text = _s(c.get("text"))[:2000]
        if len(text) >= 10:
            plat = _s(c.get("platform"))[:20]
            clean.append({"platform": plat if plat in _PLATFORMS else "其他", "url": _s(c.get("url"))[:300], "text": text})
    if not clean:
        raise RuntimeError("请先粘贴至少一条线索（每条不少于 10 个字）")
    res, trace = ai_tasks.extract_clues(clean, [{"id": d["id"], "title": d["title"]} for d in load()], on_step)
    seen = [d["title"] for d in load()]
    for d in res["demands"]:
        d["origin"] = {"type": "clues", "count": len(clean)}
        d["dup_of"] = next((t for t in seen if t and (t in d["title"] or d["title"] in t)), "")
    res["trace"] = trace
    res["clue_count"] = len(clean)
    return res
