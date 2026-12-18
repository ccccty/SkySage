<#
  本地 Windows 上执行：把「服务器 127.0.0.1:RemotePort」反向隧道到「本机 ApiHost:ApiPort」。
  场景：LLM API 只监听你本机（如 DSH 本地网关 127.0.0.1:63653）或只在你所在内网可达，
        而服务器自己有网但够不到那个地址。跳板机没网不影响——隧道跑在 SSH 连接里。

  用法示例：
    pwsh -File tunnel.ps1 -Jump root@1.2.3.4 -Server ops@10.0.0.5
    pwsh -File tunnel.ps1 -Jump root@1.2.3.4 -Server ops@10.0.0.5 -ApiHost 10.1.1.8 -ApiPort 8000 -RemotePort 18080
    pwsh -File tunnel.ps1 -Jump root@1.2.3.4 -Server ops@10.0.0.5 -Socks   # 额外开 SOCKS5

  服务器侧随后：
    export LLM_BASE_URL=http://127.0.0.1:18080/v1
    export HTTPS_PROXY=socks5h://127.0.0.1:1080     # 仅在 -Socks 时需要
#>
param(
  [Parameter(Mandatory=$true)][string]$Jump,
  [Parameter(Mandatory=$true)][string]$Server,
  [int]$RemotePort = 18080,
  [string]$ApiHost = "127.0.0.1",
  [int]$ApiPort = 63653,
  [int]$SocksPort = 1080,
  [switch]$Socks,
  [switch]$Once
)

if (-not (Get-Command ssh -ErrorAction SilentlyContinue)) {
  Write-Error "找不到 ssh.exe，先装 OpenSSH Client（设置 - 可选功能 - OpenSSH 客户端）"
  exit 1
}

$fwd = "127.0.0.1:{0}:{1}:{2}" -f $RemotePort, $ApiHost, $ApiPort
$sshArgs = @(
  "-N", "-T",
  "-o", "ServerAliveInterval=30",
  "-o", "ServerAliveCountMax=3",
  "-o", "ExitOnForwardFailure=yes",
  "-o", "TCPKeepAlive=yes",
  "-J", $Jump,
  $Server,
  "-R", $fwd
)
if ($Socks) { $sshArgs += @("-R", ("127.0.0.1:{0}" -f $SocksPort)) }

Write-Host ("隧道: 服务器 127.0.0.1:{0}  ->  本机 {1}:{2}" -f $RemotePort, $ApiHost, $ApiPort) -ForegroundColor Cyan
if ($Socks) { Write-Host ("SOCKS: 服务器 127.0.0.1:{0}  ->  本机网络" -f $SocksPort) -ForegroundColor Cyan }
Write-Host ("服务器侧: export LLM_BASE_URL=http://127.0.0.1:{0}/v1" -f $RemotePort) -ForegroundColor DarkGray
Write-Host "保持本窗口别关；Ctrl-C 结束。" -ForegroundColor DarkGray

while ($true) {
  ssh @sshArgs
  if ($Once) { break }
  Write-Warning ("ssh 断开（退出码 {0}），5 秒后重连…" -f $LASTEXITCODE)
  Start-Sleep -Seconds 5
}
