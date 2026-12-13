"""生产流库：存取、字段规范化、评估（完整度、风险、是否推荐）与 AI 起草。

字段与评级规则以《项目公约》第三章为准。数据存放在 data/flows.json（数据资产，不进版本快照）。
"""
import re
import json
import threading
from datetime import datetime

from . import config, llm, report

FILE = config.DATA_DIR.parent / "flows.json"
_lock = threading.Lock()
STATUSES = ["构想", "原型", "试运行", "稳定", "停用"]
CONFIDENCE = ["A", "B", "C"]


# ---------------- 规范化 ----------------

def _s(v):
    return (str(v) if v is not None else "").strip()


def _num(v):
    if v is None or v == "":
        return None
    try:
        n = float(v)
        return int(n) if n == int(n) else round(n, 4)
    except (TypeError, ValueError):
        return None


def _list(v):
    if isinstance(v, str):
        v = [x for x in v.replace("，", ",").replace("\n", ",").split(",")]
    return [_s(x) for x in (v or []) if _s(x)]


def normalize(raw, old=None):
    """把任意输入收敛成标准结构，缺的补空，类型不对的矫正。"""
    f = raw or {}
    d = lambda k: f.get(k) if isinstance(f.get(k), dict) else {}  # noqa: E731
    agents = []
    for a in f.get("agents") or []:
        if isinstance(a, dict) and (_s(a.get("role")) or _s(a.get("job"))):
            ag = {k: _s(a.get(k)) for k in ("role", "job", "model", "fallback", "handoff", "review_by")}
            kind = _s(a.get("kind"))
            if kind not in ("模型", "程序", "人工"):  # 没写类型就按「模型或工具」一栏推断
                kind = "人工" if "人工" in ag["model"] else "程序" if any(w in ag["model"] for w in ("程序", "规则", "确定性", "脚本")) else "模型"
            ag["kind"] = kind
            agents.append(ag)
    evidence = []
    for e in f.get("evidence") or []:
        if isinstance(e, str) and _s(e):
            evidence.append({"note": _s(e), "url": ""})
        elif isinstance(e, dict) and (_s(e.get("note")) or _s(e.get("url"))):
            evidence.append({"note": _s(e.get("note")), "url": _s(e.get("url"))})
    diff = _num(d("productization").get("difficulty"))
    out = {
        "id": _s(f.get("id")) or (old or {}).get("id", ""),
        "name": _s(f.get("name")),
        "one_liner": _s(f.get("one_liner")),
        "status": f.get("status") if f.get("status") in STATUSES else "构想",
        "confidence": f.get("confidence") if f.get("confidence") in CONFIDENCE else "C",
        "input": {"data": _s(d("input").get("data")), "quality": _s(d("input").get("quality"))},
        "output": {"format": _s(d("output").get("format")), "acceptance": _s(d("output").get("acceptance"))},
        "agents": agents,
        "cost": {"per_run": _num(d("cost").get("per_run")), "runs_per_month": _num(d("cost").get("runs_per_month")),
                 "assumption": _s(d("cost").get("assumption")),
                 "human_hours_per_run": _num(d("cost").get("human_hours_per_run")), "hourly": _num(d("cost").get("hourly"))},
        "monetization": {k: _s(d("monetization").get(k)) for k in ("payer", "model", "price_note", "alternatives")},
        "value": {"monthly": _num(d("value").get("monthly")), "method": _s(d("value").get("method"))},
        "productization": {"difficulty": int(min(5, max(1, diff))) if diff else None, "blockers": _list(d("productization").get("blockers"))},
        "delivery": _s(f.get("delivery")),
        "demand_links": _list(f.get("demand_links")),
        "tech_links": _list(f.get("tech_links")),
        "evidence": evidence,
        "efficiency": {"end_to_end": _s(d("efficiency").get("end_to_end")), "human_touch": _s(d("efficiency").get("human_touch")),
                       "first_pass_rate": _s(d("efficiency").get("first_pass_rate"))},
        "source": f.get("source") if isinstance(f.get("source"), dict) else (old or {}).get("source", {"type": "manual", "ref": ""}),
        "draft": bool(f.get("draft", False)),
        "created_at": (old or {}).get("created_at") or _s(f.get("created_at")) or datetime.now().isoformat(timespec="minutes"),
        "updated_at": datetime.now().isoformat(timespec="minutes"),
    }
    fit = f.get("fit") if isinstance(f.get("fit"), dict) else (old or {}).get("fit")
    if fit:
        out["fit"] = {"coverage": _s(fit.get("coverage")), "gaps": _list(fit.get("gaps")), "mvp": _s(fit.get("mvp")),
                      "tech_choices": [{"name": _s(t.get("name")), "why": _s(t.get("why"))} for t in fit.get("tech_choices") or [] if isinstance(t, dict) and _s(t.get("name"))]}
    out["monetization"]["price_per_month"] = _num(d("monetization").get("price_per_month"))
    return out


