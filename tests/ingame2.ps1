# GT5u in-game checks, part 2 (profile gt5ut, its existing native build; offscreen, muted, 10 min max):
# bricked blast furnace run, coke oven fed by a hopper through a hatch, coke oven output after a sprint, then
# save -> quit -> reopen the same world and check both machines kept their state and work.
#   powershell -NoProfile -ExecutionPolicy Bypass -File "Z:\AE2 Converter\gt5u-fork\tests\ingame2.ps1"
$ErrorActionPreference = 'Continue'
$env:TEMP = 'Z:\AE2Converter-build\tmp'; $env:TMP = 'Z:\AE2Converter-build\tmp'
while (Test-Path 'Z:\AE2Converter-build\PAUSED-USER-PLAYING.txt') { Write-Host -NoNewline "`rpaused (user playing)  "; Start-Sleep 30 }
$p = 'gt5ut'; $out = 'Z:\AE2 Converter\gt5u-fork\tests\out2'; New-Item -ItemType Directory -Force $out | Out-Null
$o = "Z:\AE2Converter-build\tmp\play-main6527-$p.txt"
$built = Select-String -Path $o -Pattern '(native-[0-9a-f]+-[0-9a-f]+) built' | Select-Object -Last 1
$build = "Z:\Sunrise\launcher\versions\$($built.Matches[0].Groups[1].Value)"
$have = (Get-Content "$build\native-mods.json" -Raw | ConvertFrom-Json).mods.id
if ($have -notcontains 'gregtech') { Write-Host "wrong build $build"; exit 1 }
$inst = "Z:\Sunrise\game\instances\$p"
$sock = "Z:\Sunrise\launcher\game-control-$p.json"
$ctl = "$build\sunrise-ctl.exe"
$log = "$out\ingame2.txt"; "ingame2 $(Get-Date -f s) $build" | Set-Content $log
function C { & $ctl --socket $sock --timeout 120 @args 2>&1 | Out-String }
function L($what, $r) { "$what -> $($r.Trim())" | Add-Content $log }
$world = 'Checks-' + (Get-Date -f HHmmss)
$t0 = Get-Date
function Start-Game($n) {
  Remove-Item $sock -EA SilentlyContinue
  $script:g = Start-Process -FilePath "$build\sunrise-client.exe" -WorkingDirectory $inst -ArgumentList '--resources','Z:\AE2Converter-build\main6527-res\26.3','--game-dir',$inst,'--world',$world,'--creative','--control','--control-socket',$sock,'--offscreen' -PassThru -NoNewWindow -RedirectStandardOutput "$out\game-out-$n.txt" -RedirectStandardError "$out\game-err-$n.txt"
  for ($i = 0; $i -lt 300 -and -not (Test-Path $sock) -and -not $g.HasExited; $i++) { Start-Sleep 1 }
  L "wait-ready $n" (C wait-ready)
}
function Stop-Game { C quit | Out-Null; if (-not $g.WaitForExit(30000)) { $g.Kill() } }
try {
  Start-Game 1
  foreach ($c in 'gamerule advance_time false', 'time set day', 'difficulty peaceful', 'effect give @s minecraft:regeneration infinite 255 true') { L $c (C command $c) }
  $st = C state | ConvertFrom-Json
  $x = [int]$st.player.block_pos[0] + 3; $y = [int]$st.player.block_pos[1]; $z = [int]$st.player.block_pos[2] + 3
  $bx = $x + 6
  # Coke oven at (x..x+2, y..y+2, z..z+2), controller in the north face's centre; a hatch (facing up) in the top
  # centre with a hopper of coal above it.
  # BBF at (bx..bx+2, y..y+3, z..z+2): controller at (bx+1, y+1, z) facing north; core (bx+1, y+1..y+2, z+1) and
  # the top centre (bx+1, y+3, z+1) empty.
  $cmds = @(
    "fill $x $y $z $($x+2) $($y+2) $($z+2) gregtech:coke_oven_bricks", "setblock $($x+1) $($y+1) $($z+1) minecraft:air",
    "setblock $($x+1) $($y+1) $z gregtech:coke_oven[facing=north]",
    "setblock $($x+1) $($y+2) $($z+1) gregtech:coke_oven_hatch[facing=up]",
    "setblock $($x+1) $($y+3) $($z+1) minecraft:hopper[facing=down]",
    "item replace block $($x+1) $($y+3) $($z+1) container.0 with minecraft:coal 3",
    "fill $bx $y $z $($bx+2) $($y+3) $($z+2) gregtech:firebricks",
    "fill $($bx+1) $($y+1) $($z+1) $($bx+1) $($y+3) $($z+1) minecraft:air",
    "setblock $($bx+1) $($y+1) $z gregtech:bricked_blast_furnace[facing=north]",
    "item replace block $($bx+1) $($y+1) $z container.0 with minecraft:iron_ingot 2",
    "item replace block $($bx+1) $($y+1) $z container.2 with minecraft:coal 8")
  foreach ($c in $cmds) { L $c (C command $c) }
  Start-Sleep 4
  L 'coke oven state' (C block $($x+1) $($y+1) $z)
  L 'hopper after 4 s' (C command "data get block $($x+1) $($y+3) $($z+1) Items")
  L 'bbf state' (C block $($bx+1) $($y+1) $z)
  L 'bbf core' (C block $($bx+1) $($y+1) $($z+1))
  L 'look' (C look-at block $($bx+1) $($y+1) $z); Start-Sleep 1
  L 'screenshot' (C screenshot "$out\01-both-running.png")
  # One coke oven cycle (1,800 ticks) and a quarter of the BBF's 7,200.
  L 'sprint 2000' (C command 'tick sprint 2000'); Start-Sleep 20
  L 'tp oven' (C command "tp @s $($x+1).5 $($y+1) $($z-2).5 0 0"); Start-Sleep 2
  L 'oven data' (C command "data get block $($x+1) $($y+1) $z")
  L 'interact oven' (C interact $($x+1) $($y+1) $z); Start-Sleep 1
  L 'oven menu' (C menu)
  L 'screenshot oven' (C screenshot "$out\02-oven-after-cycle.png")
  L 'close' (C close)
  L 'save' (C save)
  Stop-Game
  Start-Game 2
  L 'coke oven state after reload' (C block $($x+1) $($y+1) $z)
  L 'bbf state after reload' (C block $($bx+1) $($y+1) $z)
  L 'sprint 6000' (C command 'tick sprint 6000'); Start-Sleep 45
  L 'tp bbf' (C command "tp @s $($bx+1).5 $($y+1) $($z-2).5 0 0"); Start-Sleep 2
  L 'bbf data' (C command "data get block $($bx+1) $($y+1) $z")
  L 'interact bbf' (C interact $($bx+1) $($y+1) $z); Start-Sleep 1
  L 'bbf menu' (C menu)
  L 'screenshot bbf' (C screenshot "$out\03-bbf-after.png")
  L 'close' (C close)
  L 'bbf core after' (C block $($bx+1) $($y+1) $($z+1))
  L 'bench (machines idle or working, 8 s)' (C bench 8)
} finally {
  Stop-Game
  "total $([math]::Round(((Get-Date)-$t0).TotalSeconds)) s" | Add-Content $log
}
Get-Content "$out\game-err-1.txt", "$out\game-err-2.txt" -EA SilentlyContinue | Where-Object { $_ -match 'gregtech|error|panic|warn' } | Select-Object -First 30 | Add-Content $log
Write-Host "done: $log"
