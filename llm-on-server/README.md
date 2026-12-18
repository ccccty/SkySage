# 服务器有网 / 跳板机没网 时，怎么在服务器里用大模型

结论先说：**这跟跳板机有没有网没关系**。跳板机只是 SSH 中转，你要解决的是「服务器到 API 端点这段路怎么走」。
先判定你的 DSH API 属于哪一类，再照对应方案做。

## 0. 先分清三种情况

| 情况 | 特征 | 走哪套 |
|---|---|---|
| A 公网 HTTPS 端点 + key | 形如 `https://xxx.com/v1`，浏览器能打开 | 方案 A：服务器直连 |
| B 端点只在你本机 / 公司内网 | DSH 本地网关 `127.0.0.1:63653`、`10.x.x.x`、`192.168.x.x` | 方案 B：反向隧道 |
| C 服务器「有网」其实是走代理 | yum/apt 能装包，但 curl 直连 API 域名超时 | 方案 C：配 HTTPS_PROXY |

## 1. 三步判定（在服务器上跑）

```bash
unset http_proxy https_proxy all_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY
export LLM_API_KEY=sk-xxxxxx

getent hosts api.example.com                        # 1) DNS
curl -sS -m 15 -o /dev/null -w 'code=%{http_code} connect=%{time_connect}s tls=%{time_appconnect}s\n' \
     https://api.example.com/v1/models -H "Authorization: Bearer $LLM_API_KEY"   # 2) TCP/TLS/鉴权
```

判读：

- `code=200` → 方案 A。
- `code=401/403` → 网络完全通，只是 key 或地址写错。
- 连不上 / `code=000` / 卡在 DNS → 方案 B（够不到该地址）或方案 C（只能走代理出网）。
- `getent` 就失败 → 先修 `/etc/resolv.conf`。

## 2. 方案 A：服务器直连（最常见）

把 `chat.py` 和 `bootstrap.sh` 传到服务器同一目录：

```bash
scp -J root@JUMP_HOST chat.py bootstrap.sh ops@SERVER_IP:~/llm-on-server/
```

服务器上执行：

```bash
cd ~/llm-on-server
export LLM_BASE_URL=https://api.example.com/v1
export LLM_API_KEY=sk-xxxxxx
bash bootstrap.sh
```

它会依次做：环境变量检查 → 代理变量检查 → DNS → HTTPS/鉴权探测 → 缺 python3 才装 → 把 `chat.py` 装成 `~/bin/llm` → 凭据写进 `~/llm-env.sh`(600) 并挂到 `~/.bashrc` → 冒烟测试。

之后日常：

```bash
source ~/llm-env.sh
llm                                  # 交互多轮，带上下文
llm -p "解释这段报错"                 # 单次
tail -200 /var/log/messages | llm -p -   # 日志丢给模型看（- 表示读 stdin）
llm --list                           # 看模型名
```

**关键点**：`chat.py` 只用标准库（`urllib` + 手写 SSE 解析），不需要 `pip install`，所以在没有内网 PyPI 镜像、pip 不可用的服务器上照样能跑。内置 429/5xx 指数退避重试、`Retry-After` 支持、`LLM_CA_BUNDLE` 企业根证书、`LLM_NO_PROXY` 隔离代理变量、`reasoning_content` 思维链流。

想用现成 CLI 的话（服务器上装 Node 之后）：

```bash
npm i -g @openai/codex        # 或 aichat / mods / aider，凡支持 OpenAI 兼容 base_url 的都能接
# 单文件二进制示例（免 npm）:
curl -fLo /usr/local/bin/mods https://github.com/charmbracelet/mods/releases/latest/download/mods_Linux_x86_64
chmod +x /usr/local/bin/mods
```

长期任务用 `tmux` 或 `nohup` 挂着，别把 SSH 前台占死。

## 3. 方案 B：反向隧道（API 只在你本机或你的内网）

原理：SSH 反向转发。你在本地 Windows 开一条通道，让服务器的 `127.0.0.1:18080` 实际连回你本机的 `127.0.0.1:63653`。流量在已建立的 SSH 连接里走，**跳板机有没有外网完全不影响**。

本地 Windows（PowerShell）：

```powershell
pwsh -File tunnel.ps1 -Jump root@JUMP_HOST -Server ops@SERVER_IP
# 网关在别的地址/端口：
pwsh -File tunnel.ps1 -Jump root@JUMP_HOST -Server ops@SERVER_IP -ApiHost 10.1.1.8 -ApiPort 8000
```

