# Chunk generation cost with and without GT5u (F7 ore veins). Same seed, same route: a new world, then 12 teleports of
# 160 blocks east (fresh terrain each time) during a 30 s capture (server side). Runs: nomod (the base's own client)
# and gregtech (profile gt5ut's build). Results: tests\out8\worldgen.txt; read the captures with sunrise-perf.
#   powershell -NoProfile -ExecutionPolicy Bypass -File "Z:\AE2 Converter\gt5u-fork\tests\worldgen_perf.ps1"
$ErrorActionPreference = 'Continue'
$env:TEMP = 'Z:\AE2Converter-build\tmp'; $env:TMP = 'Z:\AE2Converter-build\tmp'
while (Test-Path 'Z:\AE2Converter-build\PAUSED-USER-PLAYING.txt') { Write-Host -NoNewline "`rpaused (user playing)  "; Start-Sleep 30 }
$out = 'Z:\AE2 Converter\gt5u-fork\tests\out8'; New-Item -ItemType Directory -Force $out | Out-Null
$log = "$out\worldgen.txt"; "worldgen $(Get-Date -f s)" | Set-Content $log
$base = (Get-Content 'Z:\AE2Converter-build\main6527-base.txt' -TotalCount 1).Trim()
$o = 'Z:\AE2Converter-build\tmp\play-main6527-gt5ut.txt'
$built = Select-String -Path $o -Pattern '(native-[0-9a-f]+-[0-9a-f]+) built' | Select-Object -Last 1
$gtBuild = "Z:\Sunrise\launcher\versions\$($built.Matches[0].Groups[1].Value)"
$runs = @(@('nomod', "Z:\Sunrise\launcher\versions\$base", 'Z:\Sunrise\game\instances\nomodt'), @('gregtech', $gtBuild, 'Z:\Sunrise\game\instances\gt5ut'))
$ctl = "$gtBuild\sunrise-ctl.exe"
foreach ($r in $runs) {
  $name, $build, $inst = $r
  New-Item -ItemType Directory -Force $inst | Out-Null
  $opt = "$inst\options.txt"
  $lines = @(); if (Test-Path $opt) { $lines = @(Get-Content $opt | Where-Object { $_ -notmatch '^(soundCategory_master|renderDistance|simulationDistance):' }) }
  ($lines + 'soundCategory_master:0.0' + 'renderDistance:8' + 'simulationDistance:8') | Set-Content $opt -Encoding ascii
  $sock = "Z:\Sunrise\launcher\game-control-wg-$name.json"; Remove-Item $sock -EA SilentlyContinue
  $g = Start-Process -FilePath "$build\sunrise-client.exe" -WorkingDirectory $inst -ArgumentList '--resources','Z:\AE2Converter-build\main6527-res\26.3','--game-dir',$inst,'--control','--control-socket',$sock,'--offscreen' -PassThru -NoNewWindow -RedirectStandardOutput "$out\$name-out.txt" -RedirectStandardError "$out\$name-err.txt"
  function C { & $ctl --socket $sock --timeout 300 @args 2>&1 | Out-String }
  try {
    for ($i = 0; $i -lt 300 -and -not (Test-Path $sock) -and -not $g.HasExited; $i++) { Start-Sleep 1 }
    for ($i = 0; $i -lt 120; $i++) { if ((C state) -match 'title') { break }; Start-Sleep 1 }
    "$name open -> $((C open ("WG-$name-" + (Get-Date -f HHmmss)) 20261129 creative).Trim())" | Add-Content $log
    C wait-for loaded --timeout 240 | Out-Null
    foreach ($c in 'gamerule advance_time false', 'difficulty peaceful', 'effect give @s minecraft:regeneration infinite 255 true', 'effect give @s minecraft:resistance infinite 255 true') { C command $c | Out-Null }
    Start-Sleep 10
    "$name capture -> $((C profile server start --threads all --hz 400).Trim())" | Add-Content $log
    for ($k = 1; $k -le 12; $k++) { C command "tp @s $($k * 160) 200 0" | Out-Null; Start-Sleep 2 }
    Start-Sleep 8
    "$name stop -> $((C profile stop).Trim())" | Add-Content $log
  } finally {
    C quit | Out-Null
    if (-not $g.WaitForExit(30000)) { $g.Kill() }
  }
}
Write-Host "done: $log"