# ---------------- 评估 ----------------

def _tech_index():
    """从最新一期报告里取技术池项目，用来核对依赖项目的许可证。"""
    lst = report.list_reports()
    if not lst:
        return {}
    r = report.load_report(lst[0]["date"]) or {}
    return {x["full_name"].lower(): x for x in (r.get("github") or {}).get("repos", [])}


def lint(f, total_cost, completeness):
    """质量体检：只看结构和账目是否自洽，全部由规则算出，不经过模型。
    must＝不改就不可信；tip＝建议改。tab 对应编辑器的分页，方便一键跳过去改。"""
    out = []
    def add(sev, cat, text, tab):
        out.append({"sev": sev, "cat": cat, "text": text, "tab": tab})
    ag, c, m, v, o = f["agents"], f["cost"], f["monetization"], f["value"], f["output"]
    roles = [a["role"] for a in ag if a["role"]]
    # —— 编排：交接、验收、兜底
    dup = sorted({r for r in roles if roles.count(r) > 1})
    if dup:
        add("must", "编排", f"角色名重复：{'、'.join(dup)}，示意图和验收关系会混淆", 1)
    for i, a in enumerate(ag):
        if i < len(ag) - 1 and not a["handoff"]:
            add("must", "编排", f"「{a['role'] or '未命名角色'}」没写交接物，下一个角色不知道拿到什么", 1)
        if a["review_by"] and a["review_by"] not in roles:
            add("must", "编排", f"「{a['role']}」的验收者「{a['review_by']}」不在编排里，没有这个角色", 1)
        if a["review_by"]:
            rv = next((x for x in ag if x["role"] == a["review_by"]), None)
            if rv and rv["kind"] == "模型" and a["kind"] == "模型" and rv["model"] and rv["model"].strip().lower() == a["model"].strip().lower():
                add("tip", "编排", f"「{a['role']}」与验收者「{rv['role']}」用的是同一个模型（{a['model']}），容易自说自话，建议换模型或加程序校验", 1)
    if ag and not ag[-1]["handoff"] and len(ag) >= 1:
        add("tip", "编排", f"最后一个角色「{ag[-1]['role']}」没写交付物（它交给客户的是什么）", 1)
    nofb = [a["role"] for a in ag if a["kind"] == "模型" and not a["fallback"]]
    if nofb:
        add("tip", "编排", f"模型环节没写失败兜底：{'、'.join(nofb[:4])}{'等' if len(nofb) > 4 else ''}", 1)
    if len(ag) >= 3 and all(a["kind"] == "模型" for a in ag):
        add("tip", "编排", "全部环节都是模型。抓取、去重、格式检查这类确定性工作改用程序，更便宜也更稳", 1)
    if o["acceptance"] and not re.search(r"\d", o["acceptance"]):
        add("must", "验收", "输出的验收标准里没有任何数字，无法判断「合格」（例如：抽检 10 条，错误率 ≤ 5%）", 1)
    # —— 账目
    price = m.get("price_per_month")
    if c["per_run"] == 0 and any(a["kind"] == "模型" for a in ag):
        add("tip", "账目", "单次成本填了 0，但编排里有模型环节", 2)
    if c["per_run"] is not None and c["runs_per_month"] is None:
        add("tip", "账目", "没写每月运行次数，月度成本算不出来", 2)
    if c["assumption"] and not re.search(r"\d", c["assumption"]):
        add("tip", "账目", "成本假设里没有数字（几个对象、每次多少 tokens、多少次），别人无法复算", 2)
    if price is not None and total_cost is not None:
        if price < total_cost:
            add("must", "账目", f"报价（¥{price:g}/月）低于月度成本（¥{total_cost:g}），卖一份亏一份", 3)
        elif price > 0 and (price - total_cost) / price < 0.5:
            add("tip", "账目", f"毛利只有 {round((price - total_cost) / price * 100)}%，低于 50%，扣掉获客与售后基本不赚钱", 3)
    if price is not None and v["monthly"] is not None and v["monthly"] < price:
        add("tip", "账目", "估算的客户月度价值低于报价，客户很难觉得值", 2)
    # —— 证据与置信度
    if f["confidence"] in ("A", "B") and not f["evidence"]:
        add("must", "证据", f"置信度是 {f['confidence']}，但没有任何证据；没有证据只能是 C", 4)
    nourl = [e for e in f["evidence"] if not (e.get("url") or "").strip()]
    if nourl:
        add("tip", "证据", f"{len(nourl)} 条证据没有链接，别人无法核对", 4)
    if not f["efficiency"].get("human_touch") or not f["efficiency"].get("first_pass_rate"):
        add("tip", "证据", "效率指标缺人工介入率或一次通过率，试运行后用实测值补上", 4)
    # —— 基本
    ol = len(f["one_liner"])
    if f["one_liner"] and (ol < 10 or ol > 70):
        add("tip", "基本", f"一句话说明 {ol} 个字，建议 10–70 字，说清「谁的什么问题被怎样解决」", 0)
    must = sum(1 for x in out if x["sev"] == "must")
    tip = len(out) - must
    score = round(40 * completeness + max(0, 60 - 12 * must - 4 * tip))
    grade = "优" if score >= 85 else "良" if score >= 70 else "中" if score >= 50 else "待改"
    return out, {"score": score, "grade": grade, "must": must, "tip": tip}


