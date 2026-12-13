"""智能体引擎上的任务定义与工具。业务模块通过这里的函数使用 AI，不直接碰模型接口。

任务一览：
  translate        编辑      资讯标题与摘要译成中文
  brief            分析师    当日综述与要点（审稿）
  cluster_events   分析师    把报道同一件事的条目归并成事件
  analyse_repos    分析师    技术池项目的中文说明、类别与变现思路（推测）
  draft_flow       设计师    起草生产流（可自己读 README、检索平台数据；审稿）
  review_flow      评审      评审一条已有的生产流
"""
import base64
import ipaddress
import json
import re
import socket
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

from . import config, fetch, harness, llm, research  # noqa: F401  research 导入时会注册调研工具

KINDS = ["AI 智能体", "开发者工具", "模型与推理", "数据与基础设施", "应用产品", "学习资源", "其他"]


# =============== 工具 ===============

def _text_of(html_text, limit=3500):
    t = re.sub(r"(?is)<(script|style|noscript|svg).*?</\1>", " ", html_text)
    return fetch.clean_text(t)[:limit]


@harness.tool("read_page", "读取一个公开网页的正文文字（前 3500 字），用来核对文章或项目主页上的信息。",
              {"url": {"type": "string", "description": "完整的 http(s) 链接"}}, ["url"])
def read_page(url):
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        return "只支持 http(s) 链接"
    for info in socket.getaddrinfo(u.hostname, None):  # 不允许访问内网地址
        if not ipaddress.ip_address(info[4][0]).is_global:
            return "不允许访问内网或本机地址"
    req = urllib.request.Request(url, headers={"User-Agent": config.USER_AGENT})
    with urllib.request.urlopen(req, timeout=10, context=fetch._ssl_ctx()) as resp:
        if "text" not in (resp.headers.get("Content-Type") or "text"):
            return "不是文本页面"
        raw = resp.read(400000).decode("utf-8", "replace")
    return _text_of(raw)


@harness.tool("repo_readme", "读取 GitHub 仓库 README 的开头部分，了解项目到底做什么、怎么用、怎么收费。",
              {"full_name": {"type": "string", "description": "形如 owner/repo"}}, ["full_name"])
def repo_readme(full_name):
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", full_name or ""):
        return "仓库名格式应为 owner/repo"
    from . import github
    data = github._api(f"https://api.github.com/repos/{full_name}/readme")
    text = base64.b64decode(data.get("content", "")).decode("utf-8", "replace")
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)|<img[^>]*>", "", text)  # 去掉图片
    return text[:3500]


def _latest():
    from . import report
    lst = report.list_reports()
    return report.load_report(lst[0]["date"]) if lst else None


@harness.tool("get_repo", "取得技术池里某个项目已核实的事实：许可证、星数、日均增星、语言、话题、上榜情况。",
              {"full_name": {"type": "string", "description": "形如 owner/repo"}}, ["full_name"])
def get_repo(full_name):
    r = _latest() or {}
    for x in (r.get("github") or {}).get("repos", []):
        if x["full_name"].lower() == (full_name or "").lower():
            keep = ("full_name", "description", "language", "stars", "forks", "daily_rate", "topics", "tags", "created_at", "kind")
            return {**{k: x.get(k) for k in keep}, "license": x["license_info"]["label"], "license_note": x["license_info"]["note"],
                    "track": {k: (x.get("track") or {}).get(k) for k in ("days_seen", "streak", "badges", "stars_delta")}}
    return "技术池里没有这个项目"


@harness.tool("search_platform", "在本平台最新一期里检索资讯、事件和技术池项目，找与某个主题相关的内容。",
              {"query": {"type": "string", "description": "关键词，可用空格分隔多个"}}, ["query"])
def search_platform(query):
    r = _latest() or {}
    qs = [q.lower() for q in re.split(r"[\s,，]+", query or "") if q]
    if not qs:
        return "请给出关键词"

    def score(*texts):
        blob = " ".join(t or "" for t in texts).lower()
        return sum(1 for q in qs if q in blob)
    hits = []
    for e in r.get("events", []):
        hits.append((score(e["title"], e["summary"]) + 1, {"类型": "事件", "标题": e["title"], "信源数": e["source_count"]}))
    for i in r.get("items", []):
        hits.append((score(i["title"], i.get("title_zh"), i.get("summary_zh"), i["summary"]), {"类型": "资讯", "标题": i.get("title_zh") or i["title"], "来源": i["source"]["name"], "链接": i["url"]}))
    for x in (r.get("github") or {}).get("repos", []):
        hits.append((score(x["full_name"], x["description"], x.get("desc_zh"), " ".join(x.get("topics", []))), {"类型": "项目", "名称": x["full_name"], "说明": x.get("desc_zh") or x["description"], "许可": x["license_info"]["label"], "日均增星": x["daily_rate"]}))
    hits = [h for h in hits if h[0] > 0 and not (h[1]["类型"] == "事件" and h[0] == 1)]
    hits.sort(key=lambda h: -h[0])
    return [h[1] for h in hits[:8]] or "没有找到相关内容"


@harness.tool("list_flows", "列出生产流库里已有的生产流（编号、名称、一句话），避免重复设计。", {})
def list_flows():
    from . import flows
    return [{"id": f["id"], "name": f["name"], "one_liner": f["one_liner"]} for f in flows.load()]


