"""联网状态探测：离线时让所有联网功能快速跳过，而不是各自等超时。"""
import socket
import threading
import time

_state = {"t": 0.0, "ok": True}
_lock = threading.Lock()


def is_online(ttl=30):
    """3 秒内能解析并连上公共服务就算在线；结果缓存 ttl 秒。"""
    with _lock:
        if time.time() - _state["t"] < ttl:
            return _state["ok"]
    ok = False
    for host in ("hn.algolia.com", "api.github.com", "api.deepseek.com"):
        try:
            socket.create_connection((socket.gethostbyname(host), 443), timeout=3).close()
            ok = True
            break
        except OSError:
            continue
    with _lock:
        _state.update(t=time.time(), ok=ok)
    return ok
