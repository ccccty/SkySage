#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
零依赖 OpenAI 兼容对话客户端（DeepSeek / DSH 网关 / vLLM / Ollama / LiteLLM 通用）。
只用标准库，服务器上不需要 pip install 任何东西。

必需环境变量:
  LLM_BASE_URL   https://api.example.com/v1   或内网 http://127.0.0.1:18080/v1
  LLM_API_KEY    sk-xxxx（本地网关可留空）
可选:
  LLM_MODEL      默认 deepseek-chat
  LLM_SYSTEM     默认系统提示词
  LLM_TIMEOUT    单次请求超时秒数，默认 120
  LLM_NO_PROXY   设为 1 时忽略 http_proxy/https_proxy/all_proxy
  LLM_CA_BUNDLE  自签/企业根证书路径 (PEM)
  LLM_INSECURE   设为 1 跳过 TLS 校验（仅内网排障用）

用法:
  python3 chat.py                          # 交互模式（带上下文）
  python3 chat.py -p "用一句话解释 epoll"     # 单次回答
  dmesg | tail -50 | python3 chat.py -p -  # 管道喂数据，- 表示同时读 stdin
  python3 chat.py --list                   # 列出 /models
"""
import argparse
import json
import os
import random
import ssl
import sys
import time
import urllib.error
import urllib.request

BASE = os.environ.get("LLM_BASE_URL", "").rstrip("/")
KEY = os.environ.get("LLM_API_KEY", "")
MODEL = os.environ.get("LLM_MODEL", "deepseek-chat")
TIMEOUT = float(os.environ.get("LLM_TIMEOUT", "120"))
SYSTEM = os.environ.get("LLM_SYSTEM", "You are a helpful assistant. Answer in the user's language.")
UA = "llm-chat/1.0"


def _flag(name):
    return os.environ.get(name, "").strip().lower() in ("1", "true", "yes", "on")


def build_opener():
    handlers = []
    if _flag("LLM_NO_PROXY"):
        handlers.append(urllib.request.ProxyHandler({}))
    ctx = ssl.create_default_context()
    ca = os.environ.get("LLM_CA_BUNDLE")
    if ca:
        ctx = ssl.create_default_context(cafile=ca)
    if _flag("LLM_INSECURE"):
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    handlers.append(urllib.request.HTTPSHandler(context=ctx))
    return urllib.request.build_opener(*handlers)


OPENER = build_opener()


def die(msg):
    sys.stderr.write(str(msg) + "\n")
    raise SystemExit(1)


def _wait(err):
    if err is not None:
        try:
            ra = err.headers.get("Retry-After")
            if ra:
                return min(60.0, float(ra))
        except (AttributeError, TypeError, ValueError):
            pass
    return min(30.0, 1.5 + random.random() * 2.0)


def request(method, path, payload=None, stream=False, retries=5):
    if not BASE:
        die("缺少 LLM_BASE_URL，例如: export LLM_BASE_URL=https://api.example.com/v1")
    url = BASE + path
    data = None
    headers = {"User-Agent": UA, "Accept": "text/event-stream" if stream else "application/json"}
    if KEY:
        headers["Authorization"] = "Bearer " + KEY
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    last = "未知错误"
    for attempt in range(retries):
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            return OPENER.open(req, timeout=TIMEOUT)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")[:600]
            last = "HTTP %s: %s" % (e.code, body)
            if not (e.code in (408, 409, 425, 429) or e.code >= 500):
                die(last)
            wait = _wait(e)
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = "网络错误: %s" % (getattr(e, "reason", e),)
            wait = _wait(None)
        if attempt == retries - 1:
            break
        sys.stderr.write("[%d/%d] %s  ->  %.1fs 后重试\n" % (attempt + 1, retries, last, wait))
        time.sleep(wait)
    die(last)


def list_models():
    resp = request("GET", "/models", None, False)
    obj = json.loads(resp.read().decode("utf-8", "replace"))
    for m in obj.get("data", []):
        print(m.get("id"))


def chat(messages, model, stream=True, temperature=None, max_tokens=None, show_reasoning=False):
    payload = {"model": model, "messages": messages, "stream": stream}
    if temperature is not None:
        payload["temperature"] = temperature
    if max_tokens:
        payload["max_tokens"] = max_tokens
    resp = request("POST", "/chat/completions", payload, stream)

    if not stream:
        obj = json.loads(resp.read().decode("utf-8", "replace"))
        msg = (obj.get("choices") or [{}])[0].get("message") or {}
        if show_reasoning and msg.get("reasoning_content"):
            sys.stderr.write(msg["reasoning_content"] + "\n")
        out = msg.get("content") or ""
        print(out)
        return out

    text = []
    for raw in resp:
        line = raw.decode("utf-8", "replace").strip()
        if not line or line.startswith(":"):
            continue
        if line.startswith("data:"):
            line = line[5:].strip()
        if line == "[DONE]":
            break
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if obj.get("error"):
            die("服务端错误: " + json.dumps(obj["error"], ensure_ascii=False))
        choice = (obj.get("choices") or [{}])[0]
        delta = choice.get("delta") or {}
        rc = delta.get("reasoning_content")
        if rc and show_reasoning:
            sys.stderr.write(rc)
            sys.stderr.flush()
        piece = delta.get("content")
        if piece:
            text.append(piece)
            sys.stdout.write(piece)
            sys.stdout.flush()
    sys.stdout.write("\n")
    return "".join(text)


def trim(history, budget=40000):
    out, total = [], 0
    for m in reversed(history):
        total += len(m.get("content") or "")
        if total > budget and out:
            break
        out.append(m)
    out.reverse()
    while out and out[0].get("role") == "assistant":
        out.pop(0)
    return out


def main():
    ap = argparse.ArgumentParser(description="零依赖 OpenAI 兼容对话客户端")
    ap.add_argument("-p", "--prompt", help="单次提问；传 - 表示读取 stdin 作为上下文")
    ap.add_argument("-m", "--model", default=MODEL)
    ap.add_argument("--no-stream", action="store_true")
    ap.add_argument("--temperature", type=float, default=None)
    ap.add_argument("--max-tokens", type=int, default=None)
    ap.add_argument("--system", default=SYSTEM)
    ap.add_argument("--list", action="store_true", help="列出可用模型")
    ap.add_argument("--show-reasoning", action="store_true", help="把思维链打到 stderr")
    ap.add_argument("--save", metavar="FILE", help="把本次问答追加写入文件")
    args = ap.parse_args()

    if args.list:
        list_models()
        return

    stream = not args.no_stream
    model, sysprompt = args.model, args.system

    if args.prompt is not None:
        prompt = args.prompt
        if prompt == "-":
            prompt = sys.stdin.read()
        elif not sys.stdin.isatty():
            extra = sys.stdin.read()
            if extra.strip():
                prompt = extra + "\n\n" + prompt
        msgs = ([{"role": "system", "content": sysprompt}] if sysprompt else []) + [
            {"role": "user", "content": prompt}
        ]
        answer = chat(msgs, model, stream, args.temperature, args.max_tokens, args.show_reasoning)
        if args.save:
            with open(args.save, "a", encoding="utf-8") as f:
                f.write("## user\n%s\n\n## assistant\n%s\n\n" % (prompt, answer))
        return

    print("模型: %s    端点: %s" % (model, BASE or "(未设置)"))
    print("命令: /exit  /clear  /model <名>  /sys <提示词>  /save <文件>   (Ctrl-D 退出)")
    history = []
    while True:
        try:
            line = input("\n>>> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if not line:
            continue
        if line in ("/exit", "/quit", "/q"):
            return
        if line == "/clear":
            history.clear()
            print("[上下文已清空]")
            continue
        if line.startswith("/model "):
            model = line.split(None, 1)[1].strip()
            print("[模型]", model)
            continue
        if line.startswith("/sys "):
            sysprompt = line.split(None, 1)[1].strip()
            print("[系统提示词已更新]")
            continue
        if line.startswith("/save "):
            path = line.split(None, 1)[1].strip()
            with open(path, "a", encoding="utf-8") as f:
                for m in history:
                    f.write("## %s\n%s\n\n" % (m["role"], m["content"]))
            print("[已写入]", path)
            continue
        history.append({"role": "user", "content": line})
        msgs = ([{"role": "system", "content": sysprompt}] if sysprompt else []) + trim(history)
        answer = chat(msgs, model, stream, args.temperature, args.max_tokens, args.show_reasoning)
        history.append({"role": "assistant", "content": answer})


if __name__ == "__main__":
    main()
