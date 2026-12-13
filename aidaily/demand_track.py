"""需求的持续跟踪：同一条需求，社区里是在升温还是降温？

分两层，先客观后主观：
  1. 传感器（不用模型）：用需求的英文检索词，在 Hacker News 上数最近 6 周每周的帖子数与评论数
     （首次运行就能还原出 6 周走势，不必干等几天），并取最近的高分帖子与 GitHub Issue 作为「新动态」；
  2. 判断（智能体引擎）：有新动态时，让调研智能体对照原文判断信号是变强还是变弱，给出强度调整建议
     ——只是建议，是否采纳由使用者决定；每条依据都带原文摘录并经逐字核对。
快照存放在 data/demand_history.json（数据资产，保留 120 天）。
"""
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from urllib.parse import quote

from . import config, demands, net, research

HIST = config.DATA_DIR.parent / "demand_history.json"
_lock = threading.Lock()
WEEK = 7 * 86400


def _load():
    try:
        return json.loads(HIST.read_text("utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def _hits(kw, tag, lo, hi):
    d = research._get(f"https://hn.algolia.com/api/v1/search?query={quote(kw)}&tags={tag}&hitsPerPage=0&numericFilters=created_at_i%3E{lo},created_at_i%3C{hi}")
    return d.get("nbHits", 0)


def weekly_series(keywords, now):
    """最近 6 周（最老在前）每周的活跃度：帖子数 + 评论数 / 4（评论远多于帖子，按 1/4 折算）。"""
    jobs = [(kw, w) for kw in keywords for w in range(6)]

    def one(j):
        kw, w = j
        lo, hi = now - (w + 1) * WEEK, now - w * WEEK
        try:
            return w, _hits(kw, "story", lo, hi), _hits(kw, "comment", lo, hi)
        except Exception:  # noqa: BLE001
            return w, None, None
    st, cm, bad = [0] * 6, [0] * 6, 0
    with ThreadPoolExecutor(max_workers=8) as pool:
        for w, s, c in pool.map(one, jobs):
            if s is None:
                bad += 1
                continue
            st[w] += s
            cm[w] += c
    if bad == len(jobs):
        raise RuntimeError("Hacker News 检索失败")
    return [{"stories": st[w], "comments": cm[w], "activity": round(st[w] + cm[w] / 4, 1)} for w in range(5, -1, -1)]


def _relevant(post, keywords, ratio=0.6):
    blob = f"{post['title']} {post.get('text', '')}".lower()
    for kw in keywords:
        words = [w for w in kw.lower().split() if len(w) > 2]
        if words and sum(1 for w in words if w in blob) / len(words) >= ratio:
            return True
    return False


def recent_posts(keywords, now):
    """最近 7 天里最值得看的帖子（按分数），外加近 30 天 GitHub 上反应最多的 Issue。"""
    seen, out = set(), []
    for kw in keywords[:3]:
        try:
            d = research._get(f"https://hn.algolia.com/api/v1/search?query={quote(kw)}&tags=story&hitsPerPage=4&numericFilters=created_at_i%3E{now - WEEK}")
            for h in d.get("hits", []):
                url = f"https://news.ycombinator.com/item?id={h['objectID']}"
                if url not in seen and (h.get("points") or 0) >= 3:
                    seen.add(url)
                    out.append({"platform": "Hacker News", "title": h.get("title"), "url": url, "points": h.get("points"), "date": (h.get("created_at") or "")[:10],
                                "text": research._t(h.get("story_text"), 300)})
        except Exception:  # noqa: BLE001
            pass
    try:
        since = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
        d = research._get(f"https://api.github.com/search/issues?q=%22{quote(keywords[0])}%22+in:title,body+is:issue+created:%3E{since}&sort=reactions&per_page=5")
        for i in d.get("items", []):
            if i["html_url"] not in seen and ((i.get("reactions") or {}).get("total_count", 0) >= 2 or (i.get("comments") or 0) >= 3):
                seen.add(i["html_url"])
                out.append({"platform": "GitHub", "title": i["title"], "url": i["html_url"], "points": (i.get("reactions") or {}).get("total_count", 0),
                            "date": (i.get("created_at") or "")[:10], "text": research._t(i.get("body"), 300)})
    except Exception:  # noqa: BLE001
        pass
    out = [p for p in out if _relevant(p, keywords)]
    out.sort(key=lambda p: -(p["points"] or 0))
    return out[:6]


PAY_WORDS = ["pay", "paying", "paid", "subscription", "pricing", "budget", "willing to pay", "per month", "/month"]


def _plain(html):
    import html as _h
    import re
    return re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", html or ""))).strip()


def payment_signal(keywords, now):
    """「很多人在抱怨」和「有人愿意付费」要分开数（公约 4.3.1）：在近 6 周的 Hacker News 评论里，
    只数「既原样出现了这个需求的检索短语，又谈到付费 / 订阅 / 定价 / 预算」的评论，并附几条原话
    （原帖链接 + 逐字摘录，来自接口原文）。每个检索词最多看每个付费词的前 20 条，所以数字是「至少」，不是总数。"""
    lo = now - 6 * WEEK
    total, seen, found = 0, set(), []
    for kw in keywords[:3]:
        try:
            total += research._get(f"https://hn.algolia.com/api/v1/search?query={quote(kw)}&tags=comment&hitsPerPage=0&numericFilters=created_at_i%3E{lo}").get("nbHits", 0)
        except Exception:  # noqa: BLE001
            continue
        words = [w for w in kw.lower().split() if len(w) > 2]
        for w in PAY_WORDS[:5]:
            try:
                d = research._get(f"https://hn.algolia.com/api/v1/search?query={quote(chr(34) + kw + chr(34) + ' ' + w)}&tags=comment&hitsPerPage=20&numericFilters=created_at_i%3E{lo}")
            except Exception:  # noqa: BLE001
                continue
            for h in d.get("hits", []):
                url = f"https://news.ycombinator.com/item?id={h['objectID']}"
                text = _plain(h.get("comment_text"))
                low = text.lower()
                if url in seen or len(text) < 40 or kw.lower() not in low:
                    continue
                hit = [x for x in PAY_WORDS if x in low]
                if not hit:
                    continue
                seen.add(url)
                i = low.find(hit[0])
                found.append({"url": url, "date": (h.get("created_at") or "")[:10], "text": text[max(0, i - 100):i + 160], "points": h.get("points") or 0})
    found.sort(key=lambda x: x["date"], reverse=True)
    return {"mentions": len(found), "of": total, "ratio": round(len(found) / total, 3) if total else None, "samples": found[:4]}


def trend_of(series):
    """用最近一个完整周与前四周均值比较：≥1.3 升温，≤0.7 降温；前四周均值太小则信号不足。"""
    last, prev = series[-1]["activity"], [x["activity"] for x in series[-5:-1]]
    base = sum(prev) / len(prev) if prev else 0
    if base < 2:
        return "信号不足", None
    m = round(last / base, 2)
    return ("升温" if m >= 1.3 else "降温" if m <= 0.7 else "持平"), m


def track_one(d, now=None, use_llm=True, on_step=None):
    """给一条需求拍一张快照。"""
    from . import ai_tasks
    say = on_step or (lambda m: None)
    now = now or int(time.time())
    if not d.get("keywords"):
        say(f"为「{d['title'][:16]}」生成检索词")
        kws = ai_tasks.demand_keywords(d)
        d = demands.update(d["id"], dict(d, keywords=kws)) or d
    kws = d["keywords"][:3]
    say(f"数 Hacker News 近 6 周的讨论量：{' / '.join(kws)}")
    series = weekly_series(kws, now)
    say("取最近的高分帖子与 GitHub Issue")
    posts = recent_posts(kws, now)
    say("统计谈到付费、价格、订阅的评论")
    try:
        pay = payment_signal(kws, now)
    except Exception:  # noqa: BLE001
        pay = None
    today = datetime.now().strftime("%Y-%m-%d")
    with _lock:
        hist = _load()
        h = hist.setdefault(d["id"], {"snapshots": []})
        known = {p["url"] for s in h["snapshots"] if s["date"] != today for p in s.get("posts", [])}
    for p in posts:
        p["is_new"] = p["url"] not in known
    trend, momentum = trend_of(series)
    snap = {"date": today, "series": series, "trend": trend, "momentum": momentum, "posts": posts, "keywords": kws, "analysis": None, "pay": pay}
    fresh = [p for p in posts if p["is_new"]]
    if use_llm and fresh:
        say("调研智能体对照原文判断信号变化")
        try:
            snap["analysis"] = ai_tasks.demand_signal(d, fresh, snap)
        except Exception as exc:  # noqa: BLE001  判断失败不影响传感器数据
            snap["analysis"] = {"error": str(exc)[:160]}
    with _lock:
        hist = _load()
        h = hist.setdefault(d["id"], {"snapshots": []})
        h["snapshots"] = [s for s in h["snapshots"] if s["date"] != today] + [snap]
        cut = (datetime.now() - timedelta(days=120)).strftime("%Y-%m-%d")
        h["snapshots"] = [s for s in h["snapshots"] if s["date"] >= cut]
        HIST.write_text(json.dumps(hist, ensure_ascii=False), "utf-8")
    return snap


def run(ids=None, use_llm=True, on_step=None, budget=300):
    """跟踪全部（未放弃的）需求，或指定的几条。返回每条的趋势。"""
    out = []
    if not net.is_online():
        if on_step:
            on_step("当前离线，已跳过需求跟踪（保留已有数据）")
        return [{"id": d["id"], "error": "离线，已跳过"} for d in demands.load() if not ids or d["id"] in ids]
    deadline = time.monotonic() + budget
    for d in demands.load():
        if (ids and d["id"] not in ids) or d["status"] == "放弃":
            continue
        if time.monotonic() > deadline:
            out.append({"id": d["id"], "error": "本次时间用完，下次再更新"})
            continue
        try:
            s = track_one(d, use_llm=use_llm, on_step=on_step)
            out.append({"id": d["id"], "trend": s["trend"], "momentum": s["momentum"], "new": sum(1 for p in s["posts"] if p["is_new"])})
        except Exception as exc:  # noqa: BLE001
            out.append({"id": d["id"], "error": f"{type(exc).__name__}: {exc}"[:160]})
    return out


def summary_for(did):
    """给列表与详情用：最新快照、走势、历史快照数。"""
    h = _load().get(did)
    if not h or not h["snapshots"]:
        return None
    last = h["snapshots"][-1]
    return {"date": last["date"], "trend": last["trend"], "momentum": last["momentum"], "series": last["series"], "posts": last["posts"],
            "analysis": last.get("analysis"), "pay": last.get("pay"), "keywords": last.get("keywords", []), "snapshots": len(h["snapshots"]),
            "history": [{"date": s["date"], "trend": s["trend"], "activity": s["series"][-1]["activity"]} for s in h["snapshots"][-14:]]}
