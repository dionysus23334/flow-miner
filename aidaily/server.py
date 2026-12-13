"""零依赖本地 Web 服务：静态站点 + JSON API + 导出下载。"""
import json
import mimetypes
import re
import threading
import time
import traceback
import uuid
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlparse

from . import backup, config, dailylog, demand_track, demands, exporters, flows, harness, matrix, report, todos, trials, validation, weekly

_state = {"running": False, "log": [], "error": None}
_lock = threading.Lock()
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


_jobs = {}


def _run_job(jid, kind, body):
    job = _jobs[jid]
    def step(evt):
        """进度事件：字符串当作普通日志；字典里带 update 的，是对已有那一步补充结果。"""
        if isinstance(evt, str):
            evt = {"kind": "info", "text": evt[:140], "status": "ok"}
        evt = {k: v for k, v in evt.items() if k != "t0"}
        if evt.get("update"):
            for s_ in job["steps"]:
                if s_.get("id") == evt["id"]:
                    s_.update({k: v for k, v in evt.items() if k not in ("update", "id")})
                    s_["dur"] = evt.get("ms")
                    return
            return
        evt["t"] = round(time.time() - job["t0"], 1)
        job["steps"].append(evt)
    try:
        if kind == "research":
            job["result"] = demands.research(body.get("topic"), step)
        elif kind == "plays":
            job["result"] = flows.research_plays(body.get("topic"), step)
        elif kind == "clues":
            job["result"] = demands.import_clues(body.get("clues"), step)
        elif kind == "track":
            ids = [body["id"]] if body.get("id") else None
            job["result"] = demand_track.run(ids, on_step=step)
        elif kind == "demand_flow":
            job["result"] = flows.draft_from_demand(body.get("id"), step)
        elif kind == "flow_draft":
            job["result"] = flows.draft(body.get("seed") or {}, step)
        elif kind == "flow_review":
            r = flows.review(body.get("id"), step)
            if r is None:
                raise RuntimeError("没有这条生产流")
            job["result"] = r
        else:
            raise RuntimeError("未知任务类型")
        job["status"] = "done"
    except Exception as exc:  # noqa: BLE001
        job["status"], job["error"] = "error", f"{type(exc).__name__}: {exc}"[:260]


