# Windows release smoke test: what a stranger does with a fresh copy of the installer, on a machine that has never
# seen Insert Coin (the counterpart of smoke.sh). It installs silently into a throwaway folder, sets Insert Coin up
# in a throwaway profile (its own LOCALAPPDATA, APPDATA, home and registry key), plays nothing but the colour-screen
# test program made by make_test_rom.py, then uninstalls and checks that the player's files stayed.
# Needs the network (game databases and emulators come from the libretro buildbot).
#
# Usage: powershell -ExecutionPolicy Bypass -File packaging\smoke\smoke-windows.ps1 Insert-Coin-X.Y.Z-Setup.exe
param([Parameter(Mandatory = $true)][string]$Setup)
$ErrorActionPreference = "Stop"
$Setup = (Resolve-Path $Setup).Path
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$work = Join-Path ([IO.Path]::GetTempPath()) ("insert-coin-smoke-" + [guid]::NewGuid().ToString("N").Substring(0, 8))
$app = Join-Path $work "app"
New-Item -ItemType Directory -Force $work | Out-Null
$script:pass = 0
function Uninstall {
    $u = Join-Path $app "unins000.exe"
    if (-not (Test-Path $u)) { return }
    Start-Process -FilePath $u -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART" -Wait
    for ($i = 0; $i -lt 120 -and (Test-Path (Join-Path $app "insert-coin")); $i++) { Start-Sleep 1 }   # (it finishes in a copy of itself)
    Start-Sleep 2
}
function Fail($msg) {                               # (never leaves the test install behind)
    Write-Host "FAILED: $msg"
    Uninstall
    Remove-Item -Recurse -Force "HKCU:\Software\Insert Coin smoke test" -ErrorAction SilentlyContinue
    exit 1
}
function Ok($msg) { Write-Host "ok  $msg"; $script:pass++ }

function Run($exe, [string[]]$arguments) {
    # Runs a program with no input (questions get no answer), returns @(exit code, output)
    $out = Join-Path $work "out.txt"; $err = Join-Path $work "err.txt"; $none = Join-Path $work "none.txt"
    Set-Content -Path $none -Value $null
    $quoted = ($arguments | ForEach-Object { if ($_ -match '[\s"]') { '"' + ($_ -replace '"', '\"') + '"' } else { $_ } }) -join " "
    $p = Start-Process -FilePath $exe -ArgumentList $quoted -NoNewWindow -Wait -PassThru `
        -RedirectStandardInput $none -RedirectStandardOutput $out -RedirectStandardError $err
    $text = ((Get-Content -Raw -Encoding UTF8 $out) + (Get-Content -Raw -Encoding UTF8 $err)) -replace "\r", "`n"   # (progress lines)
    return @($p.ExitCode, [string]$text)
}
$ic = Join-Path $app "insert-coin.cmd"
function IC([string[]]$arguments) { return Run $ic $arguments }

Write-Host "== install $(Split-Path -Leaf $Setup) into $app"
$p = Start-Process -FilePath $Setup -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/DIR=`"$app`"" -Wait -PassThru
if ($p.ExitCode -ne 0) { Fail "the installer exited with $($p.ExitCode)" }
foreach ($f in "insert-coin.cmd", "python\pythonw.exe", "7-Zip\7za.exe", "insert-coin\insert_coin.py", "licenses\7-zip\License.txt") {
    if (-not (Test-Path (Join-Path $app $f))) { Fail "$f wasn't installed" }
}
Ok "installed"
$userPath = (Get-ItemProperty HKCU:\Environment).Path
if (($userPath -split ";") -notcontains $app) { Fail "the install folder isn't on the user's PATH" }
Ok "insert-coin on PATH (new terminals)"

# Everything Insert Coin writes goes to the throwaway profile from here on
$prof = Join-Path $work "profile"
$env:LOCALAPPDATA = Join-Path $prof "Local"; $env:APPDATA = Join-Path $prof "Roaming"
$env:USERPROFILE = Join-Path $prof "home"; $env:HOME = $env:USERPROFILE
foreach ($d in $env:LOCALAPPDATA, $env:APPDATA, $env:USERPROFILE) { New-Item -ItemType Directory -Force $d | Out-Null }
$env:INSERT_COIN_REGISTRY = "Software\Insert Coin smoke test"
$env:SDL_VIDEODRIVER = "dummy"; $env:SDL_AUDIODRIVER = "dummy"
foreach ($v in "PYTHONUTF8", "PYTHONHOME", "PYTHONPATH", "INSERT_COIN_CONFIG", "INSERT_COIN_SAVES") { Remove-Item "Env:$v" -ErrorAction SilentlyContinue }
$games = Join-Path $env:USERPROFILE "Games"
$game = Join-Path $games "NES\Insert Coin Smoke Test.nes"
New-Item -ItemType Directory -Force (Split-Path $game) | Out-Null
$r = Run (Join-Path $app "python\python.exe") @((Join-Path $here "make_test_rom.py"), $game)
if ($r[0] -ne 0) { Fail "the test game couldn't be made: $($r[1])" }

