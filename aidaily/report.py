"""组装结构化 JSON 报告并落盘。"""
import json
import time
from datetime import datetime, timedelta, timezone

from . import analyze, config, events as events_mod, fetch, github, llm as deepseek, net

SCHEMA_VERSION = "1.0"


CACHE = config.DATA_DIR.parent / "cache.json"


def _load_cache():
    try:
        return json.loads(CACHE.read_text("utf-8"))
    except Exception:
        return {}


def _save_cache(cache, items):
    for it in items:
        cache[it["id"]] = {k: it.get(k) for k in ("title_zh", "summary_zh", "image", "_img_checked") if it.get(k)}
    keep = dict(list(cache.items())[-1500:])
    CACHE.write_text(json.dumps(keep, ensure_ascii=False), "utf-8")


def list_reports():
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    out = []
    for p in sorted(config.DATA_DIR.glob("*.json"), reverse=True):
        try:
            d = json.loads(p.read_text("utf-8"))
            out.append({"date": d["date"], "generated_at": d["generated_at"],
                        "total_items": d["summary"]["total_items"], "headline": d["summary"]["headline"]})
        except Exception:
            continue
    return out


def load_report(date):
    p = config.DATA_DIR / f"{date}.json"
    return json.loads(p.read_text("utf-8")) if p.exists() else None


def _previous(date):
    for r in list_reports():
        if r["date"] < date:
            return load_report(r["date"])
    return None