def evaluate(f, tech=None, dem=None):
    tech = _tech_index() if tech is None else tech
    if dem is None:
        from . import demands as _d
        dem = {d["id"]: d for d in _d.load()}
    c, m, p, v = f["cost"], f["monetization"], f["productization"], f["value"]
    checks = [
        ("名称与一句话", bool(f["name"] and f["one_liner"])),
        ("输入（数据与质量要求）", bool(f["input"]["data"])),
        ("输出（格式与验收标准）", bool(f["output"]["format"] and f["output"]["acceptance"])),
        ("智能体编排", len(f["agents"]) >= 1),
        ("单次成本与假设", c["per_run"] is not None and bool(c["assumption"])),
        ("变现逻辑（付费主体与方式）", bool(m["payer"] and m["model"])),
        ("产出价值（含估算方法）", bool(v["method"]) and v["monthly"] is not None),
        ("产品化难度与卡点", p["difficulty"] is not None and bool(p["blockers"])),
        ("变现交付方法", bool(f["delivery"])),
        ("需求侧挂靠", bool(f["demand_links"])),
        ("技术依赖", bool(f["tech_links"])),
        ("证据", len(f["evidence"]) >= 1),
        ("效率指标", bool(f["efficiency"]["end_to_end"])),
    ]
    missing = [n for n, ok in checks if not ok]
    completeness = round((len(checks) - len(missing)) / len(checks), 2)

    monthly_cost = c["per_run"] * c["runs_per_month"] if c["per_run"] is not None and c["runs_per_month"] is not None else None
    human_cost = round(c["human_hours_per_run"] * c["runs_per_month"] * c["hourly"], 2) if None not in (c.get("human_hours_per_run"), c["runs_per_month"], c.get("hourly")) else None
    total_cost = round(monthly_cost + (human_cost or 0), 2) if monthly_cost is not None else None
    roi = round(v["monthly"] / total_cost, 1) if total_cost and v["monthly"] is not None else None

    warnings, blocking = [], False
    for name in f["tech_links"]:
        t = tech.get(name.lower())
        if not t:
            warnings.append(f"依赖 {name}：不在当前技术池里，请自行核对许可证")
            continue
        code = t["license_info"]["code"]
        if code in ("none", "unknown"):
            blocking = True
            warnings.append(f"依赖 {name}：{t['license_info']['label']}，商用前必须先核实")
        elif code == "copyleft":
            warnings.append(f"依赖 {name}：{t['license_info']['label']}，闭源或做 SaaS 前需核对义务")
    demand_info = []
    for did in f["demand_links"]:
        d = dem.get(did)
        demand_info.append({"id": did, "title": d["title"] if d else "", "strength": d["strength"] if d else "", "found": bool(d)})
        if not d:
            warnings.append(f"挂靠的需求 {did} 不在需求库里")
    found = [x for x in demand_info if x["found"]]
    if found and all(x["strength"] == "弱" for x in found):
        warnings.append("挂靠的需求强度都是「弱」，付费证据不足")
    if total_cost is not None and v["monthly"] is not None and v["monthly"] < total_cost:
        warnings.append("估算的月度价值低于月度成本，账目暂时不成立")
    if p["difficulty"] and p["difficulty"] >= 4:
        warnings.append(f"产品化难度 {p['difficulty']} 分，较高")
    if len(f["agents"]) >= 2 and not any(a["review_by"] for a in f["agents"]):
        warnings.append("编排里没有任何角色负责验收与退回，质量没有把关环节")
    if f["agents"] and not any(a["fallback"] for a in f["agents"]):
        warnings.append("没有任何一个智能体写了失败时的兜底做法")
    if f["confidence"] == "C":
        warnings.append("置信度为 C：只作收集，不用于对外决策")

    gaps = []
    if f["confidence"] not in ("A", "B"):
        gaps.append("置信度需达到 B 或 A")
    if completeness < 0.8:
        gaps.append(f"字段完整度 {int(completeness * 100)}%，需到 80% 以上")
    if not p["difficulty"] or p["difficulty"] > 3:
        gaps.append("产品化难度需不高于 3 分")
    if not f["demand_links"]:
        gaps.append("需要至少挂靠一条需求信号")
    if blocking:
        gaps.append("依赖项目的许可证未核实或未声明")
    if f["status"] == "停用":
        gaps.append("已停用")
    strong = any(x["strength"] == "强" for x in found)
    priority = bool(strong and f["confidence"] in ("A", "B") and p["difficulty"] and p["difficulty"] <= 3 and not blocking and f["status"] != "停用")
    lint_items, quality = lint(f, total_cost, completeness)
    return {"lint": lint_items, "quality": quality, "demand_info": demand_info, "priority": priority, "completeness": completeness, "missing": missing, "monthly_cost": monthly_cost, "human_cost": human_cost, "total_cost": total_cost, "roi": roi,
            "warnings": warnings, "recommended": not gaps, "gaps": gaps}