服务器上：

```bash
export LLM_BASE_URL=http://127.0.0.1:18080/v1
export LLM_API_KEY=sk-xxxxxx
llm -p "通了就说 ok"
```

注意点：

1. 没开 `GatewayPorts`，服务器端只在 `127.0.0.1` 监听，同机其他用户扫不到。
2. 断线自动重连（5 秒），但本机休眠/断网就断；长任务建议 `tmux` + 客户端自带重试。
3. 想更稳：服务器装 `autossh` 反向连你（需你这侧有可达地址），或本地用 `nssm` 把 ssh 注册成开机服务。
4. 要让服务器**整机**借你本机出网（不只是调 API）：加 `-Socks`，服务器上 `export HTTPS_PROXY=socks5h://127.0.0.1:1080`。

## 4. 方案 C：服务器只能走代理出网

```bash
export HTTPS_PROXY=http://PROXY_HOST:PORT
export HTTP_PROXY=http://PROXY_HOST:PORT
export NO_PROXY=127.0.0.1,localhost,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16
```

写进 `~/llm-env.sh` 一劳永逸。企业代理做了 TLS 中间人时给根证书：

```bash
export LLM_CA_BUNDLE=/etc/pki/ca-trust/source/anchors/corp-root.pem
```

排障期可临时 `export LLM_INSECURE=1`（`chat.py` 支持），通完记得去掉。

## 5. 可选：key 收在一处（多客户端共用）

```bash
docker run -d --name litellm -p 127.0.0.1:4000:4000 \
  -e OPENAI_API_BASE=https://api.example.com/v1 \
  -e OPENAI_API_KEY=sk-xxxxxx \
  ghcr.io/berriai/litellm:main-latest
# 所有客户端统一指向 http://127.0.0.1:4000/v1
```

好处：一处限流/记日志/换模型别名；小规模单机用不着。

## 6. 常见坑

1. **跳板机没网不影响 SSH 隧道**——隧道走已建立的 SSH 连接，别在这上面耗时间。
2. 「服务器有网」常常只是 yum/apt 源可达，外网 API 域名仍被策略拦。用 `curl -v` 看卡在 DNS 还是 TLS 握手。
3. 代理变量会把 `127.0.0.1` 也代理掉，导致方案 B 明明通了却连不上 → `export LLM_NO_PROXY=1`，或把 `127.0.0.1,localhost` 加进 `no_proxy`。
4. 老系统 openssl 低于 1.0.2 可能握手失败：`openssl s_client -connect host:443 -servername host`。
5. 流式输出中途断：调大 `LLM_TIMEOUT`，隧道加 `ServerAliveInterval`（脚本已带）。
6. key 别写进 `/etc/profile`：`~/llm-env.sh` 用 `chmod 600`。
7. 别在跳板机上装任何东西——那不是你的工作节点。

## 7. 验收清单

```bash
getent hosts api.example.com                                                   # 有 A 记录
curl -sS -o /dev/null -w '%{http_code}\n' "$LLM_BASE_URL/models" -H "Authorization: Bearer $LLM_API_KEY"   # 200
llm --list                                                                     # 看得到模型名
llm -p "回复 pong"                                                             # 有流式回答
llm                                                                            # 交互多轮上下文正常
```

五条全过即可正常使用。

## 8. 交付物清单与自测

| 文件 | 作用 |
|---|---|
| `chat.py` | 零依赖流式客户端（可用 `llm -p` 单发，也可交互多轮；支持 stdin 管道） |
| `bootstrap.sh` | 服务器上一条命令完成探测 + 安装 + 冒烟测试 |
| `tunnel.ps1` | 本地 Windows 反向隧道（`-Socks` 可让服务器整机借道） |
| `test_smoke.py` | 用内置 mock 服务端验证 `chat.py` 五种调用方式，全绿再上生产 |
| `test_bootstrap.sh` | 用假 python3 验证 `bootstrap.sh` 控制流与产物（不联网） |

在任意装有 python3 的机器上跑自测：

```bash
python3 test_smoke.py      # 期望 RESULT: ALL PASS
```

已验证：`--list`、流式、非流式、stdin 管道、交互多轮；`bootstrap.sh` 的 6 个阶段全部按预期分支（含 DNS 失败/curl 失败/HTTP 401/404 四类判读）。