@harness.tool("list_demands", "列出需求库里已有的需求（编号、标题、强度），避免重复调研。", {})
def list_demands():
    from . import demands
    return [{"id": d["id"], "title": d["title"], "strength": d["strength"]} for d in demands.load()]


def constitution():
    """从《项目公约》里取生产流规范与一体化研究两章，作为设计与评审的依据。"""
    try:
        t = (config.ROOT / "项目公约.md").read_text("utf-8")
        a = re.search(r"## 三、生产流规范.*?(?=\n## 四、)", t, re.S)
        b = re.search(r"## 五、一体化研究.*?(?=\n## 六、)", t, re.S)
        return ("\n".join(x.group(0) for x in (a, b) if x))[:3600]
    except Exception:  # noqa: BLE001
        return ""


# =============== 校验器（确定性的核对，不靠模型自觉） ===============

def _ids(payload, key="items"):
    return {x["id"] for x in payload.get(key, [])}


def _v_translate(out, payload, tr=None):
    errs, notes, ids = [], [], _ids(payload)
    src = {x["id"]: (x["title"] + " " + x["summary"]) for x in payload["items"]}
    for x in out["items"]:
        if x["id"] not in ids:
            errs.append(f"id {x['id']} 不在给定条目里")
        else:
            fake = set(re.findall(r"\d+(?:\.\d+)?", x["title_zh"])) - set(re.findall(r"\d+(?:\.\d+)?", src[x["id"]]))
            if fake:
                notes.append(f"{x['id']} 的译文出现原文没有的数字 {sorted(fake)}")
    return errs, notes


def _v_brief(out, payload, tr=None):
    ids = _ids(payload)
    bad = [r for kp in out["key_points"] for r in kp["refs"] if r not in ids]
    return ([f"key_points 引用了不存在的条目 id：{bad[:3]}"] if bad else []), []


def _v_events(out, payload, tr=None):
    ids, seen, errs = _ids(payload), set(), []
    for e in out["events"]:
        for i in e["ids"]:
            if i not in ids:
                errs.append(f"事件「{e['title']}」引用了不存在的 id {i}")
            if i in seen:
                errs.append(f"id {i} 同时出现在多个事件里，每个条目最多属于一个事件")
            seen.add(i)
    return errs[:4], []


def _v_repos(out, payload, tr=None):
    ids = _ids(payload, "repos")
    bad = [r["id"] for r in out["repos"] if r["id"] not in ids]
    return ([f"出现了不在给定列表里的 id：{bad[:3]}"] if bad else []), []


def _v_flow(out, payload, tr=None):
    errs = []
    roles = {a["role"] for a in out["agents"]}
    if not any(a["review_by"] and a["review_by"] in roles for a in out["agents"]):
        errs.append("必须至少有一个角色的 review_by 写成另一个存在的角色名（验收者），否则没有质量把关环节")
    if not 1 <= out["productization"]["difficulty"] <= 5:
        errs.append("productization.difficulty 必须是 1 到 5 的整数")
    for a in out["agents"]:
        if not a["fallback"].strip():
            errs.append(f"角色「{a['role']}」没有写失败时的兜底做法")
            break
    return errs[:4], []


def _v_research(out, payload, tr=None):
    tr = tr or {}
    seen = {u.rstrip("/.,") for u in tr.get("_seen", set())}
    corpus, errs = tr.get("_corpus", ""), []
    for d in out["demands"]:
        for src in d["sources"]:
            if src["url"].rstrip("/.,") not in seen:
                errs.append(f"来源链接 {src['url'][:70]} 不是你用工具实际读到的链接，不得编造或改写链接")
                continue
            q = src["quote"].strip()
            ok = bool(q) and harness.norm_text(q) in corpus
            if q and not ok:
                errs.append(f"「{d['title'][:18]}」的摘录不是工具返回内容里的原文：「{q[:30]}…」。quote 必须从工具返回的内容里逐字复制，不能改写、翻译或拼接；拿不准就留空")
            if src.get("tier") in ("已付费", "已成交") and not ok:
                errs.append(f"「{d['title'][:18]}」有来源标了「{src['tier']}」，但没有逐字摘录能撑住；补上原文摘录，或把档位降为「凑合」或「抱怨」")
        pa = (d.get("paid_alternatives") or "").strip()
        if pa and not any(s["quote"].strip() and harness.norm_text(s["quote"]) in corpus for s in d["sources"]):
            errs.append(f"「{d['title'][:18]}」写了付费替代品与价格，但没有逐字摘录能撑住；补上原文摘录，或把 paid_alternatives 留空")
    return errs[:5], []


def _v_clues(out, payload, tr=None):
    """线索整理：来源链接只能是使用者给的（没有就留空），摘录必须逐字出现在线索原文里。"""
    given = {c["url"].rstrip("/.,") for c in payload["clues"] if c["url"]}
    corpus, errs = harness.norm_text(" ".join(c["text"] for c in payload["clues"])), []
    for d in out["demands"]:
        verified = 0
        for src in d["sources"]:
            u = src["url"].strip().rstrip("/.,")
            if u and u not in given:
                errs.append(f"来源链接 {src['url'][:60]} 不是线索里给的链接，请清空 url（不要编造）")
            q = src["quote"].strip()
            if q:
                if harness.norm_text(q) in corpus:
                    verified += 1
                else:
                    errs.append(f"「{d['title'][:18]}」的摘录不是线索原文：「{q[:30]}…」，必须逐字复制，拿不准就留空")
    return errs[:5], []


