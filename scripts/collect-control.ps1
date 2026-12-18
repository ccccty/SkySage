# 采集控制：暂停 / 恢复 / 状态 / 停爬虫
# 用法： powershell -File scripts\collect-control.ps1 -Action status|pause|resume|stop-crawler
param(
  [ValidateSet('status','pause','resume','stop-crawler')]
  [string]$Action = 'status',
  [string]$Base = 'http://127.0.0.1:8600'
)
$ErrorActionPreference = 'Stop'
function Get-Json($Path) { Invoke-RestMethod -Uri ($Base + $Path) -TimeoutSec 30 }
function Put-Json($Path, $Body) { Invoke-RestMethod -Uri ($Base + $Path) -Method Put -ContentType 'application/json' -Body ($Body | ConvertTo-Json -Compress) -TimeoutSec 30 }
function Post-Json($Path) { Invoke-RestMethod -Uri ($Base + $Path) -Method Post -ContentType 'application/json' -Body '{}' -TimeoutSec 180 }
function Show-Status {
  $cycle = Get-Json '/api/v1/intel-hub/daily-cycle'
  $svc = Get-Json '/api/v1/intel-hub/service'
  [pscustomobject]@{
    cycle_enabled = if ($cycle.enabled) { '运行中' } else { '已暂停' }
    collect_minutes = $cycle.collect_minutes
    report_hours = $cycle.report_hours
    weapon_hours = $cycle.weapon_hours
    last_collect_at = $cycle.last_collect_at
    crawler_state = $svc.state
    crawler_reachable = $svc.reachable
  } | Format-List
}
switch ($Action) {
  'status' { Show-Status }
  'pause' {
    Put-Json '/api/v1/intel-hub/daily-cycle' @{ enabled = $false } | Out-Null
    Write-Output '循环采集已暂停（平台不再抓取/入库/生成研报与型号）'
    Show-Status
  }
  'resume' {
    Put-Json '/api/v1/intel-hub/daily-cycle' @{ enabled = $true } | Out-Null
    $svc = Get-Json '/api/v1/intel-hub/service'
    if (-not $svc.reachable) {
      Post-Json '/api/v1/intel-hub/service/start' | Out-Null
      Write-Output '循环采集已恢复，并已拉起爬虫服务'
    } else {
      Write-Output '循环采集已恢复（爬虫已在运行）'
    }
    Show-Status
  }
  'stop-crawler' {
    Post-Json '/api/v1/intel-hub/service/stop' | Out-Null
    Write-Output '爬虫服务已停止（8700 不再抓取；平台页面会显示离线）'
    Show-Status
  }
}