# ---------------- 存取 ----------------

def _read():
    try:
        return json.loads(FILE.read_text("utf-8"))
    except Exception:  # noqa: BLE001
        return None


def _write(flows):
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps({"flows": flows}, ensure_ascii=False, indent=2), "utf-8")


SEEDS = [
    {"name": "AI 技术情报日报生产流", "one_liner": "每天自动汇集 18 个公开信源，产出带来源、可复核的中文 AI 动态日报与事件聚合",
     "status": "试运行", "confidence": "B",
     "input": {"data": "官方博客、科技媒体、社区（Hacker News 等）、arXiv 的公开 RSS", "quality": "公开可访问；按发布时间取近 24 小时；综合类信源先做 AI 关键词过滤"},
     "output": {"format": "每日结构化 JSON + 本地网站 + Markdown / HTML / PDF", "acceptance": "每条资讯保留原文链接、信源、发布时间；统计可由条目重算；模型内容标注来源"},
     "agents": [
         {"role": "采集", "kind": "程序", "handoff": "标准化条目（标题、链接、时间、摘要、配图）", "job": "并行抓取与解析 RSS，补全文章配图", "model": "确定性程序（不用模型）", "fallback": "单个信源失败时重试一次并在信源页标红，不影响其余信源"},
         {"role": "归类与去重", "kind": "程序", "handoff": "带类别、机构、分数的条目", "job": "关键词归类、实体识别、按标题与链接去重、打分", "model": "规则", "fallback": "无"},
         {"role": "翻译与摘要", "kind": "模型", "handoff": "中文标题与摘要", "job": "分块并行把标题与摘要译成中文", "model": "DeepSeek（deepseek-chat）", "fallback": "无密钥或失败时保留英文原文"},
         {"role": "事件归并与综述", "kind": "模型", "handoff": "事件、综述与要点（附来源）", "job": "判断哪些条目报道同一件事，并写当日综述与要点（附来源）", "model": "DeepSeek", "fallback": "归并失败时退回标题词汇重合规则"}],
     "cost": {"per_run": None, "runs_per_month": 30, "assumption": "平台已逐次记录模型的 token 用量，填写单价后可在这里算出真实单次成本；每天运行 1 次"},
     "monetization": {"payer": "（假设，未验证）关注 AI 动态的从业者、投研与内容团队", "model": "（假设）订阅制内容服务", "price_note": "", "alternatives": "人工整理、各类 AI 资讯订阅"},
     "value": {"monthly": None, "method": "待验证：与人工每天整理 AI 动态所需时间对比"},
     "productization": {"difficulty": 2, "blockers": ["信源页面格式变化或反爬", "摘要与翻译的准确性需要抽检", "没有付费意愿证据"]},
     "delivery": "每天 08:00 自动生成；网站在线阅读；可导出 Markdown / HTML / PDF / JSON",
     "demand_links": [], "tech_links": [],
     "evidence": [{"note": "本项目已每天运行，历史报告在 data/reports/ 可逐期核对", "url": ""}],
     "efficiency": {"end_to_end": "约 6–25 秒（本机实测，含缓存命中）", "human_touch": "0%（全自动）", "first_pass_rate": "未统计"},
     "source": {"type": "system", "ref": "本平台"}},
    {"name": "GitHub 技术趋势跟踪与选题生产流", "one_liner": "持续跟踪 GitHub 趋势与新项目，核对许可证并给出变现方向，沉淀为可选用的技术库",
     "status": "试运行", "confidence": "B",
     "input": {"data": "github.com/trending 今日与本周榜；GitHub 搜索接口近 7 天新建高星仓库；仓库接口的许可证与话题", "quality": "公开数据；接口有限流，结果缓存"},
     "output": {"format": "技术池页面、每日快照与持续跟踪信号（连续上榜、排名变化、加速）", "acceptance": "星数与许可证为接口事实值；变现思路明确标注为推测"},
     "agents": [
         {"role": "发现", "kind": "程序", "handoff": "候选项目清单", "job": "解析趋势页、搜索新项目、合并去重、过滤不适宜内容", "model": "确定性程序", "fallback": "任一路失败时用其余两路，并在报告里记录错误"},
         {"role": "核查", "kind": "程序", "handoff": "带许可证、话题的项目", "job": "读取许可证、话题、创建时间并缓存", "model": "确定性程序", "fallback": "限流时显示「许可待核实」，下次补齐"},
         {"role": "分析", "kind": "模型", "handoff": "中文说明、类别、变现思路与风险", "job": "中文说明、项目类别、变现思路与风险", "model": "DeepSeek", "fallback": "无密钥时只展示事实字段"}],
     "cost": {"per_run": None, "runs_per_month": 30, "assumption": "同上，依赖逐次记录的 token 用量"},
     "monetization": {"payer": "（假设，未验证）想找开源选题或副业方向的开发者与小团队", "model": "（假设）订阅 / 咨询选题", "price_note": "", "alternatives": "自己刷 GitHub 趋势、周刊类资讯"},
     "value": {"monthly": None, "method": "待验证：以发现并验证一个可行项目所节省的时间衡量"},
     "productization": {"difficulty": 3, "blockers": ["趋势页每次只有十几个项目，覆盖有限", "变现判断是模型推测，缺少真实收入数据", "没有付费意愿证据"]},
     "delivery": "每天随日报更新；技术池页面浏览与筛选；导出报告中带 Top 12",
     "demand_links": [], "tech_links": [],
     "evidence": [{"note": "已持续记录每日快照，见 data/github_history.json", "url": ""}],
     "efficiency": {"end_to_end": "约 10–25 秒（首次含许可证读取）", "human_touch": "0%", "first_pass_rate": "未统计"},
     "source": {"type": "system", "ref": "本平台"}},
    {"name": "AI 短视频制作生产流（导演—编剧—执行）", "one_liner": "多模型分工做视频：Claude 当导演统筹与验收，Codex 当编剧写脚本与分镜，Seedance 视频生成模型负责出画面",
     "status": "构想", "confidence": "C",
     "input": {"data": "选题或创意简述、品牌与风格要求、时长与画幅、参考素材（可选）", "quality": "选题要写清受众与目的；使用的素材需有授权"},
     "output": {"format": "成片视频，附结构化分镜脚本（JSON）与字幕文本", "acceptance": "导演逐镜头验收：人物与风格一致、画面符合脚本、时长达标；不合格镜头退回重做"},
     "agents": [
         {"role": "导演", "kind": "模型", "model": "Claude", "job": "理解选题，拆成镜头清单并定下统一的风格规范（角色设定、镜头语言、提示词模板）；对每个镜头验收，决定通过或退回", "handoff": "镜头清单与风格规范", "review_by": "", "fallback": "拿不准的镜头转人工审看"},
         {"role": "编剧", "kind": "模型", "model": "Codex", "job": "按镜头清单写出脚本、台词，并为每个镜头产出生成提示词与参数，输出结构化分镜 JSON", "handoff": "分镜 JSON（每镜头的提示词与参数）", "review_by": "导演", "fallback": "JSON 不合规时按 schema 重写，最多 2 次"},
         {"role": "执行", "kind": "模型", "model": "Seedance 视频生成模型", "job": "按分镜提示词逐镜头生成视频片段", "handoff": "视频片段", "review_by": "导演", "fallback": "单镜头失败或不合格时换提示词重试，最多 3 次，仍不行交人工"},
         {"role": "合成", "kind": "程序", "model": "确定性程序（剪辑与合成）", "job": "按分镜顺序拼接片段，叠加字幕、旁白与背景音", "handoff": "成片", "review_by": "导演", "fallback": "合成失败时保留已生成片段并提示人工处理"}],
     "cost": {"per_run": None, "runs_per_month": None, "assumption": "待测算：单条成本 ≈ 导演与编剧的文本模型调用 + 镜头数 × 单镜头视频生成费用 + 合成与存储；需用真实报价代入，失败重试会放大视频生成这一项"},
     "monetization": {"payer": "（假设，未验证）需要批量短视频的电商、品牌与自媒体团队", "model": "（假设）按条计费或月度套餐", "price_note": "", "alternatives": "外包视频团队、模板剪辑工具、其他 AI 视频工具"},
     "value": {"monthly": None, "method": "待验证：与外包同类短视频的报价，或自己制作的人工时长对比"},
     "productization": {"difficulty": 4, "blockers": ["多镜头之间人物与风格的一致性", "视频生成单价高，失败重试会放大成本", "素材与生成内容的版权、平台合规", "验收仍需要人工把关"]},
     "delivery": "按条交付成片 + 分镜脚本；初期人工二审后再交付",
     "demand_links": [], "tech_links": [],
     "evidence": [],
     "efficiency": {"end_to_end": "", "human_touch": "", "first_pass_rate": ""},
     "source": {"type": "sample", "ref": "用户提供的样本"}},
]


