"""GitHub 技术池：趋势榜（今日 / 本周）+ 近 7 天新建且增长最快的项目，并给出变现思路（推测）。

数据来源都是公开的：
  1. github.com/trending 的今日、本周榜单（官方没有 API，解析页面）
  2. GitHub Search API：近 7 天新建、星数最高的仓库（无需密钥，限流 10 次/分钟）
  3. GitHub Repos API：补充许可证、话题、创建时间（结果长期缓存，避免触发 60 次/小时的限流）
许可证、星数、语言等都是事实字段；「变现思路」是模型依据这些字段做的推测，页面上会明确标注。
"""
import hashlib
import json
import re
import subprocess
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from . import config, fetch, llm, net

PERMISSIVE = {"MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause", "ISC", "MPL-2.0", "Unlicense", "0BSD", "CC0-1.0", "Zlib", "BSL-1.0"}
COPYLEFT = {"GPL-2.0", "GPL-3.0", "AGPL-3.0", "LGPL-2.1", "LGPL-3.0", "GPL-2.0-only", "GPL-3.0-only", "AGPL-3.0-only"}
AI_WORDS = ["ai", "llm", "gpt", "agent", "agents", "claude", "gemini", "openai", "anthropic", "deepseek", "rag", "mcp", "diffusion",
            "transformer", "neural", "machine-learning", "deep-learning", "copilot", "chatbot", "embedding", "inference", "prompt", "model context protocol"]
NSFW = re.compile(r"hentai|porn|nsfw|xxx|erotic|成人|色情|18\+|r18", re.I)
KINDS = ["AI 智能体", "开发者工具", "模型与推理", "数据与基础设施", "应用产品", "学习资源", "其他"]


def _num(text):
    m = re.search(r"[\d,]+", text or "")
    return int(m.group(0).replace(",", "")) if m else 0


def parse_trending(html_text, period):
    out = []
    for art in re.findall(r'<article class="Box-row".*?</article>', html_text, re.S):
        h2 = re.search(r"<h2.*?</h2>", art, re.S)
        m = re.search(r'href="/([^"/\s]+/[^"/\s]+)"', h2.group(0)) if h2 else None
        if not m:
            continue
        desc = re.search(r'<p class="col-9[^>]*>(.*?)</p>', art, re.S)
        lang = re.search(r'itemprop="programmingLanguage">([^<]*)<', art)
        stars = re.search(r'href="/[^"]+/stargazers"[^>]*>(.*?)</a>', art, re.S)
        forks = re.search(r'href="/[^"]+/forks"[^>]*>(.*?)</a>', art, re.S)
        gained = re.search(r"([\d,]+)\s+stars?\s+(?:today|this week|this month)", re.sub(r"\s+", " ", art))
        out.append({"full_name": m.group(1), "description": fetch.clean_text(desc.group(1)) if desc else "",
                    "language": lang.group(1).strip() if lang else None,
                    "stars": _num(fetch.clean_text(stars.group(1))) if stars else 0,
                    "forks": _num(fetch.clean_text(forks.group(1))) if forks else 0,
                    "gained": int(gained.group(1).replace(",", "")) if gained else 0, "period": period})
    return out


def fetch_trending(since):
    html_text = fetch._download(f"https://github.com/trending?since={since}").decode("utf-8", "replace")
    return parse_trending(html_text, {"daily": "今日", "weekly": "本周"}[since])


def _api(url):
    """先用 urllib；系统 Python 的 TLS 握手失败时退回 curl。"""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": config.USER_AGENT, "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(req, timeout=15, context=fetch._ssl_ctx()) as resp:
            return json.loads(resp.read())
    except Exception:  # noqa: BLE001
        out = subprocess.run(["curl", "-sSfL", "--max-time", "20", "-A", config.USER_AGENT, "-H", "Accept: application/vnd.github+json", url],
                             capture_output=True, timeout=30)
        if out.returncode != 0:
            raise RuntimeError(out.stderr.decode("utf-8", "replace").strip()[:140] or "curl failed")
        return json.loads(out.stdout)


