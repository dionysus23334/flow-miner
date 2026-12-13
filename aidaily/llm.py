"""DeepSeek 传输层：整个项目里唯一直接访问 DeepSeek 接口的地方。

业务代码不要从这里直接调用模型——请通过 `aidaily.harness`（智能体引擎）运行任务，引擎会负责
角色设定、工具调用、输出校验与修复、审稿、记录。这里只做三件事：读密钥、发请求（带重试）、累计 token 用量。
"""
import json
import os
import threading
import time
import urllib.error
import urllib.request

from . import config

API_URL = "https://api.deepseek.com/chat/completions"
MODEL = os.environ.get("AIDAILY_MODEL", "deepseek-chat")


def api_key():
    key = os.environ.get("DEEPSEEK_API_KEY")
    if key:
        return key
    env = config.ROOT / ".env"
    if env.exists():
        for line in env.read_text("utf-8").splitlines():
            if line.startswith("DEEPSEEK_API_KEY="):
                return line.split("=", 1)[1].strip()
    return None


USAGE = {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0}
_ulock = threading.Lock()


def reset_usage():
    with _ulock:
        USAGE.update(calls=0, prompt_tokens=0, completion_tokens=0)


def usage_snapshot():
    with _ulock:
        return dict(USAGE)


def chat_raw(messages, key, *, tools=None, json_mode=False, max_tokens=4000, temperature=0.2, timeout=120):
    """发一次对话请求，返回 (assistant 消息, 用量)。网络抖动、限流与 5xx 自动重试 3 次。"""
    body = {"model": MODEL, "temperature": temperature, "max_tokens": max_tokens, "messages": messages}
    if tools:
        body["tools"] = tools
        body["tool_choice"] = "auto"
    elif json_mode:
        body["response_format"] = {"type": "json_object"}
    data = json.dumps(body).encode("utf-8")
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(API_URL, data=data, headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                out = json.loads(resp.read())
            msg = out["choices"][0]["message"]
            usage = out.get("usage") or {}
            with _ulock:
                USAGE["calls"] += 1
                USAGE["prompt_tokens"] += usage.get("prompt_tokens", 0)
                USAGE["completion_tokens"] += usage.get("completion_tokens", 0)
            return msg, {"in": usage.get("prompt_tokens", 0), "out": usage.get("completion_tokens", 0)}
        except urllib.error.HTTPError as exc:
            last = exc
            if exc.code in (400, 401, 402, 403, 422):  # 这类错误重试没有意义
                raise
            time.sleep(2 * (attempt + 1))
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(2 * (attempt + 1))
    raise last


def enrich(items, prev_llm=None):
    """日报的中文增强（翻译 + 综述）。真正的工作由智能体引擎里的任务完成。"""
    from . import ai_tasks
    return ai_tasks.daily_enrich(items, prev_llm)