# =============== 任务 ===============

TRANSLATE = {
    "name": "translate", "agent": "editor", "max_tokens": 4000,
    "system": "任务：把给定的新闻条目翻译并概括成中文。只能依据条目原文，不得添加原文没有的事实、数字或判断。"
              "输出 JSON：{\"items\":[{\"id\":原样返回,\"title_zh\":\"准确自然的中文标题，不超过 40 字\",\"summary_zh\":\"一到两句中文摘要，不超过 90 字；原文信息很少时只写能确定的内容\"}]}。",
    "schema": {"items": ("list", {"id": "str", "title_zh": "str", "summary_zh": "txt"}, 1)},
    "validators": [_v_translate],
}

BRIEF = {
    "name": "brief", "agent": "analyst", "max_tokens": 3000, "critic": True,
    "system": "任务：为今天的 AI 资讯写当日综述。输出 JSON：{\"overview\":\"150 字以内的当日综述\",\"key_points\":[{\"text\":\"一条有信息量的要点，40–80 字\",\"refs\":[\"所依据条目的 id\"]}],"
              "\"outlook\":\"100 字以内、明确是观察而非事实的趋势判断\"}。key_points 给 4 到 6 条，每条的 refs 至少一个且必须来自输入。",
    "schema": {"overview": "str", "key_points": ("list", {"text": "str", "refs": ("list", "str", 1)}, 3, 8), "outlook": "str"},
    "validators": [_v_brief],
}

EVENTS = {
    "name": "cluster_events", "agent": "analyst", "max_tokens": 3000,
    "system": "任务：把「报道同一件具体事情」的条目归为一个事件。只有当多篇条目明确在说同一次发布、同一笔融资、同一起事件或同一项研究时才归并；"
              "仅仅是同一家公司、同一个大话题不算。每个条目最多出现在一个事件里；只返回包含 2 篇及以上条目的事件。"
              "输出 JSON：{\"events\":[{\"title\":\"中文事件标题，不超过 30 字\",\"summary\":\"一到两句中文概括，只依据所给条目，不超过 90 字\",\"ids\":[\"条目 id\"]}]}；没有可归并的就返回 {\"events\":[]}。",
    "schema": {"events": ("list", {"title": "str", "summary": "txt", "ids": ("list", "str", 2)})},
    "validators": [_v_events],
}

REPOS = {
    "name": "analyse_repos", "agent": "analyst", "max_tokens": 3500,
    "system": "任务：分析 GitHub 项目的用途与商业化可能。只能依据给出的仓库信息（名称、描述、语言、话题、许可证、星数）判断，不得编造功能、用户数或收入。"
              "对每个仓库输出 JSON：{\"repos\":[{\"id\":原样返回,\"desc_zh\":\"一句中文说明它是什么、解决什么问题，不超过 50 字\","
              "\"kind\":\"从[" + ",".join(KINDS) + "]中选一个\",\"potential\":\"高|中|低|不确定\","
              "\"idea\":\"一句话说明可能的变现路径（托管云服务、企业版与支持、插件或模板市场、API 计费、基于它做垂直行业产品、培训咨询等），不超过 60 字\","
              "\"caveat\":\"一句话风险或前提（许可限制、同类竞品多、依赖第三方接口、项目太新等），不超过 40 字\"}]}。"
              "这是推测而非事实：信息不足、纯学习资料或清单类项目 potential 给「低」或「不确定」，不要夸大。",
    "schema": {"repos": ("list", {"id": "str", "desc_zh": "str", "kind": ("enum", KINDS), "potential": ("enum", ["高", "中", "低", "不确定"]), "idea": "str", "caveat": "txt"}, 1)},
    "validators": [_v_repos],
}

FLOW_SCHEMA_TEXT = (
    "{\"name\":\"\",\"one_liner\":\"\",\"input\":{\"data\":\"\",\"quality\":\"\"},\"output\":{\"format\":\"\",\"acceptance\":\"\"},"
    "\"agents\":[{\"role\":\"\",\"kind\":\"模型|程序|人工\",\"model\":\"具体模型或工具名\",\"job\":\"\",\"handoff\":\"交给下一个角色的交接物\",\"review_by\":\"验收它的角色名，可空\",\"fallback\":\"失败时怎么办\"}],"
    "\"cost\":{\"per_run\":数字（元）,\"runs_per_month\":数字,\"assumption\":\"\"},"
    "\"monetization\":{\"payer\":\"\",\"model\":\"\",\"price_per_month\":数字或null,\"price_note\":\"\",\"alternatives\":\"\"},"
    "\"value\":{\"monthly\":数字（元）或null,\"method\":\"\"},\"productization\":{\"difficulty\":1到5的整数,\"blockers\":[\"\"]},"
    "\"delivery\":\"\",\"efficiency\":{\"end_to_end\":\"\",\"human_touch\":\"\",\"first_pass_rate\":\"\"}}"
)
FLOW_DRAFT = {
    "name": "draft_flow", "agent": "designer", "max_tokens": 3800, "critic": True, "max_steps": 4,
    "tools": ["repo_readme", "get_repo", "search_platform", "list_flows", "read_page"], "context": constitution,
    "system": "任务：根据用户给出的线索（一个开源项目的信息，或一句想法）起草一条「生产流」初稿。动手设计前，请先用工具核实：线索涉及开源项目时先读它的 README 和已核实的事实，"
              "再检索平台里相关的资讯与项目，并看看生产流库里有没有重复的设计。不得编造真实客户、收入、用户数；所有金额与耗时都是估算，必须在 assumption / method 里写明假设。"
              "智能体 3 到 5 个，按先后顺序排列，至少安排一个负责统筹与验收的角色，被验收的角色在 review_by 里写出验收者的角色名，每个角色都要写 fallback。"
              "输出 JSON，字段如下：" + FLOW_SCHEMA_TEXT,
    "prompt": lambda p: p["clue"],
    "schema": {"name": "str", "one_liner": "str", "input": {"data": "str", "quality": "txt"}, "output": {"format": "str", "acceptance": "str"},
               "agents": ("list", {"role": "str", "kind": ("enum", ["模型", "程序", "人工"]), "model": "str", "job": "str", "handoff": "txt", "review_by": "txt", "fallback": "txt"}, 2, 6),
               "cost": {"per_run": "num?", "runs_per_month": "num?", "assumption": "str"},
               "monetization": {"payer": "str", "model": "str", "price_per_month?": "num?", "price_note?": "txt", "alternatives?": "txt"},
               "value": {"monthly": "num?", "method": "str"}, "productization": {"difficulty": "num", "blockers": ("list", "str", 1)},
               "delivery": "str", "efficiency?": "any"},
    "validators": [_v_flow],
}

