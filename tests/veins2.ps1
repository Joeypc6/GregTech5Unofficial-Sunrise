# Follow-up vein check: a new world (seed 20261129), go to the first vein `/gregtech veins 3` lists as generated and
# count the blocks inside its box. Results: tests\out9\veins2.txt.
$ErrorActionPreference = 'Continue'
$env:TEMP = 'Z:\AE2Converter-build\tmp'; $env:TMP = 'Z:\AE2Converter-build\tmp'
while (Test-Path 'Z:\AE2Converter-build\PAUSED-USER-PLAYING.txt') { Start-Sleep 30 }
$p = 'gt5ut'; $out = 'Z:\AE2 Converter\gt5u-fork\tests\out9'
$built = Select-String -Path "Z:\AE2Converter-build\tmp\play-main6527-$p.txt" -Pattern '(native-[0-9a-f]+-[0-9a-f]+) built' | Select-Object -Last 1
$build = "Z:\Sunrise\launcher\versions\$($built.Matches[0].Groups[1].Value)"
$inst = "Z:\Sunrise\game\instances\$p"
$sock = "Z:\Sunrise\launcher\game-control-$p.json"; Remove-Item $sock -EA SilentlyContinue
$ctl = "$build\sunrise-ctl.exe"
$log = "$out\veins2.txt"; "veins2 $(Get-Date -f s) $build" | Set-Content $log
function C { & $ctl --socket $sock --timeout 300 @args 2>&1 | Out-String }
$g = Start-Process -FilePath "$build\sunrise-client.exe" -WorkingDirectory $inst -ArgumentList '--resources','Z:\AE2Converter-build\main6527-res\26.3','--game-dir',$inst,'--control','--control-socket',$sock,'--offscreen' -PassThru -NoNewWindow -RedirectStandardOutput "$out\game2-out.txt" -RedirectStandardError "$out\game2-err.txt"
try {
  for ($i = 0; $i -lt 300 -and -not (Test-Path $sock) -and -not $g.HasExited; $i++) { Start-Sleep 1 }
  for ($i = 0; $i -lt 180; $i++) { if ((C state) -match 'title') { break }; Start-Sleep 1 }
  C open ('Veins2-' + (Get-Date -f HHmmss)) 20261129 creative | Out-Null
  C wait-for loaded --timeout 240 | Out-Null
  foreach ($c in 'gamerule advance_time false', 'difficulty peaceful', 'effect give @s minecraft:night_vision infinite 0 true') { C command $c | Out-Null }
  C command 'gregtech veins 3' | Out-Null
  $msgs = (C messages | ConvertFrom-Json).chat | Where-Object { $_ -match 'ore\.mix' }
  $n = 0
  foreach ($m in $msgs) {
    if ($m -notmatch '(ore\.mix\.\S+) \(([^)]*)\) y (-?\d+)\.\.(-?\d+), x (-?\d+)\.\.(-?\d+), z (-?\d+)\.\.(-?\d+)') { continue }
    $name, $mats = $Matches[1], $Matches[2]; $y0, $y1, $x0, $x1, $z0, $z1 = [int]$Matches[3], [int]$Matches[4], [int]$Matches[5], [int]$Matches[6], [int]$Matches[7], [int]$Matches[8]
    C command "tp @s $([int](($x0+$x1)/2)) 120 $([int](($z0+$z1)/2))" | Out-Null; Start-Sleep 4; C wait-for loaded --timeout 120 | Out-Null
    $r = C blocks $x0 ($y0 - 2) $z0 $x1 ($y1 + 2) $z1
    try { $j = $r | ConvertFrom-Json; $tot = ($j.counts.PSObject.Properties | Measure-Object -Property Value -Sum).Sum
          $gt = $j.counts.PSObject.Properties | Where-Object { $_.Name -like 'gregtech:*' } | Sort-Object Value -Descending | ForEach-Object { "$($_.Name)=$($_.Value)" }
          "$name ($mats) box y $y0..$y1 x $x0..$x1 z $z0..${z1}: $tot non-air blocks; GT: $($gt -join ', ')" | Add-Content $log }
    catch { "$name blocks -> $($r.Substring(0, [math]::Min(300, $r.Length)))" | Add-Content $log }
    if (++$n -ge 4) { break }
  }
  $st = C state | ConvertFrom-Json; $x = [int]$st.player.block_pos[0]; $z = [int]$st.player.block_pos[2]
  $r = C blocks ($x - 8) 0 ($z - 8) ($x + 7) 100 ($z + 7)
  try { $j = $r | ConvertFrom-Json; $gt = $j.counts.PSObject.Properties | Where-Object { $_.Name -match 'gregtech:|_ore$' } | Sort-Object Value -Descending | ForEach-Object { "$($_.Name)=$($_.Value)" }; "one chunk column y 0..100 at ${x},${z}: $($gt -join ', ')" | Add-Content $log } catch { "column -> $($r.Substring(0, [math]::Min(300, $r.Length)))" | Add-Content $log }
  C command "tp @s $x 70 $z 0 60" | Out-Null; Start-Sleep 1
  C command "fill $($x-6) $($y0-1) $($z+2) $($x+6) 75 $($z+14) minecraft:air replace #minecraft:base_stone_overworld" | Out-Null; Start-Sleep 3
  C screenshot "$out\02-vein.png" | Out-Null
} finally { C quit | Out-Null; if (-not $g.WaitForExit(30000)) { $g.Kill() } }
Write-Host "done: $log"
