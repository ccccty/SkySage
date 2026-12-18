#!/usr/bin/env bash
# 在目标 Linux 服务器上一次性装好 LLM 客户端并自检（不需要 root、不需要 pip 联网）。
# 用法：把 bootstrap.sh 和 chat.py 放同一目录，然后
#   export LLM_BASE_URL=https://your-gateway.example.com/v1
#   export LLM_API_KEY=sk-xxxxxxxx
#   bash bootstrap.sh
set -o pipefail

ok()   { printf '\033[32m[ OK ]\033[0m %s\n' "$*"; }
warn() { printf '\033[33m[WARN]\033[0m %s\n' "$*"; }
err()  { printf '\033[31m[FAIL]\033[0m %s\n' "$*"; }

echo "== 0. 环境变量 =="
if [ -z "$LLM_BASE_URL" ]; then err "未设置 LLM_BASE_URL"; exit 1; fi
ok "LLM_BASE_URL=$LLM_BASE_URL"
if [ -z "$LLM_API_KEY" ]; then warn "未设置 LLM_API_KEY（本地网关可忽略）"; else ok "LLM_API_KEY 已设置"; fi
MODEL="$LLM_MODEL"; if [ -z "$MODEL" ]; then MODEL=deepseek-chat; fi
ok "LLM_MODEL=$MODEL"

echo "== 1. 代理环境变量检查 =="
PROXYENV="$(env | grep -iE '^(http_proxy|https_proxy|all_proxy|no_proxy)=' || true)"
if [ -n "$PROXYENV" ]; then
  warn "检测到代理环境变量（本地地址也会被代理，必要时 export LLM_NO_PROXY=1）:"
  printf '%s\n' "$PROXYENV" | sed 's/^/       /'
else
  ok "未设置代理环境变量"
fi

echo "== 2. DNS =="
HOST="$(printf '%s' "$LLM_BASE_URL" | sed -E 's#^[a-zA-Z]+://##; s#^[^/]*@##; s#[:/].*$##')"
if getent hosts "$HOST" >/dev/null 2>&1; then
  ok "解析成功: $(getent hosts "$HOST" | head -1)"
else
  err "DNS 解析失败: $HOST （检查 /etc/resolv.conf，或改用 IP 直连）"
fi

NET_OK=0
echo "== 3. HTTPS 可达性 + 鉴权 =="
CODE="$(curl -sS -m 15 -o /tmp/llm_models.json -w '%{http_code} connect=%{time_connect}s tls=%{time_appconnect}s' "$LLM_BASE_URL/models" -H "Authorization: Bearer $LLM_API_KEY" 2>/tmp/llm_curl.err)"
RC=$?
if [ $RC -ne 0 ]; then
  err "curl 失败: $(cat /tmp/llm_curl.err)"
  warn "若服务器只能经公司代理出网: export HTTPS_PROXY=http://PROXY_HOST:PORT 后重跑"
else
  echo "  $CODE"
  case "$CODE" in
    200*) NET_OK=1; ok "端点可用，模型列表前 300 字节:"; head -c 300 /tmp/llm_models.json; echo ;;
    401*|403*) err "网络通但鉴权失败，检查 LLM_API_KEY" ;;
    404*) NET_OK=1; warn "网络通，但 /models 不存在（部分网关不实现，可继续）" ;;
    *) warn "HTTP $CODE，可能被 WAF 或网关策略拦" ;;
  esac
fi

echo "== 4. Python =="
PY=""
for c in python3 python; do
  if command -v "$c" >/dev/null 2>&1; then PY="$(command -v "$c")"; break; fi
done
if [ -z "$PY" ]; then
  err "没找到 python3，尝试用包管理器安装"
  if command -v apt-get >/dev/null 2>&1; then sudo apt-get install -y python3 || true
  elif command -v dnf >/dev/null 2>&1; then sudo dnf install -y python3 || true
  elif command -v yum >/dev/null 2>&1; then sudo yum install -y python3 || true; fi
  PY="$(command -v python3 || true)"
fi
if [ -n "$PY" ]; then ok "$PY ($($PY -V 2>&1))"; else err "python3 仍不可用，改用纯 curl 方式"; exit 1; fi

echo "== 5. 安装客户端 =="
SRC="$(cd "$(dirname "$0")" && pwd)/chat.py"
if [ ! -f "$SRC" ]; then err "同目录下找不到 chat.py"; exit 1; fi
mkdir -p "$HOME/bin"
install -m 0755 "$SRC" "$HOME/bin/llm"
ok "已安装 -> $HOME/bin/llm"

ENVF="$HOME/llm-env.sh"
umask 077
{
  printf 'export LLM_BASE_URL=%s\n' "'$LLM_BASE_URL'"
  printf 'export LLM_API_KEY=%s\n' "'$LLM_API_KEY'"
  printf 'export LLM_MODEL=%s\n' "'$MODEL'"
  printf 'export LLM_TIMEOUT="${LLM_TIMEOUT:-120}"\n'
  printf 'export LLM_NO_PROXY="${LLM_NO_PROXY:-0}"\n'
  printf 'export PATH="$HOME/bin:$PATH"\n'
} > "$ENVF"
chmod 600 "$ENVF"
ok "凭据已写入 $ENVF (600)"
if grep -q 'llm-env.sh' "$HOME/.bashrc" 2>/dev/null; then
  ok "~/.bashrc 已包含 llm-env.sh"
else
  printf '\n# LLM 客户端环境\n[ -f "$HOME/llm-env.sh" ] && . "$HOME/llm-env.sh"\n' >> "$HOME/.bashrc"
  ok "已追加 source 到 ~/.bashrc"
fi

echo "== 6. 冒烟测试 =="
if LLM_BASE_URL="$LLM_BASE_URL" LLM_API_KEY="$LLM_API_KEY" LLM_MODEL="$MODEL" "$PY" "$HOME/bin/llm" -p "只回复两个字：可用"; then
  echo
  if [ "$NET_OK" = "1" ]; then
    ok "链路打通。新开终端或执行: source ~/llm-env.sh"
  else
    warn "客户端可运行，但第 3 步网络探测没通过——先解决服务器到端点的通路再使用"
  fi
else
  err "冒烟测试失败：回第 3 步看网络，或确认模型名在 /models 列表里"
fi