def load():
    with _lock:
        data = _read()
        if data is None:  # 第一次使用：放入两条本平台真实在跑的生产流作为起点
            flows = []
            for n, seed in enumerate(SEEDS, 1):
                f = normalize(seed)
                f["id"] = f"F-{n:03d}"
                flows.append(f)
            _write(flows)
            return flows
        return data["flows"]


def listing():
    tech = _tech_index()
    flows = load()
    from . import demands as _d
    dem = {d["id"]: d for d in _d.load()}
    from . import trials as _t
    from . import upgrades as _u
    pool = _u._pool()
    out = [dict(f, eval=evaluate(f, tech, dem), trials=_t.summary_for(f, dem), upgrades=_u.for_flow(f, pool)) for f in flows]
    return {"flows": out, "tech": [{"full_name": t["full_name"], "license": t["license_info"]["label"], "code": t["license_info"]["code"]} for t in tech.values()],
            "usage": _usage()}


def _usage():
    lst = report.list_reports()
    if not lst:
        return None
    return (report.load_report(lst[0]["date"]) or {}).get("llm_usage")


def create(raw):
    if not isinstance((raw or {}).get("name"), str) or not raw["name"].strip():
        raise ValueError("生产流必须有名称")
    with _lock:
        data = _read() or {"flows": []}
        flows = data["flows"]
        nums = [int(f["id"][2:]) for f in flows if f["id"].startswith("F-") and f["id"][2:].isdigit()]
        f = normalize(raw)
        f["id"] = f"F-{(max(nums) + 1 if nums else 1):03d}"
        flows.append(f)
        _write(flows)
        return f


