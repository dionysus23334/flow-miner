#!/usr/bin/env python3
"""自检：不联网、不调用模型，几秒内检查项目是否健康。改动之后、交付之前都应该跑一遍。

  python3 scripts/selfcheck.py
检查：Python 语法 · 数据文件能解析 · 数据之间的引用没有断 · 本地服务的各个接口都能正常返回 · 前端文件齐全。
"""
import http.client
import json
import py_compile
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
results = []


def check(name, ok, detail=""):
    results.append((ok, name, detail))
    print(("  ✓ " if ok else "  ✗ ") + name + (f"  —— {detail}" if detail and not ok else ""))


print("语法")
for p in sorted((ROOT / "aidaily").glob("*.py")) + [ROOT / "run.py"] + sorted((ROOT / "scripts").glob("*.py")):
    try:
        py_compile.compile(str(p), doraise=True)
        check(p.relative_to(ROOT).as_posix(), True)
    except py_compile.PyCompileError as e:
        check(p.relative_to(ROOT).as_posix(), False, str(e)[:120])

print("数据")
data = {}
for name in ("flows.json", "demands.json", "trials.json", "daily_log.json", "github_history.json", "demand_history.json", "cache.json"):
    p = ROOT / "data" / name
    if not p.exists():
        check(name, True, "不存在（首次使用时正常）")
        continue
    try:
        data[name] = json.loads(p.read_text("utf-8"))
        check(name, True)
    except Exception as e:  # noqa: BLE001
        check(name, False, str(e)[:100])
reports = sorted((ROOT / "data" / "reports").glob("*.json"))
check(f"日报 {len(reports)} 期", bool(reports), "还没有任何日报，先运行 python3 run.py fetch")
for p in reports[-2:]:
    try:
        r = json.loads(p.read_text("utf-8"))
        miss = [k for k in ("date", "summary", "analysis", "items", "sources") if k not in r]
        check(f"{p.name} 结构完整", not miss, f"缺 {miss}")
    except Exception as e:  # noqa: BLE001
        check(p.name, False, str(e)[:100])

print("引用")
dem_ids = {d["id"] for d in data.get("demands.json", {}).get("demands", [])}
for f in data.get("flows.json", {}).get("flows", []):
    bad = [x for x in f["demand_links"] if x not in dem_ids]
    check(f"{f['id']} 挂靠的需求都存在", not bad, f"不存在：{bad}")
    check(f"{f['id']} 至少有一个角色", bool(f["agents"]))
for d in data.get("demands.json", {}).get("demands", []):
    check(f"{d['id']} 有来源", bool(d["sources"]))
flow_ids = {f["id"] for f in data.get("flows.json", {}).get("flows", [])}
orph = [t["id"] for t in data.get("trials.json", {}).get("trials", []) if t["flow_id"] not in flow_ids]
check("验证记录都挂在存在的生产流上", not orph, f"孤立记录：{orph}")
orph = [e["date"] for e in data.get("daily_log.json", {}).get("entries", []) if e["flow_id"] not in flow_ids]
check("每日记录都挂在存在的生产流上", not orph, f"孤立记录：{orph}")

print("接口")
from aidaily import config, server  # noqa: E402

httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
port = httpd.server_address[1]
threading.Thread(target=httpd.serve_forever, daemon=True).start()


def get(path):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    c.request("GET", path)
    r = c.getresponse()
    body = r.read()
    return r.status, body


date = reports[-1].stem if reports else ""
for path in ["/", "/app.js", "/styles.css", "/api/reports", f"/api/reports/{date}", "/api/flows", "/api/demands", "/api/matrix", "/api/weekly", "/api/harness", "/api/trials", "/api/backups", "/api/status"]:
    if "/api/reports/" in path and not date:
        continue
    try:
        st, body = get(path)
        ok = st == 200
        if path.startswith("/api/"):
            json.loads(body)
        check(f"GET {path}", ok, f"状态 {st}")
    except Exception as e:  # noqa: BLE001
        check(f"GET {path}", False, f"{type(e).__name__}: {e}"[:120])
httpd.shutdown()

print("前端")
for f in ("index.html", "app.js", "styles.css", "cube.js", "icons.js"):
    check(f"web/{f}", (config.WEB_DIR / f).exists())
css = (config.WEB_DIR / "styles.css").read_text("utf-8")
check("CSS 花括号配对", css.count("{") == css.count("}"), f"{css.count('{')} 对 {css.count('}')}")

bad = [n for ok, n, _ in results if not ok]
print(f"\n{'全部通过' if not bad else '有 ' + str(len(bad)) + ' 项未通过：' + '、'.join(bad)}（共 {len(results)} 项）")
sys.exit(1 if bad else 0)
