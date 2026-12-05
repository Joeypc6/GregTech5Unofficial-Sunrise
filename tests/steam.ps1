# GT5u steam age in game (profile gt5ut's existing build; offscreen, muted, 10 min max):
# small coal boiler heats up and makes steam, a bronze steam macerator beside it grinds iron ore, the vent rule,
# then a rubber tree placed on grass. Results: tests\out6\steam.txt.
#   powershell -NoProfile -ExecutionPolicy Bypass -File "Z:\AE2 Converter\gt5u-fork\tests\steam.ps1"
$ErrorActionPreference = 'Continue'
$env:TEMP = 'Z:\AE2Converter-build\tmp'; $env:TMP = 'Z:\AE2Converter-build\tmp'
while (Test-Path 'Z:\AE2Converter-build\PAUSED-USER-PLAYING.txt') { Write-Host -NoNewline "`rpaused (user playing)  "; Start-Sleep 30 }
$p = 'gt5ut'; $out = 'Z:\AE2 Converter\gt5u-fork\tests\out6'; New-Item -ItemType Directory -Force $out | Out-Null
$o = "Z:\AE2Converter-build\tmp\play-main6527-$p.txt"
$built = Select-String -Path $o -Pattern '(native-[0-9a-f]+-[0-9a-f]+) built' | Select-Object -Last 1
$build = "Z:\Sunrise\launcher\versions\$($built.Matches[0].Groups[1].Value)"
$inst = "Z:\Sunrise\game\instances\$p"
$sock = "Z:\Sunrise\launcher\game-control-$p.json"; Remove-Item $sock -EA SilentlyContinue
$ctl = "$build\sunrise-ctl.exe"
$log = "$out\steam.txt"; "steam $(Get-Date -f s) $build" | Set-Content $log
function C { & $ctl --socket $sock --timeout 120 @args 2>&1 | Out-String }
function L($what, $r) { "$what -> $($r.Trim())" | Add-Content $log }
function Sprint($n) { C command "tick sprint $n" | Out-Null; for ($i = 0; $i -lt 90; $i++) { Start-Sleep 1; if ((C command 'tick query') -notmatch 'sprinting') { break } }; Start-Sleep 1 }
$world = 'Steam-' + (Get-Date -f HHmmss)
$g = Start-Process -FilePath "$build\sunrise-client.exe" -WorkingDirectory $inst -ArgumentList '--resources','Z:\AE2Converter-build\main6527-res\26.3','--game-dir',$inst,'--world',$world,'--creative','--control','--control-socket',$sock,'--offscreen' -PassThru -NoNewWindow -RedirectStandardOutput "$out\game-out.txt" -RedirectStandardError "$out\game-err.txt"
try {
  for ($i = 0; $i -lt 300 -and -not (Test-Path $sock) -and -not $g.HasExited; $i++) { Start-Sleep 1 }
  C wait-ready | Out-Null
  foreach ($c in 'gamerule advance_time false', 'time set day', 'difficulty peaceful', 'effect give @s minecraft:regeneration infinite 255 true') { L $c (C command $c) }
  $st = C state | ConvertFrom-Json
  $px = [int]$st.player.block_pos[0]; $py = [int]$st.player.block_pos[1] + 1; $pz = [int]$st.player.block_pos[2]
  L 'floor' (C command "fill $($px-4) $($py-1) $($pz-4) $($px+10) $($py-1) $($pz+10) minecraft:grass_block")
  L 'clear' (C command "fill $($px-4) $py $($pz-4) $($px+10) $($py+12) $($pz+10) minecraft:air")
  L 'tp' (C command "tp @s $px.5 $py $pz.5 0 20"); Start-Sleep 2
  # Boiler at (px, py, pz+2) facing north (toward the player); macerator east of it, facing north, vent at its back.
  $bx = $px; $by = $py; $bz = $pz + 2
  L 'boiler' (C command "setblock $bx $by $bz gregtech:small_coal_boiler[facing=north]")
  L 'macerator' (C command "setblock $($bx+1) $by $bz gregtech:steam_macerator[facing=north]"); Start-Sleep 1
  L 'boiler state' (C block $bx $by $bz); L 'macerator state' (C block $($bx+1) $by $bz)
  for ($i = 0; $i -lt 8; $i++) { C command "item replace block $bx $by $bz container.0 with minecraft:water_bucket" | Out-Null; Start-Sleep 1 }
  L 'coal' (C command "item replace block $bx $by $bz container.2 with minecraft:coal 32"); Start-Sleep 2
  L 'boiler data (water in, lit)' (C command "data get block $bx $by $bz")
  Sprint 1300
  L 'boiler data after 1300 ticks (hot, steam?)' (C command "data get block $bx $by $bz")
  L 'macerator data (steam in?)' (C command "data get block $($bx+1) $by $bz")
  # Feed the macerator through its screen: iron ore from the hotbar, shift-click.
  L 'give ore' (C command 'give @s minecraft:iron_ore 4')
  L 'interact macerator' (C interact $($bx+1) $by $bz); Start-Sleep 1
  L 'screen' (C screen)
  L 'shift ore' (C click-slot 0 shift); Start-Sleep 1
  L 'screenshot gui' (C screenshot "$out\01-macerator.png")
  L 'close' (C close)
  Sprint 600
  L 'macerator data after 600 ticks (crushed iron out?)' (C command "data get block $($bx+1) $by $bz")
  L 'macerator state' (C block $($bx+1) $by $bz)
  # Vent rule: stone at its back (south).
  L 'block vent' (C command "setblock $($bx+1) $by $($bz+1) minecraft:stone")
  Sprint 400
  L 'macerator data vent blocked' (C command "data get block $($bx+1) $by $bz")
  L 'unblock vent' (C command "setblock $($bx+1) $by $($bz+1) minecraft:air")
  Sprint 400
  L 'macerator data vent clear' (C command "data get block $($bx+1) $by $bz")
  L 'look' (C look-at block $bx $by $bz); Start-Sleep 1
  L 'screenshot machines' (C screenshot "$out\02-boiler-macerator.png")
  # Rubber tree on grass, 6 east.
  L 'place tree' (C command "place feature gregtech:rubber_tree $($px+6) $py $($pz+6)"); Start-Sleep 2
  L 'tree blocks' (C blocks $($px+3) $py $($pz+3) $($px+9) $($py+12) $($pz+9))
  L 'sapling' (C command "setblock $($px-3) $py $($pz+6) gregtech:rubber_sapling")
  L 'bonemeal' (C command "give @s minecraft:bone_meal 16")
  L 'tp sapling' (C command "tp @s $($px-3).5 $py $($pz+4).5 0 30"); Start-Sleep 1
  L 'select' (C select minecraft:bone_meal)
  for ($i = 0; $i -lt 6; $i++) { C interact $($px-3) $py $($pz+6) | Out-Null; Start-Sleep 1 }
  L 'sapling spot after bone meal' (C block $($px-3) $py $($pz+6))
  L 'screenshot tree' (C screenshot "$out\03-tree.png")
} finally {
  C quit | Out-Null
  if (-not $g.WaitForExit(30000)) { $g.Kill() }
}
Get-Content "$out\game-err.txt" | Where-Object { $_ -match 'gregtech|error|panic' } | Select-Object -First 20 | Add-Content $log
Write-Host "done: $log"
