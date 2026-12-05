# GT5u 1:1 timing checks for the sleep-and-schedule machine design (profile gt5ut's existing build; offscreen, muted).
# Java reference (MTECokeOven.onPostTickServer): mProgresstime += 1 per tick while the structure is formed; no
# progress while the structure is broken or the chunk is unloaded; a 1,800-tick recipe for coal.
#   powershell -NoProfile -ExecutionPolicy Bypass -File "Z:\AE2 Converter\gt5u-fork\tests\parity.ps1"
$ErrorActionPreference = 'Continue'
$env:TEMP = 'Z:\AE2Converter-build\tmp'; $env:TMP = 'Z:\AE2Converter-build\tmp'
while (Test-Path 'Z:\AE2Converter-build\PAUSED-USER-PLAYING.txt') { Write-Host -NoNewline "`rpaused (user playing)  "; Start-Sleep 30 }
$p = 'gt5ut'; $out = 'Z:\AE2 Converter\gt5u-fork\tests\out4'; New-Item -ItemType Directory -Force $out | Out-Null
$o = "Z:\AE2Converter-build\tmp\play-main6527-$p.txt"
$built = Select-String -Path $o -Pattern '(native-[0-9a-f]+-[0-9a-f]+) built' | Select-Object -Last 1
$build = "Z:\Sunrise\launcher\versions\$($built.Matches[0].Groups[1].Value)"
$inst = "Z:\Sunrise\game\instances\$p"
$sock = "Z:\Sunrise\launcher\game-control-$p.json"; Remove-Item $sock -EA SilentlyContinue
$ctl = "$build\sunrise-ctl.exe"
$log = "$out\parity.txt"; "parity $(Get-Date -f s) $build" | Set-Content $log
function C { & $ctl --socket $sock --timeout 120 @args 2>&1 | Out-String }
function L($what, $r) { "$what -> $($r.Trim())" | Add-Content $log }
$world = 'Parity-' + (Get-Date -f HHmmss)
$g = Start-Process -FilePath "$build\sunrise-client.exe" -WorkingDirectory $inst -ArgumentList '--resources','Z:\AE2Converter-build\main6527-res\26.3','--game-dir',$inst,'--world',$world,'--creative','--control','--control-socket',$sock,'--offscreen' -PassThru -NoNewWindow -RedirectStandardOutput "$out\game-out.txt" -RedirectStandardError "$out\game-err.txt"
function Sprint($n) { C command "tick sprint $n" | Out-Null; for ($i = 0; $i -lt 60; $i++) { Start-Sleep 1; if ((C command 'tick query') -notmatch 'sprinting') { break } } ; Start-Sleep 1 }
function Probe($what) {
  L "$what gametime" (C command 'time query gametime')
  L "$what oven" (C command "data get block $cx $cy $cz mProgresstime")
  L "$what oven gtStart" (C command "data get block $cx $cy $cz gtStart")
  L "$what state" (C block $cx $cy $cz)
}
try {
  for ($i = 0; $i -lt 300 -and -not (Test-Path $sock) -and -not $g.HasExited; $i++) { Start-Sleep 1 }
  C wait-ready | Out-Null
  foreach ($c in 'gamerule advance_time false', 'time set day', 'difficulty peaceful', 'effect give @s minecraft:regeneration infinite 255 true', 'gamerule spawn_chunk_radius 0') { L $c (C command $c) }
  # Far from spawn, so the chunk can be unloaded later.
  L 'tp far' (C command 'tp @s 3000 120 3000'); Start-Sleep 5
  L 'wait loaded' (C wait-for loaded --timeout 90); Start-Sleep 5
  $x = 3003; $y = 120; $z = 3003
  foreach ($c in "fill $x $y $z $($x+2) $($y+2) $($z+2) gregtech:coke_oven_bricks", "setblock $($x+1) $($y+1) $($z+1) minecraft:air",
                 "setblock $($x+1) $($y+1) $z gregtech:coke_oven[facing=north]") { L $c (C command $c) }
  $script:cx = $x + 1; $script:cy = $y + 1; $script:cz = $z
  Start-Sleep 2
  L 'feed 1 coal' (C command "item replace block $cx $cy $cz container.0 with minecraft:coal 1"); Start-Sleep 1
  Probe 'start'
  Sprint 200; Probe 'after 200 ticks (expect ~200)'
  L 'break a brick' (C command "setblock $x $($y+1) $($z+1) minecraft:air"); Start-Sleep 1
  Sprint 300; Probe 'broken 300 ticks (expect frozen ~200, inactive)'
  L 'restore brick' (C command "setblock $x $($y+1) $($z+1) gregtech:coke_oven_bricks"); Start-Sleep 1
  Sprint 100; Probe 'restored +100 (expect ~300)'
  L 'tp to spawn (unload)' (C command 'tp @s 0 200 0'); C wait-ready | Out-Null; Start-Sleep 5
  Sprint 400
  L 'tp back' (C command 'tp @s 3000 125 3000'); Start-Sleep 5; L 'wait loaded' (C wait-for loaded --timeout 90); Start-Sleep 3
  Probe 'after 400 ticks unloaded (Java: no progress while unloaded, expect ~300)'
  Sprint 1600; Probe 'after the rest (expect done, coal coke out)'
  L 'items' (C command "data get block $cx $cy $cz Items")
} finally {
  C quit | Out-Null
  if (-not $g.WaitForExit(30000)) { $g.Kill() }
}
Write-Host "done: $log"