def build_report(use_llm=True, log=print):
    now = datetime.now(timezone.utc)
    local_now = now.astimezone(analyze.LOCAL_TZ)
    date = local_now.strftime("%Y-%m-%d")
    if not net.is_online():
        # 离线：不去抓、不覆盖，直接沿用已有的最新一期，网站照常可读
        lst = list_reports()
        if not lst:
            raise RuntimeError("当前离线，而且还没有任何历史报告可用")
        log(f"当前离线，沿用已有的最新一期（{lst[0]['date']}）")
        return load_report(lst[0]["date"])
    deepseek.reset_usage()
    t0 = time.time()
    tick = lambda msg: log(f"{msg}（{time.time() - t0:.1f}s）")  # noqa: E731
    log(f"[{local_now:%H:%M:%S}] 抓取 {len(config.SOURCES)} 个信源…")
    results = fetch.fetch_all()
    tick("信源抓取完成")

    window = config.WINDOW_HOURS
    items, source_stats, dup = analyze.select_items(results, now, window)
    if len(items) < config.MIN_ITEMS:
        window = config.FALLBACK_WINDOW_HOURS
        items, source_stats, dup = analyze.select_items(results, now, window)
    log(f"窗口 {window}h，收录 {len(items)} 条（去重 {dup}）")

    cache = _load_cache()
    for it in items:  # 已翻译 / 已查过配图的条目直接复用，刷新不再重复请求
        c = cache.get(it["id"])
        if c:
            it.update({k: v for k, v in c.items() if k in ("title_zh", "summary_zh", "image", "_img_checked") and v})
    log("补全文章配图…")
    fetch.fill_images(items)
    tick("配图完成")
    prev = _previous(date)
    stats = analyze.build_stats(items, now, prev)
    insights = analyze.rule_insights(items, stats, source_stats, prev, window)

    same_day = load_report(date)
    prev_llm = (same_day or {}).get("analysis", {}).get("llm")
    llm = deepseek.enrich(items, prev_llm) if use_llm else {"status": "disabled"}
    tick(f"中文增强：{llm.get('status')}，新译 {llm.get('translated_now', 0)} 条")
    _save_cache(cache, items)

    prev_ev = None
    if same_day and same_day.get("event_index"):
        prev_ev = {"key": same_day["event_index"]["key"], "method": same_day["event_index"]["method"], "events": same_day.get("events", [])}
    events, ev_method, ev_key = events_mod.build_events(items, prev_ev, use_llm)
    ev_of = {iid: e for e in events for iid in e["item_ids"]}
    for it in items:
        e = ev_of.get(it["id"])
        if e:
            it["event_id"], it["event_sources"] = e["id"], e["source_count"]
    tick(f"事件聚合：{len(events)} 个多源事件（{ev_method}）")
    if events:
        t = events[0]
        insights.append(f"本期有 {len(events)} 个事件被多家信源同时报道，热度最高的是「{t['title']}」（{t['source_count']} 家信源，{t['item_count']} 篇）。")

    try:
        gh = github.build(cache, use_llm, date)
    except Exception as exc:  # noqa: BLE001  GitHub 部分失败不影响新闻日报
        gh = {"status": "error", "errors": [f"{type(exc).__name__}: {exc}"[:160]], "repos": []}
    CACHE.write_text(json.dumps(dict(list(cache.items())[-2500:]), ensure_ascii=False), "utf-8")
    tick(f"GitHub 技术池：{len(gh.get('repos', []))} 个项目（{gh.get('status')}）")

    run = deepseek.usage_snapshot()
    base = (same_day or {}).get("llm_usage") or {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "runs": 0}
    usage = {k: base.get(k, 0) + run[k] for k in ("calls", "prompt_tokens", "completion_tokens")}
    usage["runs"] = base.get("runs", 0) + 1
    usage["last_run"] = run
    pr = config.LLM_PRICE
    if pr.get("input") is not None and pr.get("output") is not None:
        usage["cost_yuan"] = round((usage["prompt_tokens"] * pr["input"] + usage["completion_tokens"] * pr["output"]) / 1e6, 4)
        usage["last_run"]["cost_yuan"] = round((run["prompt_tokens"] * pr["input"] + run["completion_tokens"] * pr["output"]) / 1e6, 4)

    sections = []
    for cid, name, _ in config.CATEGORIES:
        ids = [i["id"] for i in items if i["category"] == cid]
        if ids:
            sections.append({"id": cid, "title": name, "count": len(ids), "item_ids": ids})

    top = items[:6]
    head = top[0] if top else None
    report = {
        "schema_version": SCHEMA_VERSION,
        "report_id": f"aidaily-{date}",
        "date": date,
        "generated_at": local_now.isoformat(timespec="seconds"),
        "timezone": config.TIMEZONE,
        "window": {"hours": window,
                   "start": (now - timedelta(hours=window)).astimezone(analyze.LOCAL_TZ).isoformat(timespec="minutes"),
                   "end": local_now.isoformat(timespec="minutes")},
        "summary": {
            "headline": (head.get("title_zh") or head["title"]) if head else "今日暂无收录",
            "headline_id": head["id"] if head else None,
            "total_items": len(items),
            "sources_total": len(source_stats),
            "sources_ok": sum(1 for s in source_stats if s["status"] == "ok"),
            "sources_contributing": sum(1 for s in source_stats if s["items_selected"]),
            "top_category": stats["by_category"][0]["name"] if items else None,
            "top_entity": stats["entities"][0]["name"] if stats["entities"] else None,
            "insights": insights,
            "top_story_ids": [i["id"] for i in top],
            "event_count": len(events),
            "events_covered": sum(e["item_count"] for e in events),
            "top_event_id": events[0]["id"] if events else None,
        },
        "analysis": {
            "method": "rule-based" + ("+deepseek" if llm.get("status") == "ok" else ""),
            **stats,
            "llm": {k: v for k, v in llm.items() if k != "translated_now"} if llm.get("status") == "ok" else {k: v for k, v in llm.items() if k in ("status", "reason", "model", "provider")},
        },
        "sections": sections,
        "events": events,
        "github": gh,
        "llm_usage": usage,
        "event_index": {"key": ev_key, "method": ev_method},
        "items": [{k: v for k, v in i.items() if not k.startswith("_")} for i in items],
        "sources": source_stats,
        "integrity": {
            "dedup_removed": dup,
            "time_filter": f"仅收录发布时间在窗口内（{window} 小时）的条目",
            "notes": [
                "每条资讯均保留原文链接、信源名称与原始发布时间，可逐条复核。",
                "统计与要点由计数规则生成；中文翻译与综述由 DeepSeek 模型仅基于条目原文生成，并标注引用条目 id。",
                "综合类信源（如 Hacker News、36氪）按 AI 关键词过滤后入选。",
                "事件由 DeepSeek 依据标题与摘要判断「是否报道同一件具体的事」归并，事件热度按不同信源的权重加总；无密钥时退回词汇重合规则。",
            ],
        },
    }
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    path = config.DATA_DIR / f"{date}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), "utf-8")
    log(f"已写入 {path}")
    return report


# ---------------- 多期合并：按日期范围查看全部内容 ----------------

def _range_dates(mode=None, start=None, end=None):
    lst = [r["date"] for r in list_reports()]          # 新 → 旧
    if not lst:
        return []
    if mode in ("7d", "30d"):
        n = int(mode[:-1])
        newest = datetime.strptime(lst[0], "%Y-%m-%d")
        start, end = (newest - timedelta(days=n - 1)).strftime("%Y-%m-%d"), lst[0]
    elif mode == "all":
        start, end = lst[-1], lst[0]
    return [d for d in lst if (not start or d >= start) and (not end or d <= end)]


