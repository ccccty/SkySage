$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$pidPath = Join-Path $projectRoot 'runtime\server.pid'
if (-not (Test-Path -LiteralPath $pidPath)) { Write-Output 'No owned server PID found.'; exit 0 }
$serverProcessId = [int](Get-Content -LiteralPath $pidPath)
$process = Get-CimInstance Win32_Process -Filter "ProcessId = $serverProcessId"
if ($process -and $process.Name -eq 'python.exe' -and $process.CommandLine.Contains('backend.main:app') -and $process.CommandLine.Contains($projectRoot)) {
    & taskkill.exe /PID $serverProcessId /T /F | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Failed to stop the owned process tree.' }
    Write-Output 'Stopped the platform server. Running jobs will be marked interrupted on restart.'
} elseif ($process) { throw 'PID no longer belongs to this platform. Refusing to stop it.' }
Remove-Item -LiteralPath $pidPath
