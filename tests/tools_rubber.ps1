# GT5u tools + clean-room rubber in game (profile gt5ut's existing build; offscreen, muted, 10 min max):
# 1. craft a bronze plate with a bronze hammer on a crafting table: the hammer stays in the grid, damaged;
# 2. the screwdriver cycles the coke oven hatch's mode; 3. a placed rubber tree; 4. the treetap on a wet resin spot.
#   powershell -NoProfile -ExecutionPolicy Bypass -File "Z:\AE2 Converter\gt5u-fork\tests\tools_rubber.ps1"
$ErrorActionPreference = 'Continue'
$env:TEMP = 'Z:\AE2Converter-build\tmp'; $env:TMP = 'Z:\AE2Converter-build\tmp'
while (Test-Path 'Z:\AE2Converter-build\PAUSED-USER-PLAYING.txt') { Write-Host -NoNewline "`rpaused (user playing)  "; Start-Sleep 30 }
$p = 'gt5ut'; $out = 'Z:\AE2 Converter\gt5u-fork\tests\out5'; New-Item -ItemType Directory -Force $out | Out-Null
$o = "Z:\AE2Converter-build\tmp\play-main6527-$p.txt"
$built = Select-String -Path $o -Pattern '(native-[0-9a-f]+-[0-9a-f]+) built' | Select-Object -Last 1
$build = "Z:\Sunrise\launcher\versions\$($built.Matches[0].Groups[1].Value)"
$inst = "Z:\Sunrise\game\instances\$p"
$sock = "Z:\Sunrise\launcher\game-control-$p.json"; Remove-Item $sock -EA SilentlyContinue
$ctl = "$build\sunrise-ctl.exe"
$log = "$out\tools_rubber.txt"; "tools_rubber $(Get-Date -f s) $build" | Set-Content $log
function C { & $ctl --socket $sock --timeout 120 @args 2>&1 | Out-String }
function L($what, $r) { "$what -> $($r.Trim())" | Add-Content $log }
$world = 'Tools-' + (Get-Date -f HHmmss)
$g = Start-Process -FilePath "$build\sunrise-client.exe" -WorkingDirectory $inst -ArgumentList '--resources','Z:\AE2Converter-build\main6527-res\26.3','--game-dir',$inst,'--world',$world,'--creative','--control','--control-socket',$sock,'--offscreen' -PassThru -NoNewWindow -RedirectStandardOutput "$out\game-out.txt" -RedirectStandardError "$out\game-err.txt"
try {
  for ($i = 0; $i -lt 300 -and -not (Test-Path $sock) -and -not $g.HasExited; $i++) { Start-Sleep 1 }
  C wait-ready | Out-Null
  foreach ($c in 'gamerule advance_time false', 'time set day', 'difficulty peaceful', 'effect give @s minecraft:regeneration infinite 255 true', 'gamemode survival') { L $c (C command $c) }
  $st = C state | ConvertFrom-Json
  $px = [int]$st.player.block_pos[0]; $py = [int]$st.player.block_pos[1] + 1; $pz = [int]$st.player.block_pos[2]
  # A flat stone floor in the air, the player on it facing south (+z).
  L 'floor' (C command "fill $($px-4) $($py-1) $($pz-4) $($px+8) $($py-1) $($pz+8) minecraft:stone")
  L 'clear' (C command "fill $($px-4) $py $($pz-4) $($px+8) $($py+12) $($pz+8) minecraft:air")
  L 'tp' (C command "tp @s $px.5 $py $pz.5 0 30"); Start-Sleep 2
  L 'clear inv' (C command 'clear @s')
  foreach ($c in 'give @s gregtech:bronze_hammer 1', 'give @s gregtech:bronze_ingot 2', 'give @s gregtech:bronze_screwdriver 1', 'give @s gregtech:treetap 1') { L $c (C command $c) }
  # 1. Crafting table one block south, interact, place hammer above two ingots in the left column.
  L 'table' (C command "setblock $px $py $($pz+2) minecraft:crafting_table"); Start-Sleep 1
  L 'open table' (C interact $px $py $($pz+2)); Start-Sleep 1
  L 'pick hammer' (C click-slot 0); L 'put hammer' (C click-slot 100)
  L 'pick ingots' (C click-slot 1); L 'one ingot' (C click-slot 103 right); L 'one ingot' (C click-slot 106 right); L 'drop rest' (C click-slot 1)
  Start-Sleep 1
  L 'grid' (C menu)
  L 'take result' (C click-slot 200 shift); Start-Sleep 1
  L 'grid after craft (hammer kept, damaged?)' (C menu)
  L 'screenshot' (C screenshot "$out\01-crafting.png")
  L 'close' (C close); Start-Sleep 1
  L 'inventory' (C inventory)
  # 2. Screwdriver on a coke oven hatch (any hatch block, formed or not).
  L 'hatch' (C command "setblock $($px+2) $py $($pz+2) gregtech:coke_oven_hatch[facing=north]"); Start-Sleep 1
  L 'hatch before' (C block $($px+2) $py $($pz+2))
  L 'select screwdriver' (C select gregtech:bronze_screwdriver)
  L 'screwdriver use' (C interact $($px+2) $py $($pz+2)); Start-Sleep 1
  L 'hatch after' (C block $($px+2) $py $($pz+2))
  L 'messages' (C messages)
  # 3. A rubber tree from the feature, 5 blocks east.
  L 'place tree' (C command "place feature gregtech:rubber_tree $($px+5) $py $($pz+5)"); Start-Sleep 2
  L 'tree blocks' (C blocks $($px+2) $py $($pz+2) $($px+8) $($py+12) $($pz+8))
  # 4. A wet spot facing north, two blocks south of the player: tap it from the north.
  L 'spot log' (C command "setblock $($px-2) $py $($pz+2) gregtech:rubber_log[axis=y,facing=north,resin=wet]")
  L 'tp to face' (C command "tp @s $($px-2).5 $py $($pz).5 0 20"); Start-Sleep 1
  L 'select treetap' (C select gregtech:treetap)
  L 'tap' (C interact $($px-2) $py $($pz+2)); Start-Sleep 1
  L 'log after' (C block $($px-2) $py $($pz+2))
  L 'inventory after tap' (C inventory)
  L 'screenshot tree' (C screenshot "$out\02-tree.png")
} finally {
  C quit | Out-Null
  if (-not $g.WaitForExit(30000)) { $g.Kill() }
}
Get-Content "$out\game-err.txt" | Where-Object { $_ -match 'gregtech|error|panic' } | Select-Object -First 20 | Add-Content $log
Write-Host "done: $log"
