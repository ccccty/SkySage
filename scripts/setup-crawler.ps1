#requires -Version 5.1
<#
  Verify or rebuild the in-repo crawler runtime.

  Layout (everything stays inside this project):
    engines/sourcing/vendor/    python packages (scrapling, patchright, curl_cffi, ...)
    engines/sourcing/browsers/  Chromium build used by patchright/playwright
    tools/python/python.exe     bundled interpreter (3.12), created by the platform itself

  Modes:
    (default)  verify only, no network
    -Rebuild   reinstall packages from requirements.crawler.lock.txt and re-download Chromium
#>
param(
    [switch]$Rebuild,
    [string]$Python,
    [string]$Index = 'https://pypi.tuna.tsinghua.edu.cn/simple',
    [string]$Proxy = ''
)
$ErrorActionPreference = 'Stop'

$root     = Split-Path -Parent $PSScriptRoot
$sourcing = Join-Path $root 'engines\sourcing'
$vendor   = Join-Path $sourcing 'vendor'
$browsers = Join-Path $sourcing 'browsers'
$lock     = Join-Path $sourcing 'requirements.crawler.lock.txt'
$bundled  = Join-Path $root 'tools\python\python.exe'

if ($Python) { $py = $Python } elseif (Test-Path -LiteralPath $bundled) { $py = $bundled }
else { throw 'No interpreter. Expected tools\python\python.exe (or pass -Python).' }
Write-Output "interpreter : $py"

if ($Rebuild -or -not (Test-Path -LiteralPath $vendor)) {
    if (-not (Test-Path -LiteralPath $lock)) { throw "Missing $lock" }
    & $py -c 'import pip' 2>$null
    if ($LASTEXITCODE -ne 0) {
        Write-Output 'bootstrapping pip ...'
        & $py -m ensurepip --default-pip | Out-Null
    }
    $pipArgs = @('-m','pip','install','--no-cache-dir','--target',$vendor,'-r',$lock,'-i',$Index)
    if ($Proxy) { $pipArgs += @('--proxy', $Proxy) }
    & $py @pipArgs
    if ($LASTEXITCODE -ne 0) { throw "pip install failed ($LASTEXITCODE)" }
}

$env:PYTHONPATH = $vendor
if (-not $env:PLAYWRIGHT_BROWSERS_PATH) { $env:PLAYWRIGHT_BROWSERS_PATH = $browsers }

$chromium = Get-ChildItem -LiteralPath $browsers -Directory -Filter 'chromium-*' -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -notlike '*headless*' } | Select-Object -First 1
if (-not $chromium) {
    if (-not $Rebuild) {
        throw "No Chromium under engines\sourcing\browsers. Copy it from another checkout, or run: scripts\setup-crawler.ps1 -Rebuild"
    }
    Write-Output 'downloading Chromium into engines\sourcing\browsers ...'
    & $py -m patchright install chromium
    if ($LASTEXITCODE -ne 0) { throw "patchright install failed ($LASTEXITCODE)" }
}

Push-Location $sourcing
try {
    & $py -X utf8 -m sourcing.cli doctor
    if ($LASTEXITCODE -ne 0) { throw "doctor failed ($LASTEXITCODE)" }
} finally { Pop-Location }

Write-Output ''
Write-Output 'crawler runtime ready. start it with: 启动平台.cmd  -> 情报流 -> 启动爬虫服务'
