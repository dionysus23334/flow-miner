"""分类、实体识别、打分、统计与（可选）Claude 增强分析。"""
import hashlib
import re
from collections import Counter
from datetime import datetime, timedelta, timezone

from . import config

LOCAL_TZ = timezone(timedelta(hours=config.UTC_OFFSET_HOURS))
_AI_WORD = re.compile(r"(?<![a-z])ai(?![a-z])", re.I)


def item_id(url):
    return hashlib.sha1(url.encode("utf-8")).hexdigest()[:10]


def _norm_title(t):
    return re.sub(r"[^\w一-鿿]+", "", t.lower())[:80]


def is_ai_related(text):
    low = text.lower()
    if _AI_WORD.search(text):
        return True
    return any(k.lower() in low for k in config.AI_KEYWORDS if k.lower() != "ai")


def categorize(text):
    low = " " + text.lower() + " "
    best, best_hits, tags = None, 0, []
    for cid, _name, kws in config.CATEGORIES:
        hits = sum(1 for k in kws if k in low)
        if hits:
            tags.append(cid)
        if hits > best_hits:
            best, best_hits = cid, hits
    return best or "product", tags


def entities_of(text):
    low = " " + text.lower() + " "
    return [name for name, kws in config.ENTITIES.items() if any(k in low for k in kws)]


def score_item(it, now):
    w = config.SOURCE_WEIGHT.get(it["source"]["type"], 1.0)
    age_h = max(0.0, (now - it["_dt"]).total_seconds() / 3600)
    recency = max(0.0, 1.5 - age_h / 24)
    ent = min(len(it["entities"]), 3) * 0.5
    cat_bonus = 0.6 if it["category"] in ("model", "policy", "business") else 0.0
    return round(w + recency + ent + cat_bonus, 2)


def select_items(results, now, window_hours):
    start = now - timedelta(hours=window_hours)
    seen_url, seen_title, dup = set(), set(), 0
    pool = []
    source_stats = []
    for r in results:
        src = r["source"]
        in_window = 0
        for raw in r["items"]:
            dt = raw["published"]
            if dt is None or dt < start or dt > now + timedelta(hours=1):
                continue
            extra = {}
            hn = re.search(r"Points:\s*(\d+).*?Comments:\s*(\d+)", raw["summary"] or "")
            if raw["summary"].startswith("Article URL"):
                if hn:
                    extra = {"points": int(hn.group(1)), "comments": int(hn.group(2))}
                raw = dict(raw, summary=(f"Hacker News 讨论：{extra['points']} 分 · {extra['comments']} 条评论" if extra else ""))
            text = f"{raw['title']} {raw['summary']}"
            if src.get("filter") and not is_ai_related(text):
                continue
            key_u, key_t = raw["url"].split("?")[0].rstrip("/"), _norm_title(raw["title"])
            if key_u in seen_url or key_t in seen_title:
                dup += 1
                continue
            seen_url.add(key_u)
            seen_title.add(key_t)
            cat, tags = categorize(text)
            if src["type"] == "research":
                cat = "research"
            it = {
                "id": item_id(raw["url"]),
                "title": raw["title"],
                "url": raw["url"],
                "summary": raw["summary"],
                "image": raw.get("image"),
                "source": {"name": src["name"], "type": src["type"], "feed": src["url"]},
                "published_at": dt.astimezone(LOCAL_TZ).isoformat(timespec="minutes"),
                "lang": src.get("lang", "en"),
                "category": cat,
                "tags": sorted(set(tags) | {cat}),
                "entities": entities_of(text),
                "_dt": dt,
            }
            if extra:
                it["engagement"] = extra
            it["score"] = score_item(it, now)
            pool.append(it)
            in_window += 1
        source_stats.append({
            "name": src["name"], "type": src["type"], "url": src["url"],
            "status": "ok" if r["error"] is None else "error",
            "items_fetched": len(r["items"]), "items_in_window": in_window,
            "elapsed_s": r["elapsed"], "error": r["error"],
        })
    # 单信源上限，避免刷屏
    pool.sort(key=lambda x: x["score"], reverse=True)
    per_src, picked = Counter(), []
    for it in pool:
        cap = config.RESEARCH_CAP if it["source"]["type"] == "research" else config.PER_SOURCE_CAP
        if per_src[it["source"]["name"]] >= cap:
            continue
        per_src[it["source"]["name"]] += 1
        picked.append(it)
    for s in source_stats:
        s["items_selected"] = per_src.get(s["name"], 0)
    return picked, source_stats, dup


def build_stats(items, now, prev_report=None):
    cat_names = {c[0]: c[1] for c in config.CATEGORIES}
    by_cat = Counter(i["category"] for i in items)
    by_src = Counter(i["source"]["name"] for i in items)
    by_type = Counter(i["source"]["type"] for i in items)
    ent = Counter(e for i in items for e in i["entities"])
    hours = [0] * 24
    for i in items:
        hours[i["_dt"].astimezone(LOCAL_TZ).hour] += 1

    prev_ent = {}
    if prev_report:
        prev_ent = {e["name"]: e["count"] for e in prev_report.get("analysis", {}).get("entities", [])}
    total = len(items) or 1
    entities = [{"name": n, "count": c, "share": round(c / total, 3),
                 "delta_vs_prev": (c - prev_ent.get(n, 0)) if prev_report else None}
                for n, c in ent.most_common(15)]
    categories = [{"id": cid, "name": cat_names[cid], "count": by_cat.get(cid, 0),
                   "share": round(by_cat.get(cid, 0) / total, 3)} for cid, _, _ in config.CATEGORIES]
    categories.sort(key=lambda x: x["count"], reverse=True)
    return {
        "by_category": categories,
        "by_source": [{"name": n, "count": c} for n, c in by_src.most_common()],
        "by_source_type": dict(by_type),
        "entities": entities,
        "hourly_distribution": hours,
    }


def rule_insights(items, stats, source_stats, prev_report, window_hours):
    """全部基于计数生成的事实性结论，保证可复核。"""
    n = len(items)
    out = []
    if not n:
        return ["窗口期内未抓取到符合条件的 AI 资讯。"]
    top_cat = stats["by_category"][0]
    out.append(f"过去 {window_hours} 小时共收录 {n} 条 AI 资讯，「{top_cat['name']}」占比最高（{top_cat['count']} 条，{top_cat['share']*100:.0f}%）。")
    if stats["entities"]:
        e = stats["entities"][0]
        line = f"讨论度最高的机构/产品为 {e['name']}，在 {e['count']} 条资讯中被提及"
        if e["delta_vs_prev"] is not None:
            line += f"（较上一期 {e['delta_vs_prev']:+d}）"
        out.append(line + "。")
    off = stats["by_source_type"].get("official", 0)
    if off:
        names = sorted({i["source"]["name"] for i in items if i["source"]["type"] == "official"})
        out.append(f"官方渠道发布 {off} 条，来自 {'、'.join(names)}。")
    risers = [e for e in stats["entities"] if (e["delta_vs_prev"] or 0) >= 2]
    if risers:
        out.append("热度上升：" + "、".join(f"{e['name']}（{e['delta_vs_prev']:+d}）" for e in risers[:4]) + "。")
    ok = sum(1 for s in source_stats if s["status"] == "ok")
    out.append(f"信源健康度：{ok}/{len(source_stats)} 个信源抓取成功。")
    if prev_report:
        pn = prev_report.get("summary", {}).get("total_items", 0)
        out.append(f"资讯总量较上一期（{prev_report.get('date')}）{n - pn:+d} 条。")
    return out