def _refresh_job():
    def log(msg):
        _state["log"].append(str(msg))
        _state["log"] = _state["log"][-40:]
    try:
        report.build_report(log=log)
        try:
            log("更新需求跟踪…")
            demand_track.run(on_step=lambda m: None)
        except Exception as exc:  # noqa: BLE001  跟踪失败不影响日报
            log(f"需求跟踪失败：{exc}")
        _state["error"] = None
    except Exception as exc:  # noqa: BLE001
        _state["error"] = f"{type(exc).__name__}: {exc}"
        log(traceback.format_exc())
    finally:
        _state["running"] = False


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(config.WEB_DIR), **kw)

    def log_message(self, fmt, *args):  # 安静一点
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")  # 本地使用：永远取最新文件与数据
        super().end_headers()

    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b""
        if not raw.strip():
            return {}
        try:
            obj = json.loads(raw)
        except Exception:  # noqa: BLE001
            raise ValueError("请求内容不是有效的 JSON") from None
        if not isinstance(obj, dict):
            raise ValueError("请求内容必须是一个 JSON 对象")
        return obj

    def _safe(self, fn):
        """数据校验失败（缺必填项、引用了不存在的对象）统一回 400 和一句中文原因，而不是让连接断掉。"""
        try:
            return fn()
        except ValueError as exc:
            return self._json({"error": str(exc)[:200]}, 400)

    def do_PUT(self):  # noqa: N802
        return self._safe(self._put)

    def _put(self):
        m = re.match(r"^/api/demands/(D-\d+)$", urlparse(self.path).path)
        if m:
            d = demands.update(m.group(1), self._body())
            return self._json(d) if d else self._json({"error": "not found"}, 404)
        m = re.match(r"^/api/flows/(F-\d+)$", urlparse(self.path).path)
        if m:
            f = flows.update(m.group(1), self._body())
            return self._json(dict(f, eval=flows.evaluate(f))) if f else self._json({"error": "not found"}, 404)
        return self._json({"error": "not found"}, 404)

    def do_DELETE(self):  # noqa: N802
        m = re.match(r"^/api/demands/(D-\d+)$", urlparse(self.path).path)
        if m:
            return self._json({"ok": True}) if demands.delete(m.group(1)) else self._json({"error": "not found"}, 404)
        m = re.match(r"^/api/dailylog/(F-\d+)/(\d{4}-\d{2}-\d{2})$", urlparse(self.path).path)
        if m:
            return self._json({"ok": True}) if dailylog.delete(m.group(1), m.group(2)) else self._json({"error": "not found"}, 404)
        m = re.match(r"^/api/trials/(T-\d+)$", urlparse(self.path).path)
        if m:
            return self._json({"ok": True}) if trials.delete(m.group(1)) else self._json({"error": "not found"}, 404)
        m = re.match(r"^/api/flows/(F-\d+)$", urlparse(self.path).path)
        if m:
            return self._json({"ok": True}) if flows.delete(m.group(1)) else self._json({"error": "not found"}, 404)
        return self._json({"error": "not found"}, 404)

    def do_GET(self):  # noqa: N802
        path = unquote(urlparse(self.path).path)
        if path == "/api/flows":
            return self._json(flows.listing())
        if path == "/api/demands":
            return self._json(demands.listing())
        if path == "/api/backups":
            return self._json(backup.listing())
        if path == "/api/dailylog":
            fid = parse_qs(urlparse(self.path).query).get("flow", [""])[0]
            f = next((x for x in flows.listing()["flows"] if x["id"] == fid), None)
            if not f:
                return self._json({"error": "not found"}, 404)
            return self._json({"entries": dailylog.load(fid), "summary": dailylog.summary(fid, f, f["eval"]), "reasons": dailylog.REASONS})
        if path == "/api/validation":
            fid = parse_qs(urlparse(self.path).query).get("flow", [""])[0]
            f = next((x for x in flows.listing()["flows"] if x["id"] == fid), None)
            if not f:
                return self._json({"error": "not found"}, 404)
            return self._json(validation.plan(f, f["trials"]["stats"], f["eval"]))
        if path == "/api/price":
            return self._json(validation.get_price())
        if path == "/api/trials":
            q = parse_qs(urlparse(self.path).query)
            return self._json({"trials": trials.load(q.get("flow", [None])[0])})
        m = re.match(r"^/api/jobs/(\w+)$", path)
        if m:
            j = _jobs.get(m.group(1))
            return self._json({"status": j["status"], "steps": j["steps"], "result": j.get("result"), "error": j.get("error"), "elapsed": round(time.time() - j["t0"])}) if j else self._json({"error": "not found"}, 404)
        if path == "/api/range":
            q = parse_qs(urlparse(self.path).query)
            r = report.merge_range(q.get("mode", [None])[0], q.get("from", [None])[0], q.get("to", [None])[0])
            return self._json(r) if r else self._json({"error": "该范围内没有日报"}, 404)
        m = re.match(r"^/api/export-range/(7d|30d|all)\.(json|md|html|pdf)$", path)
        if m:
            r = report.merge_range(m.group(1))
            if not r:
                return self._json({"error": "该范围内没有日报"}, 404)
            try:
                p, mime = exporters.export(r, m.group(2))
            except Exception as exc:  # noqa: BLE001
                return self._json({"error": str(exc)}, 500)
            data = p.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{quote(p.name)}")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return None
        if path == "/api/weekly":
            return self._json(weekly.build(period="month" if parse_qs(urlparse(self.path).query).get("period") == ["month"] else "week"))
        if path == "/api/todos":
            return self._json({"items": todos.build()})
        if path == "/api/flows/cleanup":
            return self._json({"below": flows.CLEAN_BELOW, "items": flows.cleanup_candidates()})
        if path == "/api/matrix":
            return self._json(matrix.build())
        if path == "/api/harness":
            return self._json(harness.recent())
        if path == "/api/reports":
            return self._json(report.list_reports())
        if path == "/api/status":
            return self._json({"running": _state["running"], "log": _state["log"][-12:], "error": _state["error"]})
        m = re.match(r"^/api/reports/(\d{4}-\d{2}-\d{2})$", path)
        if m:
            r = report.load_report(m.group(1))
            return self._json(r) if r else self._json({"error": "not found"}, 404)
        m = re.match(r"^/api/export/(\d{4}-\d{2}-\d{2})\.(json|md|html|pdf)$", path)
        if m:
            r = report.load_report(m.group(1))
            if not r:
                return self._json({"error": "not found"}, 404)
            try:
                p, mime = exporters.export(r, m.group(2))
            except Exception as exc:  # noqa: BLE001
                return self._json({"error": str(exc)}, 500)
            data = p.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{quote(p.name)}")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return None
        if path.startswith("/api/"):
            return self._json({"error": "not found"}, 404)
        return super().do_GET()

    def do_POST(self):  # noqa: N802
        return self._safe(self._post)

    def _post(self):
        path = urlparse(self.path).path
        if path == "/api/demands":
            return self._json(demands.create(self._body()), 201)
        if path == "/api/flows/cleanup":
            ids = self._body().get("ids")
            if not isinstance(ids, list):
                raise ValueError("ids 必须是列表")
            return self._json(flows.cleanup([str(i) for i in ids]))
        if path == "/api/jobs":
            body = self._body()
            while len(_jobs) > 30:                      # 只淘汰最老的「已结束」任务，进行中的不能丢
                old = next((k for k, v in _jobs.items() if v["status"] != "running"), None)
                if old is None:
                    break
                _jobs.pop(old)
            jid = uuid.uuid4().hex[:10]
            _jobs[jid] = {"status": "running", "steps": [], "t0": time.time(), "kind": body.get("kind")}
            threading.Thread(target=_run_job, args=(jid, body.get("kind"), body), daemon=True).start()
            return self._json({"id": jid})
        if path == "/api/backups":
            try:
                return self._json(backup.make(), 201)
            except Exception as exc:  # noqa: BLE001
                return self._json({"error": f"{type(exc).__name__}: {exc}"[:240]}, 500)
        if path == "/api/trials":
            try:
                return self._json(trials.add(self._body()), 201)
            except ValueError as exc:
                return self._json({"error": str(exc)}, 400)
        if path == "/api/dailylog":
            try:
                return self._json(dailylog.upsert(self._body()), 201)
            except ValueError as exc:
                return self._json({"error": str(exc)}, 400)
        m = re.match(r"^/api/flows/(F-\d+)/rollup-dailylog$", path)
        if m:
            try:
                return self._json(dailylog.rollup(m.group(1), (self._body() or {}).get("dates")), 201)
            except ValueError as exc:
                return self._json({"error": str(exc)}, 400)
        if path == "/api/price":
            try:
                return self._json(validation.set_price(self._body()))
            except ValueError as exc:
                return self._json({"error": str(exc)}, 400)
        m = re.match(r"^/api/flows/(F-\d+)/import-runs$", path)
        if m:
            return self._json({"imported": validation.import_runs(m.group(1))})
        m = re.match(r"^/api/flows/(F-\d+)/apply-trials$", path)
        if m:
            r = trials.apply_to_flow(m.group(1))
            return self._json(r) if r else self._json({"error": "not found"}, 404)
        if path == "/api/flows":
            f = flows.create(self._body())
            return self._json(dict(f, eval=flows.evaluate(f)), 201)
        m = re.match(r"^/api/flows/(F-\d+)/review$", path)
        if m:
            try:
                r = flows.review(m.group(1))
                return self._json(r) if r else self._json({"error": "not found"}, 404)
            except Exception as exc:  # noqa: BLE001
                return self._json({"error": f"{type(exc).__name__}: {exc}"[:240]}, 400)
        if path == "/api/flows/draft":
            try:
                return self._json(flows.draft(self._body().get("seed") or {}))
            except Exception as exc:  # noqa: BLE001
                return self._json({"error": f"{type(exc).__name__}: {exc}"[:240]}, 400)
        if urlparse(self.path).path == "/api/refresh":
            with _lock:
                if not _state["running"]:
                    _state.update(running=True, log=[], error=None)
                    threading.Thread(target=_refresh_job, daemon=True).start()
            return self._json({"running": True})
        return self._json({"error": "not found"}, 404)


def serve(port=None, host="127.0.0.1"):
    mimetypes.add_type("text/javascript", ".js")
    port = port or config.SERVER_PORT
    httpd = ThreadingHTTPServer((host, port), Handler)
    print(f"AI 日报平台已启动：http://{host}:{port}")
    httpd.serve_forever()