def update(fid, raw):
    if not str((raw or {}).get("name") or "").strip():
        raise ValueError("生产流必须有名称")
    with _lock:
        flows = (_read() or {"flows": []})["flows"]
        for i, old in enumerate(flows):
            if old["id"] == fid:
                f = normalize(dict(raw, id=fid), old)
                flows[i] = f
                _write(flows)
                return f
    return None


def delete(fid):
    with _lock:
        flows = (_read() or {"flows": []})["flows"]
        keep = [f for f in flows if f["id"] != fid]
        if len(keep) == len(flows):
            return False
        _write(keep)
    from . import trials as _t
    _t.delete_for_flow(fid)
    from . import dailylog as _d
    _d.delete_for_flow(fid)
    return True


# ---------------- AI 起草 ----------------

def draft(seed, on_step=None):
    key = llm.api_key()
    if not key:
        raise RuntimeError("未配置 DEEPSEEK_API_KEY，无法起草")
    kind = seed.get("type")
    tech_links, ref = [], ""
    if kind == "repo":
        name = _s(seed.get("full_name"))
        repo = _tech_index().get(name.lower())
        if not repo:
            raise RuntimeError("技术池里没有这个项目")
        clue = {"仓库": repo["full_name"], "描述": repo["description"], "中文说明": repo.get("desc_zh"), "语言": repo.get("language"),
                "话题": repo.get("topics", [])[:10], "许可证": repo["license_info"]["label"], "星数": repo["stars"],
                "日均新增星": repo["daily_rate"], "类别": repo.get("kind"), "模型对变现的推测": repo.get("monetization")}
        tech_links, ref = [repo["full_name"]], repo["full_name"]
        prompt = "请围绕这个开源项目，设计一条能把它用起来并变现的生产流（先用工具读 README 与核实事实）：\n" + json.dumps(clue, ensure_ascii=False)
    else:
        text = _s(seed.get("text"))
        if len(text) < 6:
            raise RuntimeError("请先写一句想法（至少 6 个字）")
        ref = text[:40]
        prompt = "请把下面这个想法设计成一条生产流：\n" + text
    from . import ai_tasks
    out = ai_tasks.draft_flow(prompt, on_step)
    trace = out.pop("_trace", {})
    f = normalize(out)
    # 初稿的底线：不得自称有证据、有需求挂靠，置信度只能是 C
    f.update({"status": "构想", "confidence": "C", "demand_links": [], "evidence": [], "tech_links": tech_links, "draft": True,
              "source": {"type": "draft", "ref": ref}})
    f["_trace"] = trace  # 引擎这次做了什么：查了哪些资料、修复了几次、审稿改了什么
    return f