def fetch_new(days=7, n=15):
    since = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
    data = _api(f"https://api.github.com/search/repositories?q=created:%3E{since}+stars:%3E80&sort=stars&order=desc&per_page={n}")
    out = []
    for r in data.get("items", []):
        out.append({"full_name": r["full_name"], "description": r.get("description") or "", "language": r.get("language"),
                    "stars": r["stargazers_count"], "forks": r["forks_count"], "gained": r["stargazers_count"], "period": "新建",
                    "topics": r.get("topics", []), "license": (r.get("license") or {}).get("spdx_id"),
                    "created_at": r["created_at"][:10], "homepage": r.get("homepage") or ""})
    return out


def fetch_show_hn(days=7, n=8, min_points=30):
    """Hacker News 的 Show HN：近 7 天、得分不低于 30、链接指向 GitHub 仓库的新作品。
    星数、语言、许可证等事实一律取自 GitHub 接口；接口限流或读取失败的项目直接略过。"""
    import time as _t
    from urllib.parse import quote as _q
    now = int(_t.time())
    d = _api(f"https://hn.algolia.com/api/v1/search?tags=show_hn&hitsPerPage=60&numericFilters={_q(f'created_at_i>{now - days * 86400},points>={min_points}')}")
    out, seen = [], set()
    for h in sorted(d.get("hits", []), key=lambda x: -(x.get("points") or 0)):
        m = re.match(r"https?://github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?/?$", h.get("url") or "")
        if not m or len(out) >= n:
            continue
        full = f"{m.group(1)}/{m.group(2)}"
        if full.lower() in seen:
            continue
        seen.add(full.lower())
        try:
            r = _api(f"https://api.github.com/repos/{full}")
        except Exception:  # noqa: BLE001
            continue
        out.append({"full_name": r["full_name"], "description": r.get("description") or "", "language": r.get("language"),
                    "stars": r["stargazers_count"], "forks": r["forks_count"], "gained": 0, "period": "Show HN",
                    "topics": r.get("topics", []), "license": (r.get("license") or {}).get("spdx_id"),
                    "created_at": r["created_at"][:10], "pushed_at": r["pushed_at"][:10], "homepage": r.get("homepage") or "",
                    "hn_points": h.get("points") or 0, "hn_url": f"https://news.ycombinator.com/item?id={h['objectID']}"})
    return out


def enrich_one(full_name):
    r = _api(f"https://api.github.com/repos/{full_name}")
    return {"topics": r.get("topics", []), "license": (r.get("license") or {}).get("spdx_id"), "created_at": r["created_at"][:10],
            "pushed_at": r["pushed_at"][:10], "homepage": r.get("homepage") or ""}


def license_info(spdx, checked=True):
    if not checked:
        return {"code": "unknown", "label": "许可待核实", "note": "未能读取许可证信息，请打开仓库自行确认。"}
    if not spdx or spdx == "NOASSERTION":
        return {"code": "none", "label": "未声明许可", "note": "未声明许可证时默认保留所有权利，商用前需联系作者确认。"}
    if spdx in PERMISSIVE:
        return {"code": "permissive", "label": f"{spdx} · 宽松", "note": "宽松许可，通常可商用，需保留版权声明。"}
    if spdx in COPYLEFT:
        return {"code": "copyleft", "label": f"{spdx} · 传染性", "note": "强/弱 Copyleft 许可，闭源商用或做 SaaS 前需核对义务。"}
    return {"code": "other", "label": spdx, "note": "非常见许可，商用前请阅读条款。"}


def is_ai(repo):
    text = " " + (repo["full_name"] + " " + repo["description"] + " " + " ".join(repo.get("topics", []))).lower() + " "
    return any(re.search(rf"(?<![a-z0-9]){re.escape(w)}(?![a-z0-9])", text) for w in AI_WORDS)


def analyse(repos, key=None):
    """项目的中文说明、类别与变现思路，交给智能体引擎的「项目分析」任务。"""
    from . import ai_tasks
    return ai_tasks.analyse_repos(repos)


