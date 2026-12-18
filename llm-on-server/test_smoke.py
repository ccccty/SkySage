# -*- coding: utf-8 -*-
import json, os, subprocess, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PY = sys.executable
CHAT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "chat.py")

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def do_GET(self):
        if self.path.endswith("/models"):
            body = json.dumps({"data": [{"id": "deepseek-chat"}, {"id": "deepseek-reasoner"}]}).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
        else:
            self.send_response(404); self.end_headers()

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        req = json.loads(self.rfile.read(n) or b"{}")
        assert self.headers.get("Authorization", "").startswith("Bearer sk-test"), "auth header missing"
        assert "/chat/completions" in self.path
        if req.get("stream"):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for piece in ["链路", "已经", "通了。"]:
                chunk = {"choices": [{"delta": {"content": piece}}]}
                self.wfile.write(("data: " + json.dumps(chunk, ensure_ascii=False) + "\n\n").encode())
                self.wfile.flush()
            self.wfile.write(b": keep-alive\n\n")
            self.wfile.write(b"data: [DONE]\n\n")
            self.wfile.flush()
        else:
            body = json.dumps({"choices": [{"message": {"role": "assistant", "content": "非流式回包OK"}}]}).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()

env = dict(os.environ)
env.update({"LLM_BASE_URL": "http://127.0.0.1:%d/v1" % port, "LLM_API_KEY": "sk-test",
            "LLM_MODEL": "deepseek-chat", "LLM_NO_PROXY": "1", "PYTHONIOENCODING": "utf-8"})

def run(args, stdin=None):
    p = subprocess.run([PY, CHAT] + args, env=env, input=stdin,
                       capture_output=True, text=True, encoding="utf-8", timeout=60)
    return p.returncode, (p.stdout or "").strip(), (p.stderr or "").strip()

fails = 0
def check(name, cond, detail=""):
    global fails
    print(("[PASS] " if cond else "[FAIL] ") + name + ("" if cond else "  -> " + detail))
    if not cond: fails += 1

rc, out, err = run(["--list"])
check("--list", rc == 0 and "deepseek-chat" in out, out + err)

rc, out, err = run(["-p", "hi"])
check("流式单轮", rc == 0 and out.endswith("链路已经通了。"), repr(out) + err)

rc, out, err = run(["-p", "hi", "--no-stream"])
check("非流式", rc == 0 and "非流式回包OK" in out, repr(out) + err)

rc, out, err = run(["-p", "-"], stdin="READ FROM STDIN\n")
check("stdin 管道", rc == 0 and "链路已经通了。" in out, repr(out) + err)

# 交互模式：喂两轮 + /model 命令
rc, out, err = run([], stdin="第一问\n第二问\n/exit\n")
check("交互多轮", rc == 0 and out.count("链路已经通了。") == 2, repr(out[-300:]) + err)

srv.shutdown()
print()
print("RESULT:", "ALL PASS" if fails == 0 else "%d FAILED" % fails)