FLOW_REVIEW = {
    "name": "review_flow", "agent": "reviewer", "max_tokens": 2500, "tools": ["get_repo", "search_platform", "repo_readme"], "context": constitution, "max_steps": 3,
    "system": "任务：评审一条生产流。对照《项目公约》的字段要求与置信度规则，检查：编排是否合理（确定性环节是否用了程序、是否有验收与兜底）、成本与价值的假设是否站得住、"
              "变现逻辑与付费主体是否具体、依赖的开源项目许可证是否允许这样用（可用工具核实）、证据是否支撑它声称的置信度。"
              "输出 JSON：{\"verdict\":\"可推进|需补强|不建议\",\"summary\":\"两句话总评\",\"strengths\":[\"优点\"],\"risks\":[\"风险，要具体\"],\"suggestions\":[\"可执行的改进建议\"],\"questions\":[\"还需要向现实世界验证的问题\"]}。"
              "每个列表 2 到 5 条，不要客套话；这是模型意见，不是事实。",
    "prompt": lambda p: json.dumps(p["flow"], ensure_ascii=False),
    "schema": {"verdict": ("enum", ["可推进", "需补强", "不建议"]), "summary": "str", "strengths": ("list", "str", 1, 6), "risks": ("list", "str", 1, 6),
               "suggestions": ("list", "str", 1, 6), "questions": ("list", "str", 0, 6)},
}


RESEARCH = {
    "name": "research_demands", "agent": "researcher", "max_tokens": 5000, "max_steps": 12,
    "tools": ["hn_search", "hn_thread", "github_issues", "se_search", "v2ex_topics", "v2ex_thread", "mastodon_tag", "devto_articles", "devto_comments", "producthunt_launches", "read_page", "search_platform", "list_demands"],
    "system": "任务：围绕给定主题，到真实的社区里看帖子，挖掘市场需求——大家遇到了什么问题、现在怎么解决、哪里不满意、有没有人愿意为此付费。\n"
              "做法：\n"
              "1. 先用 3 到 6 次搜索，从不同角度查看 Hacker News 的帖子与评论（含 Ask HN 求助帖）、GitHub Issues、Stack Exchange、V2EX、Mastodon 话题标签、DEV 文章评论；需要判断「是不是已经有人做了」时用 producthunt_launches 看新品；关键词中英文都可以用，"
              "多找抱怨、求助、「有没有工具能…」「我愿意付费」「现在只能手动…」「I wish」「alternative to」这类句子；\n"
              "2. 对最有价值的 2 到 4 个帖子，用 hn_thread / v2ex_thread 读完整讨论，弄清具体场景与现有解决办法；\n"
              "3. 归纳出 2 到 5 条需求。每条需求必须有 1 到 4 个真实来源，链接必须是你用工具实际读到的链接；每条至少一个来源要附 quote——"
              "从工具返回的内容里逐字复制的原文片段（不超过 80 字，不得改写、翻译或拼接，拿不准就留空）；\n"
              "4. 先找「钱在哪」：对每条需求，优先查有没有人已经在为它花钱——付费竞品或服务的定价页、淘宝闲鱼与接单平台上的代做服务和标价、卖模板的店、竞品的差评区（它们缺什么）。"
              "名称与价格只写来源原文里有的，写进 paid_alternatives，并让一条 quote 逐字复制自对应原文；查不到就留空，不要凭印象写价格；\n"
              "5. 每个来源都要标证据档位 tier：抱怨＝只是在说麻烦；凑合＝说了自己用什么土办法或工具拼着解决；已付费＝原文里出现付费竞品、定价或有人说正在花钱（只说「我愿意付」是意愿不是付费，算凑合）；已成交＝有人说自己付了钱、收到了钱或下了单。"
              "档位越高，quote 越必须是逐字原文——标「已付费」或「已成交」的来源没有逐字摘录会被退回；\n"
              "strength 由系统按最高档位自动核定（已成交或两个以上已付费来源为强，一个已付费或有凑合为中，只有抱怨为弱），你照实标档位即可，不要拔高；\n"
              "6. ai_approach 写「技术或智能体怎么满足它」的思路，这是你的推测，要具体到做什么、用哪类模型或工具；\n"
              "7. 不要重复 existing 里已有的需求；不要把广告、纯新闻当需求；搜不到真实证据时宁可少给，也不要编造。\n"
              "输出 JSON：{\"summary\":\"调研概述，说清看了哪些地方、总体发现，不超过 140 字\",\"demands\":[{\"title\":\"一句话需求，不超过 30 字\",\"who\":\"谁、在什么场景\","
              "\"problem\":\"遇到了什么问题\",\"how_solved_today\":\"现在怎么解决，哪里不满意\",\"payer\":\"谁会付钱，不清楚写空\",\"willingness\":\"付费意愿证据，没有就写「无」\","
              "\"scale\":\"规模或出现频次的线索\",\"gap\":\"现有方案的缺口\",\"ai_approach\":\"\",\"paid_alternatives\":\"现有付费替代品与价格（原文里有才写）\",\"strength\":\"强|中|弱\","
              "\"sources\":[{\"title\":\"帖子标题\",\"url\":\"\",\"platform\":\"Hacker News|GitHub|Stack Exchange|V2EX|Mastodon|DEV|Product Hunt\",\"tier\":\"抱怨|凑合|已付费|已成交\",\"quote\":\"逐字摘录或留空\"}],\"tags\":[\"\"]}]}",
    "prompt": lambda p: json.dumps(p, ensure_ascii=False),
    "schema": {"summary": "str", "demands": ("list", {
        "title": "str", "who": "str", "problem": "str", "how_solved_today": "str", "payer": "txt", "willingness": "txt", "scale": "txt", "gap": "str",
        "ai_approach": "str", "paid_alternatives": "txt", "strength": ("enum", ["强", "中", "弱"]),
        "sources": ("list", {"title": "str", "url": "str", "platform": "str", "tier": ("enum", ["抱怨", "凑合", "已付费", "已成交"]), "quote": "txt"}, 1, 5), "tags?": ("list", "str", 0, 6), "keywords?": ("list", "str", 0, 4)}, 1, 6)},
    "validators": [_v_research],
}

