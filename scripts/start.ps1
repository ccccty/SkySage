param([int]$Port = 8600, [switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonPath = Join-Path $projectRoot '.venv\Scripts\python.exe'
$runtimePath = Join-Path $projectRoot 'runtime'
$frontendPath = Join-Path $projectRoot 'apps\web\dist\index.html'
if (-not (Test-Path -LiteralPath $pythonPath)) { throw 'Missing .venv. Run setup first; see docs/RUNBOOK.md.' }
if (-not (Test-Path -LiteralPath $frontendPath)) { throw 'Frontend build missing. See docs/RUNBOOK.md.' }
New-Item -ItemType Directory -Path $runtimePath -Force | Out-Null
$url = "http://127.0.0.1:$Port"
try {
    $health = Invoke-RestMethod -Uri "$url/api/v1/health" -TimeoutSec 2
    if ($health.runtime_path -ne $runtimePath) { throw 'Port belongs to another service.' }
    if (-not $NoBrowser) { Start-Process $url }
    Write-Output "Ready: $url"
    exit 0
} catch { }
$existing = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($existing) { throw "Port $Port is in use. Use -Port with another number." }
$arguments = @('-X','utf8','-m','uvicorn','backend.main:app','--host','127.0.0.1','--port',"$Port",'--app-dir',('"' + $projectRoot + '"'))
$process = Start-Process -FilePath $pythonPath -ArgumentList $arguments -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $runtimePath 'server.stdout.log') -RedirectStandardError (Join-Path $runtimePath 'server.stderr.log')
$process.Id | Set-Content -LiteralPath (Join-Path $runtimePath 'server.pid') -Encoding ASCII
for ($attempt = 0; $attempt -lt 40; $attempt++) {
    Start-Sleep -Milliseconds 300
    try {
        $health = Invoke-RestMethod -Uri "$url/api/v1/health" -TimeoutSec 2
        if ($health.status -eq 'ok') {
            if (-not $NoBrowser) { Start-Process $url }
            Write-Output "Ready: $url"
            exit 0
        }
    } catch { }
    if ($process.HasExited) { throw 'Backend exited. Check runtime/server.stderr.log.' }
}
throw 'Startup timed out. Check runtime/server.stderr.log.'
