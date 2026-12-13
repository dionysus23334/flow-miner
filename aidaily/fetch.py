"""零依赖 RSS / Atom 抓取与解析。"""
import html
import re
import shutil
import ssl
import subprocess
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from . import config

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def _ssl_ctx():
    ctx = ssl.create_default_context()
    try:  # macOS 自带 Python 有时缺根证书，尝试 certifi
        import certifi  # type: ignore
        ctx.load_verify_locations(certifi.where())
    except Exception:
        pass
    return ctx


def clean_text(raw, limit=None):
    if not raw:
        return ""
    text = html.unescape(_TAG_RE.sub(" ", raw)).replace("\u2011", "-").replace("\u2010", "-")
    text = _WS_RE.sub(" ", text).strip()
    if limit and len(text) > limit:
        cut = text[:limit]
        sp = cut.rfind(" ")
        text = (cut[:sp] if sp > limit * 0.6 else cut).rstrip(",.;: ") + "…"
    return text


def parse_date(value):
    if not value:
        return None
    value = value.strip()
    try:
        dt = parsedate_to_datetime(value)
    except Exception:
        dt = None
    if dt is None:
        v = value.replace("Z", "+00:00")
        for fmt in (None, "%Y-%m-%dT%H:%M:%S.%f%z", "%Y-%m-%d %H:%M:%S%z", "%Y-%m-%d"):
            try:
                dt = datetime.fromisoformat(v) if fmt is None else datetime.strptime(v, fmt)
                break
            except Exception:
                continue
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _local(tag):
    return tag.rsplit("}", 1)[-1].lower()


def _child_text(el, *names):
    for child in el:
        if _local(child.tag) in names and (child.text or "").strip():
            return child.text.strip()
    return ""


def _link(el):
    for child in el:
        if _local(child.tag) == "link":
            href = child.attrib.get("href")
            rel = child.attrib.get("rel", "alternate")
            if href and rel == "alternate":
                return href.strip()
            if not href and (child.text or "").strip():
                return child.text.strip()
    for child in el:
        if _local(child.tag) == "link" and child.attrib.get("href"):
            return child.attrib["href"].strip()
    return _child_text(el, "guid", "id")


_BAD_XML_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_ENTITY_RE = re.compile(r"&([a-zA-Z][a-zA-Z0-9]*);")
_XML_ENTITIES = {"amp", "lt", "gt", "quot", "apos"}


def _sanitize(data):
    """修复常见不规范 feed：控制字符、HTML 命名实体、裸 &。"""
    text = data.decode("utf-8", errors="replace")
    text = _BAD_XML_CHARS.sub("", text)

    def ent(m):
        name = m.group(1)
        if name in _XML_ENTITIES:
            return m.group(0)
        ch = html.unescape(m.group(0))
        return f"&#{ord(ch)};" if len(ch) == 1 else ""
    text = _ENTITY_RE.sub(ent, text)
    text = re.sub(r"&(?!#?\w+;)", "&amp;", text)
    text = re.sub(r"^<\?xml[^>]*\?>", "", text.lstrip("﻿ \r\n"))
    return text.encode("utf-8")


_IMG_RE = re.compile(r"<img[^>]+src=[\"']([^\"']+)[\"']", re.I)
_BAD_IMG = ("pixel", "tracking", "feedburner", "avatar", "emoji", "1x1", "gravatar", ".svg", "logo")


def _image(el, base):
    """从 media:thumbnail / media:content / enclosure / 正文 <img> 中取首图。"""
    from urllib.parse import urljoin
    cands = []
    for ch in el.iter():
        name = _local(ch.tag)
        if name in ("thumbnail", "content") and ch.attrib.get("url"):
            if name == "thumbnail" or "image" in ch.attrib.get("type", "image") or ch.attrib.get("medium") == "image":
                cands.append(ch.attrib["url"])
        elif name == "enclosure" and "image" in ch.attrib.get("type", "") and ch.attrib.get("url"):
            cands.append(ch.attrib["url"])
    for ch in el:
        if _local(ch.tag) in ("description", "summary", "content", "encoded") and ch.text:
            m = _IMG_RE.search(ch.text) or _IMG_RE.search(html.unescape(ch.text))
            if m:
                cands.append(m.group(1))
    for u in cands:
        u = urljoin(base, html.unescape(u.strip()))
        if u.startswith("http") and not any(b in u.lower() for b in _BAD_IMG):
            return u
    return None