def _v_plays(out, payload, tr=None):
    """玩法调研：来源链接必须是工具读到的、摘录必须逐字出现；写了价格或收入就必须有已核对的摘录撑着。"""
    tr = tr or {}
    errs, _ = _v_research({"demands": [{"title": p["name"], "sources": p["sources"], "strength": "弱", "willingness": ""} for p in out["plays"]]}, payload, tr)
    corpus = tr.get("_corpus", "")
    for p in out["plays"]:
        if p["price_seen"].strip() and not any(s["quote"].strip() and harness.norm_text(s["quote"]) in corpus for s in p["sources"]):
            errs.append(f"「{p['name'][:16]}」写了价格或收入线索，但没有一条逐字摘录能撑住；请补上原文摘录，或把 price_seen 留空")
    return errs[:5], []


PLAYS = dict(RESEARCH)
PLAYS.update({
    "name": "research_plays", "max_tokens": 5200, "max_steps": 12, "validators": [_v_plays],
    "system": "任务：围绕给定主题，到真实的社区里找「别人已经在做、并且有人付钱」的 AI 生产流玩法——用智能体或模型批量产出某种东西，再卖给明确的付费方。\n"
              "做法：\n"
              "1. 用 3 到 6 次搜索，找 Show HN、Product Hunt 新品、DEV 文章、Mastodon 话题、GitHub 项目里「我做了一个……，每月收入/定价……」「我们用 AI 自动化了……」这类帖子；\n"
              "2. 读完整讨论或页面，弄清：产出什么、给谁、怎么收费、AI 在哪一步、人在哪一步；\n"
              "3. 归纳出 2 到 4 个玩法。每个玩法必须有 1 到 4 个真实来源，链接必须是你用工具实际读到的；价格、收入、用户数这类说法只有在来源里有原文时才能写进 price_seen，并且至少一条 quote 要逐字复制自工具返回内容（不超过 80 字，不得改写、翻译或拼接）；拿不准就把 price_seen 留空；\n"
              "4. steal 写「我们能借鉴什么」：哪一环可以搬到我们的生产流里，哪一环不能（比如依赖作者的个人流量）；\n"
              "5. 不要把广告、融资新闻当玩法；宁可少给，也不要编造价格或收入。\n"
              "输出 JSON：{\"summary\":\"调研概述，不超过 140 字\",\"plays\":[{\"name\":\"玩法名，不超过 24 字\",\"one_liner\":\"一句话：产出什么、卖给谁\",\"how_it_works\":\"怎么运转，分步写\","
              "\"who_pays\":\"谁付钱\",\"price_seen\":\"来源里出现的价格或收入线索，没有就留空\",\"ai_role\":\"AI 负责的环节\",\"human_role\":\"人负责的环节\",\"risk\":\"这个玩法的风险或不可复制处\",\"steal\":\"我们能借鉴什么\","
              "\"sources\":[{\"title\":\"帖子标题\",\"url\":\"\",\"platform\":\"Hacker News|GitHub|DEV|Mastodon|Product Hunt|V2EX\",\"quote\":\"逐字摘录或留空\"}]}]}",
    "schema": {"summary": "str", "plays": ("list", {
        "name": "str", "one_liner": "str", "how_it_works": "str", "who_pays": "str", "price_seen": "txt", "ai_role": "str", "human_role": "txt", "risk": "txt", "steal": "str",
        "sources": ("list", {"title": "str", "url": "str", "platform": "str", "quote": "txt"}, 1, 5)}, 1, 5)},
})


