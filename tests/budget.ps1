# GT5u performance budget bench (user rule: <= 0.1 ms per client frame and per server tick per mod).
# Profile gt5ut's existing build, offscreen, muted. Three 20 s captures (both sides) in one world:
#   A: before any GT machine;  B: 20 formed coke ovens + 10 formed BBFs, all idle;  C: the same, all working.
# Results: tests\out3\budget.txt (capture paths), analysed with sunrise-perf afterwards.
#   powershell -NoProfile -ExecutionPolicy Bypass -File "Z:\AE2 Converter\gt5u-fork\tests\budget.ps1"
$ErrorActionPreference = 'Continue'
$env:TEMP = 'Z:\AE2Converter-build\tmp'; $env:TMP = 'Z:\AE2Converter-build\tmp'
while (Test-Path 'Z:\AE2Converter-build\PAUSED-USER-PLAYING.txt') { Write-Host -NoNewline "`rpaused (user playing)  "; Start-Sleep 30 }
$p = 'gt5ut'; $out = 'Z:\AE2 Converter\gt5u-fork\tests\out3'; New-Item -ItemType Directory -Force $out | Out-Null
$o = "Z:\AE2Converter-build\tmp\play-main6527-$p.txt"
$built = Select-String -Path $o -Pattern '(native-[0-9a-f]+-[0-9a-f]+) built' | Select-Object -Last 1
$build = "Z:\Sunrise\launcher\versions\$($built.Matches[0].Groups[1].Value)"
$inst = "Z:\Sunrise\game\instances\$p"
$sock = "Z:\Sunrise\launcher\game-control-$p.json"; Remove-Item $sock -EA SilentlyContinue
$ctl = "$build\sunrise-ctl.exe"
$log = "$out\budget.txt"; "budget $(Get-Date -f s) $build" | Set-Content $log
function C { & $ctl --socket $sock --timeout 120 @args 2>&1 | Out-String }
function L($what, $r) { "$what -> $($r.Trim())" | Add-Content $log }
$world = 'Budget-' + (Get-Date -f HHmmss)
$g = Start-Process -FilePath "$build\sunrise-client.exe" -WorkingDirectory $inst -ArgumentList '--resources','Z:\AE2Converter-build\main6527-res\26.3','--game-dir',$inst,'--world',$world,'--creative','--control','--control-socket',$sock,'--offscreen' -PassThru -NoNewWindow -RedirectStandardOutput "$out\game-out.txt" -RedirectStandardError "$out\game-err.txt"
try {
  for ($i = 0; $i -lt 300 -and -not (Test-Path $sock) -and -not $g.HasExited; $i++) { Start-Sleep 1 }
  C wait-ready | Out-Null
  foreach ($c in 'gamerule advance_time false', 'time set day', 'difficulty peaceful', 'effect give @s minecraft:regeneration infinite 255 true') { C command $c | Out-Null }
  $st = C state | ConvertFrom-Json
  $x0 = [int]$st.player.block_pos[0] + 4; $y = [int]$st.player.block_pos[1] + 6; $z0 = [int]$st.player.block_pos[2] + 4
  Start-Sleep 10
  L 'A capture' (C profile start --seconds 20); Start-Sleep 23; L 'A stop' (C profile stop)
  # V: control, the same 30 structures in vanilla bricks (what any 630 new blocks cost the client and server).
  for ($i = 0; $i -lt 30; $i++) {
    $x = $x0 + ($i % 5) * 4; $z = $z0 + 40 + [math]::Floor($i / 5) * 4
    C command "fill $x $y $z $($x+2) $($y+2) $($z+2) minecraft:bricks hollow" | Out-Null
  }
  Start-Sleep 10
  L 'V capture' (C profile start --seconds 20); Start-Sleep 23
  $ovens = @(); $bbfs = @()
  for ($i = 0; $i -lt 20; $i++) {
    $x = $x0 + ($i % 5) * 4; $z = $z0 + [math]::Floor($i / 5) * 4
    C command "fill $x $y $z $($x+2) $($y+2) $($z+2) gregtech:coke_oven_bricks" | Out-Null
    C command "setblock $($x+1) $($y+1) $($z+1) minecraft:air" | Out-Null
    C command "setblock $($x+1) $($y+1) $z gregtech:coke_oven[facing=north]" | Out-Null
    $ovens += ,@(($x+1), ($y+1), $z)
  }
  for ($i = 0; $i -lt 10; $i++) {
    $x = $x0 + ($i % 5) * 4; $z = $z0 + 18 + [math]::Floor($i / 5) * 4
    C command "fill $x $y $z $($x+2) $($y+3) $($z+2) gregtech:firebricks" | Out-Null
    C command "fill $($x+1) $($y+1) $($z+1) $($x+1) $($y+3) $($z+1) minecraft:air" | Out-Null
    C command "setblock $($x+1) $($y+1) $z gregtech:bricked_blast_furnace[facing=north]" | Out-Null
    $bbfs += ,@(($x+1), ($y+1), $z)
  }
  Start-Sleep 10
  L 'oven 0 state (idle)' (C block $ovens[0][0] $ovens[0][1] $ovens[0][2])
  L 'B capture' (C profile start --seconds 20); Start-Sleep 23; L 'B stop' (C profile stop)
  foreach ($v in $ovens) { C command "item replace block $($v[0]) $($v[1]) $($v[2]) container.0 with minecraft:coal 64" | Out-Null }
  foreach ($v in $bbfs) { C command "item replace block $($v[0]) $($v[1]) $($v[2]) container.0 with minecraft:iron_ingot 64" | Out-Null; C command "item replace block $($v[0]) $($v[1]) $($v[2]) container.2 with minecraft:coal 64" | Out-Null }
  Start-Sleep 5
  L 'oven 0 state (working)' (C block $ovens[0][0] $ovens[0][1] $ovens[0][2])
  L 'bbf 0 state (working)' (C block $bbfs[0][0] $bbfs[0][1] $bbfs[0][2])
  L 'C capture' (C profile start --seconds 20); Start-Sleep 23; L 'C stop' (C profile stop)
} finally {
  C quit | Out-Null
  if (-not $g.WaitForExit(30000)) { $g.Kill() }
}
Write-Host "done: $log"