def review(fid, on_step=None):
    """让评审智能体评审一条生产流（模型意见，不改动数据）。"""
    from . import ai_tasks
    f = next((x for x in load() if x["id"] == fid), None)
    if not f:
        return None
    return ai_tasks.review_flow(f, on_step)


def draft_from_demand(did, on_step=None):
    """需求 → 技术与方法 → 能生产什么：把一条市场需求设计成生产流初稿，并给出满足度与最小验证方案。"""
    from . import ai_tasks, demands
    d = next((x for x in demands.load() if x["id"] == did), None)
    if not d:
        raise RuntimeError("需求库里没有这条需求")
    clue = ("请为下面这条市场需求设计生产流，先用工具盘点平台里可用的技术与模型，再判断我们实际能满足它的哪一部分：\n"
            + json.dumps({k: d[k] for k in ("id", "title", "who", "problem", "how_solved_today", "gap", "payer", "willingness", "scale", "ai_approach", "strength")}, ensure_ascii=False)
            + "\n来源帖子：" + json.dumps([{"title": s["title"], "url": s["url"], "quote": s["quote"]} for s in d["sources"]], ensure_ascii=False))
    out = ai_tasks.demand_flow(clue, on_step)
    trace = out.pop("_trace", {})
    f = normalize(out)
    f.update({"status": "构想", "confidence": "C", "demand_links": [did], "evidence": [], "draft": True, "source": {"type": "demand", "ref": did}})
    f["_trace"] = trace
    return f