def research_plays(topic, existing, on_step=None):
    out, tr = harness.run(PLAYS, {"topic": topic, "existing": existing}, on_step)
    corpus = tr.get("_corpus", "")
    for p in out["plays"]:
        for src in p["sources"]:
            src["verified"] = bool(src["quote"].strip()) and harness.norm_text(src["quote"]) in corpus
    return out, {"tools": [c["name"] for c in tr["tool_calls"]], "repairs": max(0, tr["attempts"] - 1), "tokens": tr["tokens"], "ms": tr["ms"]}


FLOW_FROM_DEMAND = dict(FLOW_DRAFT)
FLOW_FROM_DEMAND.update({
    "name": "flow_from_demand", "max_tokens": 4500, "max_steps": 6,
    "tools": ["search_platform", "get_repo", "repo_readme", "list_flows", "read_page"],
    "system": "任务：根据一条已调研的市场需求，设计能满足它的生产流。思路固定三步：\n"
              "① 读懂市场要什么：谁、什么问题、现在怎么解决、付费主体与证据；\n"
              "② 盘点我们有什么：用工具在平台里找可用的技术、方法、模型（技术池项目要读 README、核对许可证与已核实事实；也检索最新资讯里的模型与方法），不要凭空假设技术存在；\n"
              "③ 判断我们实际能做什么：能满足需求的哪一部分、缺口是什么、最小验证方案是什么。\n"
              "生产流本身的要求同样适用：3 到 5 个智能体，确定性环节用程序，不同角色选最擅长的不同模型或工具，必须有验收者，每个角色写兜底。\n"
              "输出 JSON：先是生产流的全部字段 " + FLOW_SCHEMA_TEXT + "，再增加一个 fit 字段：{\"coverage\":\"全部满足|部分满足|难以满足\","
              "\"tech_choices\":[{\"name\":\"选用的技术、模型或项目名\",\"why\":\"为什么选它，依据是什么\"}],\"gaps\":[\"仍然满足不了的部分或缺口\"],\"mvp\":\"最小验证方案：怎么用最小成本验证有人愿意为此付费，以及什么结果说明该放弃\"}。",
    "prompt": lambda p: p["clue"],
    "schema": dict(FLOW_DRAFT["schema"], fit={"coverage": ("enum", ["全部满足", "部分满足", "难以满足"]), "tech_choices": ("list", {"name": "str", "why": "str"}, 1, 6), "gaps": ("list", "str", 0, 6), "mvp": "str"}),
})


def _v_keywords(out, payload, tr=None):
    bad = [k for k in out["keywords"] if not 2 <= len(k.strip()) <= 60]
    return ([f"检索词长度应在 2–60 个字符：{bad[:2]}"] if bad else []), []


def _v_signal(out, payload, tr=None):
    errs, urls = [], {p["url"] for p in payload["posts"]}
    corpus = harness.norm_text(" ".join(f"{p['title']} {p['text']}" for p in payload["posts"]))
    for e in out["evidence"]:
        if e["url"] not in urls:
            errs.append(f"evidence 的链接 {e['url'][:60]} 不在给定的新动态里")
        elif e["quote"].strip() and harness.norm_text(e["quote"]) not in corpus:
            errs.append(f"摘录「{e['quote'][:30]}…」不是给定帖子里的原文，必须逐字复制，拿不准就留空")
    return errs[:4], []


KEYWORDS = {
    "name": "demand_keywords", "agent": "researcher", "max_tokens": 400,
    "system": "任务：为一条市场需求写 3 个英文检索词，用来在 Hacker News 与 GitHub 上持续观察这个需求被讨论的热度。"
              "检索词要具体、简短（2 到 5 个英文单词），覆盖这个问题的不同说法，不要太泛（如 AI、tool），也不要整句话。"
              "输出 JSON：{\"keywords\":[\"...\",\"...\",\"...\"]}。",
    "schema": {"keywords": ("list", "str", 2, 4)}, "validators": [_v_keywords],
}

SIGNAL = {
    "name": "demand_signal", "agent": "researcher", "max_tokens": 1500,
    "system": "任务：一条需求被持续跟踪，下面是最近出现的新帖子。请对照原文判断：这些新动态让这条需求的信号变强了、变弱了，还是没有实质变化？"
              "只依据给出的帖子与需求描述，不得引入其他事实。区分「很多人在抱怨」和「有人愿意付费」：只有帖子里出现付费意愿或收费替代品，才能建议上调为强。"
              "输出 JSON：{\"summary\":\"两句话说明新动态说明了什么，不超过 120 字\",\"suggest_strength\":\"强|中|弱|保持\","
              "\"reason\":\"为什么这样建议，没有充分依据就选保持\",\"evidence\":[{\"url\":\"取自给定帖子\",\"quote\":\"逐字摘录原文片段，不超过 80 字，拿不准就留空\"}]}。evidence 最多 3 条。",
    "schema": {"summary": "str", "suggest_strength": ("enum", ["强", "中", "弱", "保持"]), "reason": "str",
               "evidence": ("list", {"url": "str", "quote": "txt"}, 0, 3)},
    "validators": [_v_signal],
}


# =============== 业务入口 ===============

def _summarize(traces):
    return {"critic_changes": sum(len((t.get("critic") or {}).get("changes", [])) for t in traces), "repairs": sum(max(0, t["attempts"] - 1) for t in traces)}