def merge_range(mode=None, start=None, end=None):
    """把范围内的多期日报合成一份「看起来和单期一样」的报告：条目按编号去重、事件按标题去重、统计全部重算。"""
    dates = _range_dates(mode, start, end)
    reps = [load_report(d) for d in dates]
    reps = [r for r in reps if r]
    if not reps:
        return None
    newest, oldest = reps[0], reps[-1]
    byid = {}
    for r in reversed(reps):                            # 旧 → 新，新的覆盖旧的
        for it in r["items"]:
            byid[it["id"]] = it
    items = sorted(byid.values(), key=lambda i: i["published_at"], reverse=True)
    total = len(items) or 1
    names = {c["id"]: c["name"] for r in reps for c in r["analysis"]["by_category"]}
    cat, ent, typ, src, hours = {}, {}, {}, {}, [0] * 24
    for i in items:
        cat[i["category"]] = cat.get(i["category"], 0) + 1
        typ[i["source"]["type"]] = typ.get(i["source"]["type"], 0) + 1
        src[i["source"]["name"]] = src.get(i["source"]["name"], 0) + 1
        hours[int(i["published_at"][11:13])] += 1
        for e in i["entities"]:
            ent[e] = ent.get(e, 0) + 1
    by_category = sorted(({"id": k, "name": names.get(k, k), "count": v, "share": round(v / total, 3)} for k, v in cat.items()), key=lambda c: -c["count"])
    entities = [{"name": k, "count": v, "share": round(v / total, 3), "delta_vs_prev": None} for k, v in sorted(ent.items(), key=lambda kv: -kv[1])[:15]]
    seen, events = set(), []
    for r in reps:
        for e in r.get("events", []):
            key = e["title"].strip()
            if key not in seen and all(x in byid for x in e["item_ids"]):
                seen.add(key)
                events.append(e)
    events.sort(key=lambda e: (-e["heat"], e["first_seen"]))
    srcs = []
    for s in newest["sources"]:
        n = sum(x["items_in_window"] for r in reps for x in r["sources"] if x["name"] == s["name"])
        srcs.append(dict(s, items_selected=src.get(s["name"], 0), items_in_window=n))
    top = sorted(items, key=lambda i: -i["score"])[:6]
    label = f"{oldest['date']} 至 {newest['date']}" if len(reps) > 1 else newest["date"]
    return {
        "schema_version": newest["schema_version"], "report_id": f"aidaily-range-{oldest['date']}-{newest['date']}", "date": newest["date"],
        "generated_at": newest["generated_at"], "timezone": newest["timezone"],
        "window": {"hours": len(reps) * 24, "start": oldest["window"]["start"], "end": newest["window"]["end"]},
        "range": {"mode": mode or "custom", "from": oldest["date"], "to": newest["date"], "reports": len(reps), "label": f"{label}（共 {len(reps)} 期）",
                  "file": f"{oldest['date']}_{newest['date']}"},
        "summary": {"headline": (top[0].get("title_zh") or top[0]["title"]) if top else "暂无", "headline_id": top[0]["id"] if top else None, "total_items": len(items),
                    "sources_total": newest["summary"]["sources_total"], "sources_ok": newest["summary"]["sources_ok"], "sources_contributing": len(src),
                    "top_category": by_category[0]["name"] if by_category else None, "top_entity": entities[0]["name"] if entities else None,
                    "insights": newest["summary"]["insights"], "top_story_ids": [i["id"] for i in top], "event_count": len(events),
                    "events_covered": len({i for e in events for i in e["item_ids"]}), "top_event_id": events[0]["id"] if events else None},
        "analysis": {"method": "merged", "by_category": by_category, "by_source": [{"name": k, "count": v} for k, v in sorted(src.items(), key=lambda kv: -kv[1])],
                     "by_source_type": typ, "entities": entities, "hourly_distribution": hours, "llm": newest["analysis"]["llm"]},
        "sections": [], "events": events, "github": newest.get("github") or {}, "llm_usage": newest.get("llm_usage"), "items": items, "sources": srcs,
        "integrity": {"dedup_removed": sum(r["integrity"]["dedup_removed"] for r in reps), "time_filter": f"合并 {len(reps)} 期日报（{label}），条目按编号去重",
                      "notes": newest["integrity"]["notes"]},
    }