Write-Host "== $prof"
$r = IC @("--version"); if ($r[1] -notmatch "^Insert Coin \d+\.\d+\.\d+") { Fail "--version said: $($r[1])" }; Ok "--version: $($r[1].Trim())"
$r = IC @("--help"); if ($r[1] -notmatch "--options" -or $r[1] -notmatch "for Windows") { Fail "--help: $($r[1])" }; Ok "--help"
$r = IC @("--no-such-option"); if ($r[0] -eq 0) { Fail "an unknown option was accepted" }; Ok "unknown options refused"

Write-Host "== insert-coin --setup $games"
$r = IC @("--setup", $games); Write-Host ($r[1] -split "\n+" | Where-Object { $_ -notmatch "^  " } | Out-String)
if ($r[1] -notmatch "(?m)^ok  Game databases") { Fail "the game databases weren't fetched" }; Ok "game databases"
if ($r[1] -notmatch "(?m)^ok  Emulator cores: 15 ready") { Fail "not every emulator was installed" }; Ok "15 emulators"
$lib = Join-Path $env:LOCALAPPDATA "Insert Coin\library.json"
$check = "import json, sys; lib, game = sys.argv[1:]; games = [g['path'] for s in json.load(open(lib, encoding='utf-8'))['systems'] for g in s.get('games', [])]; sys.exit(0 if game.replace(chr(92), '/') in games else 1)"
$r = Run (Join-Path $app "python\python.exe") @("-c", $check, $lib, $game)
if ($r[0] -ne 0) { Fail "the test game isn't in the library (its test start failed?)" }
Ok "the test game was test-started (screen lit) and added"

Write-Host "== after the setup"
$r = IC @("--scan"); if ($r[1] -notmatch "(?m)^NES +1 ") { Fail "--scan doesn't list the game: $($r[1])" }; Ok "--scan"
$r = IC @("--options"); if ($r[1] -notmatch "mesen") { Fail "--options doesn't list the emulators" }; Ok "--options"
$r = IC @("--options", "mesen"); if ($r[1] -notmatch "mesen_region = ") { Fail "--options mesen shows no settings" }; Ok "--options mesen"
$r = IC @("--options", "mesen", "mesen_region=PAL"); if ($r[1] -notmatch "mesen_region = PAL") { Fail "a setting couldn't be changed" }; Ok "--options change"
$r = IC @("--log"); if ($r[0] -ne 0) { Fail "--log failed" }; Ok "--log"
$r = IC @("--autostart", "on"); if ($r[0] -ne 0) { Fail "--autostart on: $($r[1])" }
$run = (Get-ItemProperty "HKCU:\$($env:INSERT_COIN_REGISTRY)\Run")."Insert Coin"
if ($run -notlike "*$app\python\pythonw.exe*") { Fail "start on login doesn't start the installed copy: $run" }
$null = IC @("--autostart", "off"); Ok "start on login (pythonw, no console)"
$r = IC @("--copy-art"); if ($r[0] -ne 2) { Fail "a Linux-only option didn't say so" }; Ok "Linux-only options say so"

Write-Host "== uninstall"
if ($env:CI) {                                      # a CI machine: the real start-on-login value, to see it go
    $runKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"
    if (-not (Test-Path $runKey)) { New-Item -Force -Path $runKey | Out-Null }     # (a fresh machine may have none yet)
    New-ItemProperty -Force -Path $runKey -Name "Insert Coin" -Value "smoke test" | Out-Null
}
Uninstall
if (Test-Path (Join-Path $app "insert-coin")) { Fail "the program wasn't removed" }
if (-not (Test-Path $lib)) { Fail "uninstalling removed the player's library" }; Ok "program removed, the player's files kept"
if (((Get-ItemProperty HKCU:\Environment).Path -split ";") -contains $app) { Fail "the install folder is still on PATH" }; Ok "PATH put back"
if ($env:CI) {
    if ((Get-ItemProperty $runKey)."Insert Coin") { Fail "start on login was left behind" }
    Ok "start on login removed"
}
Remove-Item -Recurse -Force "HKCU:\$($env:INSERT_COIN_REGISTRY)" -ErrorAction SilentlyContinue
Write-Host "== all $($script:pass) checks passed"
Remove-Item -Recurse -Force $work -ErrorAction SilentlyContinue
exit 0