def daily_enrich(items, prev_llm=None, max_items=40, chunk=10):
    """翻译（分块并行，已有译文的跳过）+ 综述（与翻译并行；条目集合没变则复用上次的）。"""
    if not llm.api_key():
        return {"status": "unavailable", "reason": "未配置 DEEPSEEK_API_KEY"}
    top = items[:max_items]
    todo = [x for x in top if not x.get("title_zh")]
    ids_now = [x["id"] for x in top[:30]]
    reuse = bool(prev_llm and prev_llm.get("status") == "ok" and prev_llm.get("source_ids") == ids_now)
    traces = []

    def translate(part):
        payload = {"items": [{"id": x["id"], "source": x["source"]["name"], "title": x["title"], "summary": x["summary"]} for x in part]}
        out, tr = harness.run(TRANSLATE, payload)
        traces.append(tr)
        return out["items"]

    def brief():
        payload = {"items": [{"id": x["id"], "source": x["source"]["name"], "type": x["source"]["type"], "title": x["title"], "summary": x["summary"]} for x in top[:30]]}
        out, tr = harness.run(BRIEF, payload)
        traces.append(tr)
        return out

    fix = lambda t: (t or "").replace("‑", "-").replace("‐", "-").strip()  # noqa: E731
    try:
        with ThreadPoolExecutor(max_workers=6) as pool:
            fa = None if reuse else pool.submit(brief)
            for rows in pool.map(translate, [todo[i:i + chunk] for i in range(0, len(todo), chunk)]):
                by = {x["id"]: x for x in todo}
                for r in rows:
                    if r["id"] in by:
                        by[r["id"]]["title_zh"], by[r["id"]]["summary_zh"] = fix(r["title_zh"]), fix(r["summary_zh"])
            ana = fa.result() if fa else None
        if reuse:
            out = dict(prev_llm)
        else:
            out = {"status": "ok", "model": llm.MODEL, "provider": "DeepSeek（智能体引擎）", "overview": ana["overview"].strip(),
                   "key_points": [{"text": k["text"].strip(), "refs": k["refs"]} for k in ana["key_points"]], "outlook": ana["outlook"].strip(), "source_ids": ids_now}
        out["translated_now"] = len(todo)
        out["harness"] = _summarize(traces)
        return out
    except harness.HarnessError as exc:
        return {"status": "error", "reason": str(exc)[:300]}


def cluster_events(pool):
    payload = {"items": [{"id": i["id"], "source": i["source"]["name"], "title": i["title"], "title_zh": i.get("title_zh", ""), "summary": (i.get("summary_zh") or i["summary"])[:140]} for i in pool]}
    out, _ = harness.run(EVENTS, payload)
    return out["events"]


def analyse_repos(repos, chunk=10):
    def one(part):
        payload = {"repos": [{"id": r["id"], "name": r["full_name"], "description": r["description"][:260], "language": r["language"],
                              "topics": r.get("topics", [])[:8], "license": r.get("license") or "无", "stars": r["stars"]} for r in part]}
        return harness.run(REPOS, payload)[0]["repos"]
    res = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for rows in pool.map(one, [repos[i:i + chunk] for i in range(0, len(repos), chunk)]):
            for r in rows:
                res[r["id"]] = r
    return res


CLUES = dict(RESEARCH, name="extract_clues", tools=[], max_steps=2, max_tokens=4500, validators=[_v_clues])
CLUES["system"] = (
    "任务：下面的 clues 是使用者亲手从 X（推特）、小红书、微信群、访谈等地方复制进来的真实帖子、评论或对话，请把其中暴露出的市场需求整理出来。\n"
    "规则：\n"
    "1. 只能依据 clues 里的原文，不得补充 clues 之外的事实、数字或来源；一条线索里没有明确需求就不要硬凑，demands 可以为空；\n"
    "2. 每条需求的 sources 只能来自 clues：title 用该线索的头一句话概括，platform 用线索给的平台名，url 只能用线索自带的链接，没有就留空，不要自己编；\n"
    "3. 每条来源的 quote 必须从该线索 text 里逐字复制（不超过 80 字，不得改写、翻译或拼接，拿不准就留空）；\n"
    "4. 每个来源标证据档位 tier：抱怨＝只是在说麻烦；凑合＝说了自己用什么土办法或工具拼着解决；已付费＝线索原文里出现付费竞品、定价或有人说正在花钱（只说「我愿意付」是意愿不是付费，算凑合）；已成交＝有人说自己付了钱、收到了钱或下了单。"
    "标「已付费」或「已成交」必须有逐字摘录。paid_alternatives 只写线索原文里出现的竞品与价格，没有就留空。strength 由系统按最高档位核定，你照实标档位即可；\n"
    "5. ai_approach 写「技术或智能体怎么满足它」的推测，要具体；\n"
    "6. 不要重复 existing 里已有的需求；广告、纯情绪宣泄不算需求。\n"
    "输出 JSON：{\"summary\":\"整理概述，说清看了几条线索、得到几条需求，不超过 120 字\",\"demands\":[{\"title\":\"一句话需求，不超过 30 字\",\"who\":\"谁、在什么场景\","
    "\"problem\":\"遇到了什么问题\",\"how_solved_today\":\"现在怎么解决，哪里不满意\",\"payer\":\"谁会付钱，不清楚写空\",\"willingness\":\"付费意愿证据，没有就写「无」\","
    "\"scale\":\"规模或出现频次的线索\",\"gap\":\"现有方案的缺口\",\"ai_approach\":\"\",\"paid_alternatives\":\"\",\"strength\":\"强|中|弱\","
    "\"sources\":[{\"title\":\"\",\"url\":\"\",\"platform\":\"\",\"tier\":\"抱怨|凑合|已付费|已成交\",\"quote\":\"逐字摘录或留空\"}],\"tags\":[\"\"]}]}")
