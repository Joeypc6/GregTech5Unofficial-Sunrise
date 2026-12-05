# Runs the GT5u in-game tests in order on a fresh native build. Stops after the smoke test if the game never came up
# (a load crash), pointing at the crash report.
#   powershell -NoProfile -ExecutionPolicy Bypass -File "Z:\AE2 Converter\gt5u-fork\tests\all.ps1"
$t = 'Z:\AE2 Converter\gt5u-fork\tests'
& "$t\smoke.ps1"
if (Select-String -Path "$t\out\smoke.txt" -Pattern 'cannot connect' -Quiet) {
  Write-Host 'smoke: the game did not start; see the end of tests\out\game-err.txt (crash report path). Stopping.'
  Get-Content "$t\out\game-err.txt" -Tail 12
  exit 1
}
& "$t\veins.ps1"; & "$t\worldgen_perf.ps1"
& "$t\steam.ps1"; & "$t\ingame2.ps1"; & "$t\tools_rubber.ps1"; & "$t\parity.ps1"; & "$t\budget.ps1"; & "$t\budget_steam.ps1"
Write-Host 'all done'