def research_plays(topic, on_step=None):
    """玩法调研：找别人已经在做、有人付钱的 AI 生产流玩法；每个玩法附一份可直接打开编辑的生产流草稿（构想、置信 C，不入库）。"""
    from . import ai_tasks
    topic = _s(topic)
    if len(topic) < 2:
        raise RuntimeError("请先写一个调研主题或方向（至少 2 个字）")
    res, trace = ai_tasks.research_plays(topic, [{"id": f["id"], "name": f["name"]} for f in load()], on_step)
    for p in res["plays"]:
        ev = [{"note": ("来源：" + s["title"] + ("；原文：" + s["quote"] if s.get("verified") else "")).strip("；"), "url": s["url"]} for s in p["sources"]]
        agents = [{"role": "AI 环节", "kind": "模型", "job": p["ai_role"], "model": "", "fallback": "", "handoff": "", "review_by": ""}]
        if p["human_role"].strip():
            agents.append({"role": "人工环节", "kind": "人工", "job": p["human_role"], "model": "人工", "fallback": "", "handoff": "", "review_by": ""})
        p["flow_seed"] = {"name": p["name"], "one_liner": p["one_liner"], "status": "构想", "confidence": "C", "agents": agents,
                          "monetization": {"payer": p["who_pays"], "model": "", "price_note": p["price_seen"], "alternatives": ""},
                          "productization": {"difficulty": None, "blockers": [p["risk"]] if p["risk"].strip() else []},
                          "evidence": ev, "source": {"type": "plays", "ref": topic}}
    res["trace"] = trace
    return res


CLEAN_BELOW = 90


def cleanup_candidates():
    """质量分低于 90 的生产流，以及各自的「删不删得起」信息：有验证记录、每日记录、已在运行或被设为系统自带的，默认受保护。"""
    from . import dailylog, trials
    tr = trials.load()
    out = []
    for f in listing()["flows"]:
        q = f["eval"]["quality"]
        if q["score"] >= CLEAN_BELOW:
            continue
        n_tr = sum(1 for t in tr if t["flow_id"] == f["id"])
        n_dl = len(dailylog.load(f["id"]))
        why = []
        if n_tr or n_dl:
            why.append(f"有 {n_tr} 条验证记录、{n_dl} 天每日记录，删除会一并丢掉")
        if f["status"] in ("试运行", "稳定"):
            why.append(f"状态是「{f['status']}」")
        if (f.get("source") or {}).get("type") == "system":
            why.append("平台自带的生产流")
        out.append({"id": f["id"], "name": f["name"], "status": f["status"], "score": q["score"], "grade": q["grade"],
                    "must": q["must"], "tip": q["tip"], "protected": bool(why), "why": "；".join(why)})
    return sorted(out, key=lambda x: x["score"])


def cleanup(ids):
    """一键清理：先备份 data，再删除指定的、当前质量分仍低于 90 的生产流（分数在这一刻重算，防止界面上的旧数据误删）。"""
    from . import backup
    cands = {c["id"]: c for c in cleanup_candidates()}
    todo = [i for i in (ids or []) if i in cands]
    if not todo:
        raise ValueError("没有可清理的生产流（可能已被修改，质量分已不低于 90）")
    b = backup.make()
    gone = [i for i in todo if delete(i)]
    return {"deleted": gone, "backup": b["file"], "backup_dir": b["dir"]}