def build(cache, use_llm=True, date=None, log=print):
    pool, errors = {}, []
    if not net.is_online():
        return {"status": "offline", "errors": ["当前离线，沿用上一次的技术池"], "repos": []}
    for label, fn in (("今日趋势", lambda: fetch_trending("daily")), ("本周趋势", lambda: fetch_trending("weekly")), ("新项目", fetch_new), ("Show HN", fetch_show_hn)):
        try:
            rows = fn()
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{label}：{type(exc).__name__}: {exc}"[:160])
            continue
        for r in rows:
            cur = pool.setdefault(r["full_name"], dict(r, tags=[], gained_today=0, gained_week=0))
            if label not in cur["tags"]:
                cur["tags"].append(label)
            if r["period"] == "今日":
                cur["gained_today"] = r["gained"]
            elif r["period"] == "本周":
                cur["gained_week"] = r["gained"]
            for k in ("topics", "license", "created_at", "homepage", "hn_points", "hn_url"):
                if r.get(k) and not cur.get(k):
                    cur[k] = r[k]
            cur["stars"] = max(cur["stars"], r["stars"])
            cur["forks"] = max(cur["forks"], r.get("forks", 0))
            cur["description"] = cur["description"] or r["description"]
    repos = [r for r in pool.values() if not NSFW.search(r["full_name"] + " " + r["description"] + " " + " ".join(r.get("topics", [])))]
    if not repos:
        return {"status": "error", "errors": errors, "repos": []}

    # 补充许可证 / 话题 / 创建时间（只查缓存里没有的，且最多 30 个）
    need = [r for r in repos if "license" not in r and f"gh:{r['full_name']}" not in cache][:45]
    def enrich(r):
        try:
            return r["full_name"], enrich_one(r["full_name"])
        except Exception:  # noqa: BLE001
            return r["full_name"], None
    with ThreadPoolExecutor(max_workers=6) as ex:
        for name, info in ex.map(enrich, need):
            if info:
                cache[f"gh:{name}"] = {"meta": info}
    for r in repos:
        meta = (cache.get(f"gh:{r['full_name']}") or {}).get("meta")
        if meta:
            for k, v in meta.items():
                if not r.get(k):
                    r[k] = v
        r["license_checked"] = bool(meta) or r["tags"] in (["新项目"], ["Show HN"]) or "license" in r and r.get("license") is not None
        r.setdefault("topics", []); r.setdefault("license", None)

    for r in repos:
        r["id"] = "gh" + hashlib.sha1(r["full_name"].encode()).hexdigest()[:8]
        r["url"] = f"https://github.com/{r['full_name']}"
        r["owner"], r["name"] = r["full_name"].split("/", 1)
        r["license_info"] = license_info(r.get("license"), r["license_checked"])
        r["ai_related"] = is_ai(r)
    # 热度：今日增星权重最高，其次本周、新项目的总星
    for r in repos:  # 统一折算成「日均新增星数」，让今日榜、周榜、新项目可以放在一起比
        rates = [r["gained_today"]]
        if r["gained_week"]:
            rates.append(r["gained_week"] / 7)
        if "新项目" in r["tags"]:
            rates.append(r["stars"] / 7)
        if "Show HN" in r["tags"] and (r.get("created_at") or "") >= (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d"):
            rates.append(r["stars"] / 14)   # 近一个月创建的项目，按两周粗略折算；更老的项目没有「近期新增」的依据，不折算
        r["daily_rate"] = round(max(rates))
        r["score"] = r["daily_rate"]
    repos.sort(key=lambda r: -r["score"])

    key = llm.api_key() if use_llm else None
    status = "ok"
    if key:
        todo = [r for r in repos if not (cache.get(f"gh:{r['full_name']}") or {}).get("analysis")]
        if todo:
            try:
                for rid, a in analyse(todo, key).items():
                    r = next((x for x in todo if x["id"] == rid), None)
                    if r:
                        cache.setdefault(f"gh:{r['full_name']}", {})["analysis"] = {k: a.get(k) for k in ("desc_zh", "kind", "potential", "idea", "caveat")}
            except Exception as exc:  # noqa: BLE001
                status = "analysis_failed"
                errors.append(f"变现分析：{type(exc).__name__}: {exc}"[:160])
    else:
        status = "no_llm"
    for r in repos:
        a = (cache.get(f"gh:{r['full_name']}") or {}).get("analysis")
        if a:
            r["desc_zh"], r["kind"] = (a.get("desc_zh") or "").strip(), a.get("kind") if a.get("kind") in KINDS else "其他"
            r["monetization"] = {"potential": a.get("potential") if a.get("potential") in ("高", "中", "低", "不确定") else "不确定",
                                 "idea": (a.get("idea") or "").strip(), "caveat": (a.get("caveat") or "").strip()}
    tracking = track(repos, date or datetime.now(analyze_tz()).strftime("%Y-%m-%d"))
    langs = {}
    for r in repos:
        if r.get("language"):
            langs[r["language"]] = langs.get(r["language"], 0) + 1
    return {
        "tracking": tracking,
        "status": status, "fetched_at": datetime.now(analyze_tz()).isoformat(timespec="minutes"), "errors": errors,
        "streams": {t: sum(1 for r in repos if t in r["tags"]) for t in ("今日趋势", "本周趋势", "新项目", "Show HN")},
        "ai_count": sum(1 for r in repos if r["ai_related"]),
        "permissive_count": sum(1 for r in repos if r["license_info"]["code"] == "permissive"),
        "languages": [{"name": k, "count": v} for k, v in sorted(langs.items(), key=lambda kv: -kv[1])[:8]],
        "kinds": [{"name": k, "count": sum(1 for r in repos if r.get("kind") == k)} for k in KINDS if any(r.get("kind") == k for r in repos)],
        "repos": repos,
    }


def analyze_tz():
    return timezone(timedelta(hours=config.UTC_OFFSET_HOURS))


HISTORY = config.DATA_DIR.parent / "github_history.json"


def track(repos, today):
    """持续跟踪：每次生成报告都记一份当天快照（同一天重复刷新只覆盖当天），再据此算出上榜天数、连续上榜、排名变化、星数走势和是否在加速。"""
    try:
        hist = json.loads(HISTORY.read_text("utf-8"))
    except Exception:  # noqa: BLE001
        hist = {"started": today, "repos": {}}
    hist.setdefault("started", today)
    book = hist.setdefault("repos", {})
    for rank, r in enumerate(repos, 1):
        h = book.setdefault(r["full_name"], {"first_seen": today, "days": {}})
        h["days"][today] = {"stars": r["stars"], "rate": r["daily_rate"], "rank": rank, "tags": r["tags"]}
    cut = (datetime.strptime(today, "%Y-%m-%d") - timedelta(days=60)).strftime("%Y-%m-%d")
    for name in list(book):
        book[name]["days"] = {d: v for d, v in book[name]["days"].items() if d >= cut}
        if not book[name]["days"]:
            del book[name]
    HISTORY.write_text(json.dumps(hist, ensure_ascii=False), "utf-8")

    all_days = sorted({d for h in book.values() for d in h["days"]})
    t0 = datetime.strptime(today, "%Y-%m-%d")
    for r in repos:
        h = book[r["full_name"]]
        days = sorted(h["days"])
        streak = 0
        while (t0 - timedelta(days=streak)).strftime("%Y-%m-%d") in h["days"]:
            streak += 1
        prev = [d for d in days if d < today]
        prev_rates = [h["days"][d]["rate"] for d in prev][-5:]
        badges = []
        if len(all_days) > 1:  # 只有累计了至少两天的快照，这些信号才有意义
            if not prev:
                badges.append("新上榜")
            elif streak >= 2:
                badges.append(f"连续 {streak} 天")
            else:
                badges.append("回归")
            if prev_rates and r["daily_rate"] >= 200 and r["daily_rate"] >= 1.5 * (sum(prev_rates) / len(prev_rates)):
                badges.append("加速")
        last = h["days"][prev[-1]] if prev else None
        r["track"] = {
            "first_seen": h["first_seen"], "days_seen": len(days), "streak": streak, "badges": badges,
            "stars_delta": r["stars"] - h["days"][days[0]]["stars"] if len(days) > 1 else None,
            "rank_change": (last["rank"] - h["days"][today]["rank"]) if last else None,
            "series": [{"d": d, "stars": h["days"][d]["stars"], "rate": h["days"][d]["rate"]} for d in days[-14:]],
        }
    return {"started": hist["started"], "snapshot_days": len(all_days), "tracked_repos": len(book)}
