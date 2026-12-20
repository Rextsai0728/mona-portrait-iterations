# record_all.ps1 - re-record the TD clips of this repo (headless TouchDesigner + test video, only /project1/OUT is saved)
# Usage: right-click > Run with PowerShell  (close your own TouchDesigner first; it will NOT kill any TD)
$ErrorActionPreference = 'Continue'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$repo = Split-Path -Parent $here
$py = 'C:\Program Files\Derivative\TouchDesigner\bin\python.exe'
$work = Join-Path $env:TEMP 'mona_rec_work'
New-Item -ItemType Directory -Force $work | Out-Null
# name | toe (relative to repo) | frames | interval ms | output mp4 (relative) | fps | crop
$jobs = @(
  @('base', 'weeks\W51c_1219_base-v3\mona_base_1219.toe', 120, 100, 'weeks\W51c_1219_base-v3\rec_base_1219.mp4', 10, 'crop=560:800:360:0,scale=-2:720'),
  @('v1217', 'weeks\W51a_1217_v2-median-keyframes\LivePortrait_v2_nodes_1217.toe', 150, 150, 'weeks\W51a_1217_v2-median-keyframes\rec_1217.mp4', 15, 'scale=960:-2'),
  @('v1203', 'weeks\W49d_1203_v2-nodes\LivePortrait_v2_nodes_1203.toe', 120, 100, 'weeks\W49d_1203_v2-nodes\rec_1203.mp4', 10, 'scale=960:-2')
)
foreach ($j in $jobs) {
  while (Get-Process TouchDesigner -ErrorAction SilentlyContinue) { Write-Host 'TouchDesigner is running - waiting (close it when you are done)...'; Start-Sleep 10 }
  $out = Join-Path $work $j[0]
  $env:REC_N = "$($j[2])"; $env:REC_MS = "$($j[3])"
  Write-Host "Recording $($j[0]) ..."
  & $py -I (Join-Path $here 'rec_run.py') (Join-Path $repo $j[1]) $out 420
  $dst = Join-Path $repo $j[4]
  ffmpeg -v error -y -framerate $j[5] -i (Join-Path $out 'r%04d.jpg') -vf $j[6] -c:v libx264 -crf 24 -preset slow -pix_fmt yuv420p -movflags +faststart -an $dst
  Write-Host "  -> $dst"
}
Write-Host 'Done. Check the clips (Mona only, no real face), then git add/commit/push in the repo folder.'