_cl_item = dict(RESEARCH["schema"]["demands"][1])
_cl_item["sources"] = ("list", {"title": "str", "url": "txt", "platform": "str", "tier": ("enum", ["抱怨", "凑合", "已付费", "已成交"]), "quote": "txt"}, 1, 5)   # 线索可能没有链接，url 允许为空
CLUES["schema"] = dict(RESEARCH["schema"], demands=("list", _cl_item, 0, 6))


def _settle_strength(d, cap=None):
    """强度由证据档位核定：高档位（已付费、已成交）没有逐字核对的摘录就降为「凑合」；再按最高档位算强度，cap 是上限（如单条线索最多到「中」）。"""
    from . import demands
    for src in d["sources"]:
        if src.get("tier") in ("已付费", "已成交") and not src.get("verified"):
            src["tier"] = "凑合"
    auto = demands.auto_strength(d["sources"])
    if auto:
        if cap and demands.STRENGTH.index(auto) < demands.STRENGTH.index(cap):
            auto = cap
        d["strength"] = auto


def extract_clues(clues, existing, on_step=None):
    out, tr = harness.run(CLUES, {"clues": clues, "existing": existing}, on_step)
    corpus = harness.norm_text(" ".join(c["text"] for c in clues))
    given = {c["url"] for c in clues if c["url"]}
    texts = [(harness.norm_text(c["text"]), c) for c in clues]
    for d in out["demands"]:
        for src in d["sources"]:
            q = harness.norm_text(src["quote"]) if src["quote"].strip() else ""
            src["verified"] = bool(q) and q in corpus
            # 平台和链接以「摘录出自哪条线索」为准，不信模型自己填的，避免把 A 线索的链接挂到 B 需求上
            hit = next((c for t, c in texts if q and q in t), None)
            if hit:
                src["platform"], src["url"] = hit["platform"], hit["url"]
            elif len(clues) == 1:
                src["platform"], src["url"] = clues[0]["platform"], clues[0]["url"]
            else:
                src["url"] = ""      # 没有摘录就无法确定出自哪条线索，宁可不挂链接
        _settle_strength(d, cap="中" if len(clues) == 1 else None)
    return out, {"tools": [], "repairs": max(0, tr["attempts"] - 1), "tokens": tr["tokens"], "ms": tr["ms"]}


def research_demands(topic, existing, on_step=None):
    out, tr = harness.run(RESEARCH, {"topic": topic, "existing": existing}, on_step)
    corpus = tr.get("_corpus", "")
    for d in out["demands"]:
        for src in d["sources"]:  # 记下哪些摘录确实是原文，界面上标「已核对」
            src["verified"] = bool(src["quote"].strip()) and harness.norm_text(src["quote"]) in corpus
        _settle_strength(d)
    return out, {"tools": [c["name"] for c in tr["tool_calls"]], "repairs": max(0, tr["attempts"] - 1), "tokens": tr["tokens"], "ms": tr["ms"]}


def demand_keywords(d):
    out, _ = harness.run(KEYWORDS, {"title": d["title"], "problem": d["problem"], "who": d["who"], "tags": d.get("tags", [])})
    return [k.strip() for k in out["keywords"]]


def demand_signal(d, posts, snap):
    payload = {"demand": {k: d[k] for k in ("title", "problem", "how_solved_today", "strength", "willingness")},
               "trend": snap["trend"], "weekly_activity": [w["activity"] for w in snap["series"]],
               "posts": [{k: p[k] for k in ("title", "url", "platform", "points", "date", "text")} for p in posts]}
    out, tr = harness.run(SIGNAL, payload)
    corpus = harness.norm_text(" ".join(f"{p['title']} {p['text']}" for p in payload["posts"]))
    for e in out["evidence"]:
        e["verified"] = bool(e["quote"].strip()) and harness.norm_text(e["quote"]) in corpus
    return out


def demand_flow(clue, on_step=None):
    out, tr = harness.run(FLOW_FROM_DEMAND, {"clue": clue}, on_step)
    out["_trace"] = {"tools": [c["name"] for c in tr["tool_calls"]], "repairs": max(0, tr["attempts"] - 1), "critic_changes": []}
    return out


def draft_flow(clue, on_step=None):
    out, tr = harness.run(FLOW_DRAFT, {"clue": clue}, on_step)
    out["_trace"] = {"tools": [c["name"] for c in tr["tool_calls"]], "repairs": max(0, tr["attempts"] - 1), "critic_changes": (tr.get("critic") or {}).get("changes", [])}
    return out


def review_flow(flow, on_step=None):
    keep = {k: flow[k] for k in flow if k not in ("eval", "created_at", "updated_at", "source", "draft")}
    out, tr = harness.run(FLOW_REVIEW, {"flow": keep}, on_step)
    out["_trace"] = {"tools": [c["name"] for c in tr["tool_calls"]], "repairs": max(0, tr["attempts"] - 1)}
    return out
