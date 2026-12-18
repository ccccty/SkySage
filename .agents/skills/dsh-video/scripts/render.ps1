# render.ps1 - wrapper for motion-showreel renderer (ASCII only on purpose: PS 5.1 reads .ps1 as ANSI)
param(
  [Parameter(Mandatory=$true)][string]$Project,
  [ValidateSet('1080p','2k-h','2k-v','4k-h')][string]$Size = '2k-h',
  [string]$Audio = '',
  [string]$Out = '',
  [string]$Stills = '',      # e.g. '3,22,60' -> renders PNGs instead of video
  [int]$Fps = 30,
  [int]$Crf = 18,
  [int]$Workers = 3
)

$ErrorActionPreference = 'Stop'

$sizes = @{
  '1080p' = '1920x1080'
  '2k-h'  = '2560x1440'
  '2k-v'  = '1440x2560'
  '4k-h'  = '3840x2160'
}

# toolchain
$ffDir = 'D:\devtools\ffmpeg\bin'
if (Test-Path $ffDir) { $env:Path = $env:Path + ';' + $ffDir }
$node = 'C:\Users\50357\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\node\bin\node.exe'
if (-not (Test-Path $node)) { $node = (Get-Command node -ErrorAction SilentlyContinue).Source }
if (-not $node) { throw 'node.exe not found' }
$scripts = 'C:\Users\50357\.dsh\skills\motion-showreel\scripts'
if (-not (Test-Path $scripts)) { throw 'motion-showreel not installed at ' + $scripts }

$argsList = @('render.mjs', (Resolve-Path $Project).Path, '--size', $sizes[$Size], '--fps', $Fps, '--workers', $Workers, '--crf', $Crf)

if ($Stills) {
  $argsList += @('--still', $Stills)
  if (-not $Out) { $Out = 'qa-stills' }
  $argsList += @('--out', $Out)
} else {
  if ($Audio) { $argsList += @('--audio', (Resolve-Path $Audio).Path) }
  if (-not $Out) { $Out = Join-Path $Project ('out\video_' + $Size + '.mp4') }
  $argsList += @('--out', $Out)
}

Push-Location $scripts
try {
  & $node @argsList
} finally {
  Pop-Location
}
