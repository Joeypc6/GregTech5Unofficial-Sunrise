# GT5u ore veins in game (profile gt5ut's build; offscreen, muted): a new world with a fixed seed, `/gregtech veins`
# around spawn, then the ore blocks counted in the ground under the player, and a cut-away screenshot.
# Results: tests\out9\veins.txt.
#   powershell -NoProfile -ExecutionPolicy Bypass -File "Z:\AE2 Converter\gt5u-fork\tests\veins.ps1"
$ErrorActionPreference = 'Continue'
$env:TEMP = 'Z:\AE2Converter-build\tmp'; $env:TMP = 'Z:\AE2Converter-build\tmp'
while (Test-Path 'Z:\AE2Converter-build\PAUSED-USER-PLAYING.txt') { Write-Host -NoNewline "`rpaused (user playing)  "; Start-Sleep 30 }
$p = 'gt5ut'; $out = 'Z:\AE2 Converter\gt5u-fork\tests\out9'; New-Item -ItemType Directory -Force $out | Out-Null
$o = "Z:\AE2Converter-build\tmp\play-main6527-$p.txt"
$built = Select-String -Path $o -Pattern '(native-[0-9a-f]+-[0-9a-f]+) built' | Select-Object -Last 1
$build = "Z:\Sunrise\launcher\versions\$($built.Matches[0].Groups[1].Value)"
$inst = "Z:\Sunrise\game\instances\$p"
$sock = "Z:\Sunrise\launcher\game-control-$p.json"; Remove-Item $sock -EA SilentlyContinue
$ctl = "$build\sunrise-ctl.exe"
$log = "$out\veins.txt"; "veins $(Get-Date -f s) $build" | Set-Content $log
function C { & $ctl --socket $sock --timeout 300 @args 2>&1 | Out-String }
function L($what, $r) { "$what -> $($r.Trim())" | Add-Content $log }
$g = Start-Process -FilePath "$build\sunrise-client.exe" -WorkingDirectory $inst -ArgumentList '--resources','Z:\AE2Converter-build\main6527-res\26.3','--game-dir',$inst,'--control','--control-socket',$sock,'--offscreen' -PassThru -NoNewWindow -RedirectStandardOutput "$out\game-out.txt" -RedirectStandardError "$out\game-err.txt"
try {
  for ($i = 0; $i -lt 300 -and -not (Test-Path $sock) -and -not $g.HasExited; $i++) { Start-Sleep 1 }
  for ($i = 0; $i -lt 180; $i++) { if ((C state) -match 'title') { break }; Start-Sleep 1 }
  L 'open' (C open ('Veins-' + (Get-Date -f HHmmss)) 20261129 creative)
  C wait-for loaded --timeout 240 | Out-Null
  foreach ($c in 'gamerule advance_time false', 'time set day', 'difficulty peaceful', 'effect give @s minecraft:night_vision infinite 0 true') { L $c (C command $c) }
  L 'veins' (C command 'gregtech veins 2')
  L 'messages' (C messages)
  $st = C state | ConvertFrom-Json
  $x = [int]$st.player.block_pos[0]; $z = [int]$st.player.block_pos[2]
  # Count blocks in 4 slabs of the ground under the player (48 x 16 x 48 each), y 0..63.
  foreach ($y0 in 0, 16, 32, 48) {
    $r = C blocks ($x - 24) $y0 ($z - 24) ($x + 23) ($y0 + 15) ($z + 23)
    try { $j = $r | ConvertFrom-Json; $gt = $j.counts.PSObject.Properties | Where-Object { $_.Name -like 'gregtech:*' } | ForEach-Object { "$($_.Name)=$($_.Value)" }
          $van = $j.counts.PSObject.Properties | Where-Object { $_.Name -like 'minecraft:*_ore' } | ForEach-Object { "$($_.Name)=$($_.Value)" }
          "y $y0-$($y0+15): GT ores: $($gt -join ', ')  | vanilla ores: $($van -join ', ')" | Add-Content $log }
    catch { L "blocks y$y0" $r }
  }
  # Cut-away: clear a 16x16 shaft down to y 10 next to the player and look in.
  L 'shaft' (C command "fill $($x+2) 10 $z $($x+17) 60 $($z+15) minecraft:air replace #minecraft:base_stone_overworld")
  L 'tp' (C command "tp @s $($x+1) 62 $($z-2) -45 50"); Start-Sleep 4
  L 'screenshot' (C screenshot "$out\01-shaft.png")
} finally {
  C quit | Out-Null
  if (-not $g.WaitForExit(30000)) { $g.Kill() }
}
Get-Content "$out\game-err.txt" | Where-Object { $_ -match 'gregtech|error|panic' } | Select-Object -First 20 | Add-Content $log
Write-Host "done: $log"
