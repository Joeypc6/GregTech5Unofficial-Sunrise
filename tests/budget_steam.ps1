# GT5u steam-age budget bench (user rule: <= 0.1 ms per server tick and per client frame per mod).
# 30 small coal boilers, each with a steam macerator beside it. Captures (20 s, both sides):
#   A: before building;  B: all built, no water/fuel (idle);  C: boilers hot and every macerator grinding.
# Results: tests\out7\budget_steam.txt; read the captures with sunrise-perf afterwards.
#   powershell -NoProfile -ExecutionPolicy Bypass -File "Z:\AE2 Converter\gt5u-fork\tests\budget_steam.ps1"
$ErrorActionPreference = 'Continue'
$env:TEMP = 'Z:\AE2Converter-build\tmp'; $env:TMP = 'Z:\AE2Converter-build\tmp'
while (Test-Path 'Z:\AE2Converter-build\PAUSED-USER-PLAYING.txt') { Write-Host -NoNewline "`rpaused (user playing)  "; Start-Sleep 30 }
$p = 'gt5ut'; $out = 'Z:\AE2 Converter\gt5u-fork\tests\out7'; New-Item -ItemType Directory -Force $out | Out-Null
$o = "Z:\AE2Converter-build\tmp\play-main6527-$p.txt"
$built = Select-String -Path $o -Pattern '(native-[0-9a-f]+-[0-9a-f]+) built' | Select-Object -Last 1
$build = "Z:\Sunrise\launcher\versions\$($built.Matches[0].Groups[1].Value)"
$inst = "Z:\Sunrise\game\instances\$p"
$sock = "Z:\Sunrise\launcher\game-control-$p.json"; Remove-Item $sock -EA SilentlyContinue
$ctl = "$build\sunrise-ctl.exe"
$log = "$out\budget_steam.txt"; "budget_steam $(Get-Date -f s) $build" | Set-Content $log
function C { & $ctl --socket $sock --timeout 300 @args 2>&1 | Out-String }
function L($what, $r) { "$what -> $($r.Trim())" | Add-Content $log }
function Sprint($n) { C command "tick sprint $n" | Out-Null; for ($i = 0; $i -lt 120; $i++) { Start-Sleep 1; if ((C command 'tick query') -notmatch 'sprinting') { break } }; Start-Sleep 1 }
$world = 'BudgetSteam-' + (Get-Date -f HHmmss)
$g = Start-Process -FilePath "$build\sunrise-client.exe" -WorkingDirectory $inst -ArgumentList '--resources','Z:\AE2Converter-build\main6527-res\26.3','--game-dir',$inst,'--world',$world,'--creative','--control','--control-socket',$sock,'--offscreen' -PassThru -NoNewWindow -RedirectStandardOutput "$out\game-out.txt" -RedirectStandardError "$out\game-err.txt"
try {
  for ($i = 0; $i -lt 300 -and -not (Test-Path $sock) -and -not $g.HasExited; $i++) { Start-Sleep 1 }
  C wait-ready | Out-Null
  foreach ($c in 'gamerule advance_time false', 'time set day', 'difficulty peaceful', 'effect give @s minecraft:regeneration infinite 255 true') { C command $c | Out-Null }
  $st = C state | ConvertFrom-Json
  $x0 = [int]$st.player.block_pos[0] + 3; $y = [int]$st.player.block_pos[1] + 5; $z0 = [int]$st.player.block_pos[2] + 3
  L 'platform' (C command "fill $($x0-1) $($y-1) $($z0-1) $($x0+20) $($y-1) $($z0+20) minecraft:stone")
  Start-Sleep 8
  L 'A capture' (C profile start --seconds 20); Start-Sleep 23
  $pairs = @()
  for ($i = 0; $i -lt 30; $i++) {
    $x = $x0 + ($i % 6) * 3; $z = $z0 + [math]::Floor($i / 6) * 3
    C command "setblock $x $y $z gregtech:small_coal_boiler[facing=north]" | Out-Null
    C command "setblock $($x+1) $y $z gregtech:steam_macerator[facing=north]" | Out-Null
    $pairs += ,@($x, $z)
  }
  Start-Sleep 10
  L 'B capture (idle)' (C profile start --seconds 20); Start-Sleep 23
  foreach ($v in $pairs) {
    for ($k = 0; $k -lt 8; $k++) { C command "item replace block $($v[0]) $y $($v[1]) container.0 with minecraft:water_bucket" | Out-Null }
    C command "item replace block $($v[0]) $y $($v[1]) container.2 with minecraft:coal 64" | Out-Null
    C command "item replace block $($v[0]+1) $y $($v[1]) container.0 with minecraft:iron_ore 64" | Out-Null
  }
  Sprint 1400
  L 'boiler 0' (C command "data get block $($pairs[0][0]) $y $($pairs[0][1]) mTemperature")
  L 'macerator 0' (C block $($pairs[0][0]+1) $y $($pairs[0][1]))
  L 'C capture (working)' (C profile start --seconds 20); Start-Sleep 23
  L 'macerator 0 after' (C command "data get block $($pairs[0][0]+1) $y $($pairs[0][1])")
} finally {
  C quit | Out-Null
  if (-not $g.WaitForExit(30000)) { $g.Kill() }
}
Write-Host "done: $log"