def parse_feed(data):
    if not data or not data.strip():
        raise ValueError("返回了空内容")
    head = data[:600].lower()
    if b"<html" in head or b"<!doctype html" in head:
        raise ValueError("返回的是网页而非 RSS（可能被反爬拦截）")
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        root = ET.fromstring(_sanitize(data))
    entries = [e for e in root.iter() if _local(e.tag) in ("item", "entry")]
    out = []
    for e in entries:
        title = clean_text(_child_text(e, "title"))
        link = _link(e)
        if not title or not link:
            continue
        summary_raw = _child_text(e, "description", "summary", "content", "encoded")
        published = parse_date(_child_text(e, "pubdate", "published", "updated", "date", "issued"))
        out.append({"title": title, "url": link, "summary": clean_text(summary_raw, 320), "published": published,
                    "image": _image(e, link)})
    return out


def _download(url):
    req = urllib.request.Request(url, headers={"User-Agent": config.USER_AGENT,
                                               "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*"})
    try:
        with urllib.request.urlopen(req, timeout=20, context=_ssl_ctx()) as resp:
            return resp.read()
    except (urllib.error.URLError, ssl.SSLError, ConnectionError):
        # 系统 Python 的 TLS 栈较旧，部分站点握手失败时改用系统 curl
        if not shutil.which("curl"):
            raise
        out = subprocess.run(["curl", "-sSfL", "--max-time", "25", "-A", config.USER_AGENT, url],
                             capture_output=True, timeout=30)
        if out.returncode != 0:
            raise RuntimeError(out.stderr.decode("utf-8", "replace").strip()[:160])
        return out.stdout


def fetch_source(src, retries=1):
    started = time.time()
    last_err = None
    for attempt in range(retries + 1):
        try:
            items = parse_feed(_download(src["url"]))
            return {"source": src, "items": items, "error": None, "elapsed": round(time.time() - started, 2)}
        except Exception as exc:  # noqa: BLE001
            last_err = f"{type(exc).__name__}: {exc}"[:200]
            time.sleep(1.0)
    return {"source": src, "items": [], "error": last_err, "elapsed": round(time.time() - started, 2)}


def fetch_all(sources=None, workers=20):
    sources = sources or config.SOURCES
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(fetch_source, sources))
    # 并发时个别站点会偶发返回空包：失败的信源在其余完成后串行再试一次
    for n, r in enumerate(results):
        if r["error"]:
            time.sleep(2)
            retry = fetch_source(r["source"], retries=1)
            if not retry["error"]:
                results[n] = retry
    return results


_OG_RE = re.compile(r"""<meta[^>]+(?:property|name)=["'](?:og:image|twitter:image)["'][^>]*content=["']([^"']+)["']|<meta[^>]+content=["']([^"']+)["'][^>]+(?:property|name)=["'](?:og:image|twitter:image)["']""", re.I)


def og_image(url):
    """读取文章页前 120KB，取 og:image；失败返回 None。"""
    from urllib.parse import urljoin
    try:
        req = urllib.request.Request(url, headers={"User-Agent": config.USER_AGENT})
        with urllib.request.urlopen(req, timeout=8, context=_ssl_ctx()) as resp:
            head = resp.read(120000).decode("utf-8", "replace")
        m = _OG_RE.search(head)
        if m:
            u = urljoin(url, html.unescape(m.group(1) or m.group(2)))
            if u.startswith("http") and not any(b in u.lower() for b in _BAD_IMG):
                return u
    except Exception:  # noqa: BLE001
        pass
    return None


def fill_images(items, limit=22):
    todo = [i for i in items if not i.get("image") and not i.get("_img_checked") and i["source"]["type"] != "research"][:limit]
    with ThreadPoolExecutor(max_workers=16) as pool:
        for it, img in zip(todo, pool.map(lambda x: og_image(x["url"]), todo)):
            it["_img_checked"] = True
            if img:
                it["image"] = img
