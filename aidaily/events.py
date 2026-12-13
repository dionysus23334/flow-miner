"""事件聚合：把「同一件事」的多篇报道合并成一个事件，并按被多少家信源报道来排热度。

做法：先让 DeepSeek 只依据标题/摘要判断哪些条目说的是同一件具体的事（发布、融资、事故、诉讼……），
没有密钥或调用失败时，退回到「共享稀有词」的规则聚类。聚合结果都做了校验：
id 必须真实存在、每个条目最多属于一个事件、事件至少两篇。
"""
import json
import re
from collections import Counter

from . import config, harness, llm

STOP = set("""the a an of to in on for and or with by from at as is are be this that it its into over new ai using
via how what why can will your you our we us more than about after before not now""".split())
GENERIC = {"model", "models", "agent", "agents", "launch", "launches", "release", "releases", "announces", "introducing",
           "introduces", "says", "claude", "openai", "google", "anthropic", "gpt", "llm", "data", "open", "source"}
TOKEN = re.compile(r"[A-Za-z][A-Za-z0-9.\-]{2,}")


def _tokens(text):
    out = set()
    for t in TOKEN.findall(text):
        t = t.lower().strip(".-")
        if t in STOP or t in GENERIC or len(t) < 3:
            continue
        out.add(t)
    return out


def rule_groups(items):
    """兜底：两篇共享 ≥2 个稀有词（或共享带数字的型号词）就视为同一事件，并查集合并。"""
    toks = [_tokens(i["title"]) for i in items]
    parent = list(range(len(items)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a in range(len(items)):
        for b in range(a + 1, len(items)):
            if items[a]["source"]["name"] == items[b]["source"]["name"]:
                continue
            shared = toks[a] & toks[b]
            model_like = [t for t in shared if re.search(r"\d", t)]
            if len(shared) >= 2 or (model_like and len(shared) >= 1 and len(model_like[0]) >= 4):
                parent[find(a)] = find(b)
    groups = {}
    for idx in range(len(items)):
        groups.setdefault(find(idx), []).append(items[idx]["id"])
    return [g for g in groups.values() if len(g) >= 2]


def llm_groups(items, key):
    """交给智能体引擎的「事件归并」任务，引擎负责校验 id、去重并在出错时让模型修正。"""
    from . import ai_tasks
    return [{"ids": e["ids"], "title": e["title"].strip(), "summary": (e.get("summary") or "").strip()} for e in ai_tasks.cluster_events(items)]


def build_events(items, prev_events=None, use_llm=True):
    """返回 (events, method)。条目集合没变时复用上一次的聚合，不重复调用模型。"""
    pool = items[:45]
    key_ids = sorted(i["id"] for i in pool)
    if prev_events and prev_events.get("key") == key_ids:
        return [e for e in prev_events["events"] if e["source_count"] >= 2], prev_events.get("method", "reused"), key_ids
    by_id = {i["id"]: i for i in pool}
    groups, method = None, "rule"
    key = llm.api_key() if use_llm else None
    if key:
        try:
            groups, method = llm_groups(pool, key), "deepseek"
        except (harness.HarnessError, Exception):  # noqa: BLE001
            groups = None
    if groups is None:
        groups = [{"ids": g, "title": "", "summary": ""} for g in rule_groups(pool)]
        method = "rule"

    events = []
    for n, g in enumerate(groups):
        members = sorted((by_id[x] for x in g["ids"]), key=lambda i: i["published_at"])
        srcs = []
        for m in members:
            if m["source"]["name"] not in srcs:
                srcs.append(m["source"]["name"])
        types = Counter(m["source"]["type"] for m in members)
        heat = sum(config.SOURCE_WEIGHT.get(m["source"]["type"], 1.0) for m in {m["source"]["name"]: m for m in members}.values())
        heat += 0.4 * (len(members) - len(srcs))
        best = max(members, key=lambda m: (config.SOURCE_WEIGHT.get(m["source"]["type"], 1.0), bool(m.get("image"))))
        photo = next((m for m in sorted(members, key=lambda m: -config.SOURCE_WEIGHT.get(m["source"]["type"], 1.0)) if m.get("image")), None)
        cat = Counter(m["category"] for m in members).most_common(1)[0][0]
        ents = [e for e, _ in Counter(e for m in members for e in m["entities"]).most_common(6)]
        events.append({
            "id": "ev" + members[0]["id"][:6],
            "title": g["title"] or (best.get("title_zh") or best["title"]),
            "summary": g["summary"] or (best.get("summary_zh") or best["summary"]),
            "item_ids": [m["id"] for m in members],
            "item_count": len(members),
            "source_count": len(srcs),
            "sources": srcs,
            "has_official": types.get("official", 0) > 0,
            "category": cat,
            "entities": ents,
            "heat": round(heat, 1),
            "first_seen": members[0]["published_at"],
            "latest": members[-1]["published_at"],
            "image": photo["image"] if photo else None,
            "lead_item_id": best["id"],
        })
    events = [e for e in events if e["source_count"] >= 2]  # 同一信源的连续报道不算「多源」
    events.sort(key=lambda e: (-e["heat"], e["first_seen"]))
    return events, method, key_ids
