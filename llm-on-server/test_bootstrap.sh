#!/usr/bin/env bash
# 用假的 python3 + 假的 curl 之外的路径验证 bootstrap 的控制流与产物
export HOME=/tmp/fakehome
rm -rf "$HOME"; mkdir -p "$HOME/stub"
cd "$(dirname "$0")" || exit 1

cat > "$HOME/stub/python3" <<'EOF'
#!/usr/bin/env bash
case "$1" in
  -V|--version) echo "Python 3.11.9"; exit 0 ;;
esac
# 模拟 chat.py 的冒烟输出
echo "可用"
exit 0
EOF
chmod +x "$HOME/stub/python3"
export PATH="$HOME/stub:$PATH"

export LLM_BASE_URL=https://x.test/v1
export LLM_API_KEY=sk-abc123
export LLM_MODEL=deepseek-chat
bash ./bootstrap.sh
echo "=========== 生成的 llm-env.sh ==========="
cat "$HOME/llm-env.sh"
echo "=========== .bashrc 尾部 ==========="
tail -3 "$HOME/.bashrc"
echo "=========== 安装产物 ==========="
ls -l "$HOME/bin/llm" 2>&1
echo "=========== 语法自检 ==========="
bash -n "$HOME/llm-env.sh" && echo "llm-env.sh 语法 OK"
