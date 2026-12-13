"""调研智能体的检索工具：去真实的社区里看帖子，找人们遇到了什么问题。

只用公开、无需密钥的数据源：
  Hacker News（Algolia 搜索：帖子、评论、整条讨论）· GitHub Issues（按反应数排序，看功能诉求）·
  Stack Exchange（高票问题）· V2EX（热门/最新/节点主题与回复）。
Reddit 对自动访问返回 403，没有接入。每个工具返回的内容都带原帖链接，引擎据此核对调研结论里的来源与原文摘录。
"""
import json
import subprocess
from urllib.parse import quote

from . import config, fetch, harness


def _get(url):
    """取 JSON：先 urllib，失败或遇到压缩响应时退回 curl --compressed。"""
    import urllib.request
    try:
        req = urllib.request.Request(url, headers={"User-Agent": config.USER_AGENT, "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=10, context=fetch._ssl_ctx()) as resp:
            return json.loads(resp.read())
    except Exception:  # noqa: BLE001
        out = subprocess.run(["curl", "-sSfL", "--compressed", "--max-time", "12", "-A", config.USER_AGENT, "-H", "Accept: application/json", url],
                             capture_output=True, timeout=16)
        if out.returncode != 0:
            raise RuntimeError(out.stderr.decode("utf-8", "replace").strip()[:120] or "请求失败")
        return json.loads(out.stdout)


def _t(html, n):
    return fetch.clean_text(html or "", n)


@harness.tool("hn_search", "在 Hacker News 搜索帖子或评论，了解人们遇到的问题。找抱怨与求助时可搜「I wish」「how do you」「alternative to」「frustrating」加主题词。",
              {"query": {"type": "string"}, "kind": {"type": "string", "enum": ["story", "comment"], "description": "story 帖子（默认）或 comment 评论"},
               "sort": {"type": "string", "enum": ["relevance", "date"]}}, ["query"])
def hn_search(query, kind="story", sort="relevance"):
    kind = "comment" if kind == "comment" else "story"
    ep = "search_by_date" if sort == "date" else "search"
    d = _get(f"https://hn.algolia.com/api/v1/{ep}?query={quote(query)}&tags={kind}&hitsPerPage=8")
    out = []
    for h in d.get("hits", []):
        row = {"链接": f"https://news.ycombinator.com/item?id={h['objectID']}", "时间": (h.get("created_at") or "")[:10], "分数": h.get("points")}
        if kind == "comment":
            row.update({"所属帖子": h.get("story_title"), "评论": _t(h.get("comment_text"), 420)})
        else:
            row.update({"标题": h.get("title"), "评论数": h.get("num_comments"), "正文": _t(h.get("story_text"), 300)})
        out.append(row)
    return out or "没有结果，换个关键词试试"


@harness.tool("hn_thread", "读取 Hacker News 某个帖子下的高位评论，看大家具体遇到了什么问题、用什么办法解决。", {"item_id": {"type": "string", "description": "帖子编号，即链接里 id= 后面的数字"}}, ["item_id"])
def hn_thread(item_id):
    d = _get(f"https://hn.algolia.com/api/v1/items/{int(item_id)}")
    kids = [c for c in d.get("children", []) if c.get("text")][:12]
    return {"链接": f"https://news.ycombinator.com/item?id={d.get('id')}", "标题": d.get("title"), "正文": _t(d.get("text"), 500),
            "评论": [{"链接": f"https://news.ycombinator.com/item?id={c['id']}", "内容": _t(c["text"], 380)} for c in kids]}


@harness.tool("github_issues", "搜索 GitHub 上的 Issue（按反应数排序），看开发者与用户反复提出的功能诉求和痛点。",
              {"query": {"type": "string"}}, ["query"])
def github_issues(query):
    d = _get(f"https://api.github.com/search/issues?q={quote(query)}+is:issue&sort=reactions&per_page=8")
    return [{"链接": i["html_url"], "项目": i["repository_url"].split("repos/")[-1], "标题": i["title"], "反应数": (i.get("reactions") or {}).get("total_count"),
             "评论数": i.get("comments"), "内容": _t(i.get("body"), 380)} for i in d.get("items", [])] or "没有结果"


@harness.tool("se_search", "搜索 Stack Exchange 站点的高票问题，看大家卡在哪里。",
              {"query": {"type": "string"}, "site": {"type": "string", "description": "站点，默认 stackoverflow；也可用 superuser、softwareengineering、webmasters 等"}}, ["query"])
def se_search(query, site="stackoverflow"):
    if not site.replace("-", "").isalnum():
        site = "stackoverflow"
    d = _get(f"https://api.stackexchange.com/2.3/search/advanced?order=desc&sort=votes&q={quote(query)}&site={site}&pagesize=8")
    return [{"链接": i["link"], "标题": _t(i["title"], 200), "票数": i.get("score"), "回答数": i.get("answer_count"), "标签": i.get("tags", [])[:5]} for i in d.get("items", [])] or "没有结果"


@harness.tool("v2ex_topics", "读取 V2EX（中文开发者与创作者社区）的主题列表，了解中文社区在讨论什么、抱怨什么。node 可填 hot、latest，或节点名如 programmer、qna、create、share、career。",
              {"node": {"type": "string"}}, [])
def v2ex_topics(node="hot"):
    if node in ("hot", "latest"):
        d = _get(f"https://www.v2ex.com/api/topics/{node}.json")
    else:
        d = _get(f"https://www.v2ex.com/api/topics/show.json?node_name={quote(node)}")
    return [{"链接": t["url"], "标题": t["title"], "回复数": t.get("replies"), "内容": _t(t.get("content"), 260)} for t in d[:12]]


@harness.tool("v2ex_thread", "读取 V2EX 某个主题及其回复，看中文用户具体怎么说。", {"topic_id": {"type": "string"}}, ["topic_id"])
def v2ex_thread(topic_id):
    tid = int(topic_id)
    t = _get(f"https://www.v2ex.com/api/topics/show.json?id={tid}")
    t = t[0] if isinstance(t, list) and t else {}
    try:
        reps = _get(f"https://www.v2ex.com/api/replies/show.json?topic_id={tid}")[:12]
    except Exception:  # noqa: BLE001
        reps = []
    return {"链接": t.get("url"), "标题": t.get("title"), "内容": _t(t.get("content"), 500), "回复": [_t(r.get("content"), 260) for r in reps]}
