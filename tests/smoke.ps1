# GT5u smoke test (own muted profile gt5ut, offscreen, 10 min max): install + native-build gregtech.smod, start a new
# world, check the log, show the material items, build a coke oven by commands, open it, feed coal, screenshots.
# Run in the Terminal panel:  powershell -NoProfile -ExecutionPolicy Bypass -File "Z:\AE2 Converter\gt5u-fork\tests\smoke.ps1"
$ErrorActionPreference = 'Continue'
$env:TEMP = 'Z:\AE2Converter-build\tmp'; $env:TMP = 'Z:\AE2Converter-build\tmp'
while (Test-Path 'Z:\AE2Converter-build\PAUSED-USER-PLAYING.txt') { Write-Host -NoNewline "`rpaused (user playing)  "; Start-Sleep 30 }
$p = 'gt5ut'; $out = 'Z:\AE2 Converter\gt5u-fork\tests\out'; New-Item -ItemType Directory -Force $out | Out-Null
$o = "Z:\AE2Converter-build\tmp\play-main6527-$p.txt"
$smod = 'Z:\AE2 Converter\gt5u-fork\target\sunrise-mod\gregtech.smod'
& 'Z:\AE2Converter-build\play-main6527.ps1' -Profile $p -Mods $smod
$built = Select-String -Path $o -Pattern '(native-[0-9a-f]+-[0-9a-f]+) built' | Select-Object -Last 1
if (-not $built) { Write-Host "no build: $o"; exit 1 }
$build = "Z:\Sunrise\launcher\versions\$($built.Matches[0].Groups[1].Value)"
$have = (Get-Content "$build\native-mods.json" -Raw | ConvertFrom-Json).mods.id
if ($have -notcontains 'gregtech' -or @($have).Count -ne 1) { Write-Host "wrong build $build ($($have -join ','))"; exit 1 }
$inst = "Z:\Sunrise\game\instances\$p"
$opt = "$inst\options.txt"
$lines = @(); if (Test-Path $opt) { $lines = @(Get-Content $opt | Where-Object { $_ -notmatch '^(soundCategory_master|renderDistance):' }) }
($lines + 'soundCategory_master:0.0' + 'renderDistance:8') | Set-Content $opt -Encoding ascii
$sock = "Z:\Sunrise\launcher\game-control-$p.json"; Remove-Item $sock -EA SilentlyContinue
$ctl = "$build\sunrise-ctl.exe"
function C { & $ctl --socket $sock --timeout 300 @args 2>&1 | Out-String }
$world = 'Smoke-' + (Get-Date -f HHmmss)
$t0 = Get-Date
$g = Start-Process -FilePath "$build\sunrise-client.exe" -WorkingDirectory $inst -ArgumentList '--resources','Z:\AE2Converter-build\main6527-res\26.3','--game-dir',$inst,'--world',$world,'--creative','--control','--control-socket',$sock,'--offscreen' -PassThru -NoNewWindow -RedirectStandardOutput "$out\game-out.txt" -RedirectStandardError "$out\game-err.txt"
$log = "$out\smoke.txt"; "smoke $(Get-Date -f s) $build" | Set-Content $log
try {
  for ($i = 0; $i -lt 300 -and -not (Test-Path $sock) -and -not $g.HasExited; $i++) { Start-Sleep 1 }
  "wait-ready: $(C wait-ready)" | Add-Content $log
  "start->ready $([math]::Round(((Get-Date)-$t0).TotalSeconds))s" | Add-Content $log
  foreach ($c in 'gamerule advance_time false', 'time set day', 'difficulty peaceful', 'effect give @s minecraft:regeneration infinite 255 true') { "$c -> $(C command $c)" | Add-Content $log }
  $st = C state | ConvertFrom-Json
  $x = [int]$st.player.block_pos[0] + 3; $y = [int]$st.player.block_pos[1]; $z = [int]$st.player.block_pos[2] + 3
  # Coke oven: 3x3x3 bricks at (x..x+2, y..y+2, z..z+2), hollow centre, controller in the north face's centre.
  foreach ($c in "fill $x $y $z $($x+2) $($y+2) $($z+2) gregtech:coke_oven_bricks", "setblock $($x+1) $($y+1) $($z+1) minecraft:air",
                 "setblock $($x+1) $($y+1) $z gregtech:coke_oven[facing=north]",
                 "give @s gregtech:bronze_ingot 16", "give @s gregtech:copper_dust 16", "give @s gregtech:steel_plate 16",
                 "give @s gregtech:tin_rod 16", "give @s gregtech:iron_gear 16", "give @s gregtech:raw_chalcopyrite 16",
                 "give @s gregtech:bronze_tool_head_hammer 1", "give @s minecraft:coal 16") { "$c -> $(C command $c)" | Add-Content $log }
  Start-Sleep 3
  "look-at -> $(C look-at block $($x+1) $($y+1) $z)" | Add-Content $log
  "screenshot world -> $(C screenshot "$out\01-coke-oven.png")" | Add-Content $log
  "key e -> $(C key e tap)" | Add-Content $log; Start-Sleep 2
  "screenshot inv -> $(C screenshot "$out\02-inventory.png")" | Add-Content $log
  "close -> $(C key esc tap)" | Add-Content $log; Start-Sleep 1
  "interact -> $(C interact $($x+1) $($y+1) $z)" | Add-Content $log; Start-Sleep 2
  "screen -> $(C screen)" | Add-Content $log
  "screenshot gui -> $(C screenshot "$out\03-coke-oven-gui.png")" | Add-Content $log
  "inventory -> $(C inventory)" | Add-Content $log
  # The coal went to hotbar slot 7 (the eighth stack given): shift-click it into the oven's input.
  "click coal -> $(C click-slot 7 shift)" | Add-Content $log; Start-Sleep 1
  "menu -> $(C menu)" | Add-Content $log
  Start-Sleep 25
  "screenshot gui later -> $(C screenshot "$out\04-coke-oven-gui-later.png")" | Add-Content $log
  "block -> $(C block $($x+1) $($y+1) $z)" | Add-Content $log
  "close -> $(C close)" | Add-Content $log
  "bench -> $(C bench 8)" | Add-Content $log
} finally {
  C quit | Out-Null
  if (-not $g.WaitForExit(30000)) { $g.Kill() }
  "exit $($g.ExitCode)" | Add-Content $log
}
Get-Content "$out\game-err.txt" | Where-Object { $_ -match 'gregtech|error|panic|warn|missing|refus|content from|resources loaded' } | Select-Object -First 40 | Add-Content $log
Write-Host "done: $log"
