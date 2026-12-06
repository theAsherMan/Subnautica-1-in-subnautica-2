# Manual play of a Subnautica 2 copy outside Steam's library (the old build that matches the 5.6 modkit, research/code/modkit_build_141370.md).
# Copy this file beside Subnautica2-Win64-Shipping.exe and point a desktop shortcut at:
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "<that folder>\play_sn2_mod.ps1"
# Why: the game quits with "The game was not started via the platform launcher and will be closed." whenever SteamAPI does not initialize,
# i.e. when the Steam client is not running + logged in, or SteamAppId is unset (steam_appid.txt alone is not enough). Same steps as
# launch_game.sh / ensure_steam in autotest_lib.sh: start Steam minimized if needed, wait for a logged-in user, then start the exe with
# SteamAppId/SteamGameId set.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName PresentationFramework
function Fail($m) { [System.Windows.MessageBox]::Show($m, 'Subnautica 2 mod') | Out-Null; exit 1 }
$exe = Join-Path $PSScriptRoot 'Subnautica2-Win64-Shipping.exe'
if (-not (Test-Path $exe)) { Fail "Subnautica2-Win64-Shipping.exe was not found beside this script ($PSScriptRoot)." }
# A game that was just closed keeps running without a window for up to ~2.5 min while it frees its memory (2026-12-06: log closed 13:11:05,
# process gone 13:12:40): wait for that one instead of refusing; refuse only a game that still has a window.
$t0 = Get-Date
while ($g = Get-Process 'Subnautica2-Win64-Shipping' -ErrorAction SilentlyContinue) {
    if (@($g | Where-Object { $_.MainWindowHandle -ne 0 }).Count -gt 0) { Fail 'Subnautica 2 is already running.' }
    if (((Get-Date) - $t0).TotalSeconds -gt 300) { Fail 'The previous Subnautica 2 is still shutting down after 5 minutes. End Subnautica2-Win64-Shipping.exe in Task Manager, then try again.' }
    Start-Sleep -Seconds 2
}

function Test-SteamReady {
    if (-not (Get-Process steam -ErrorAction SilentlyContinue)) { return $false }
    $u = (Get-ItemProperty 'HKCU:\Software\Valve\Steam\ActiveProcess' -ErrorAction SilentlyContinue).ActiveUser
    return ($u -and $u -ne 0)
}
if (-not (Test-SteamReady)) {
    if (-not (Get-Process steam -ErrorAction SilentlyContinue)) {
        $steam = (Get-ItemProperty 'HKCU:\Software\Valve\Steam' -ErrorAction SilentlyContinue).SteamExe
        if (-not $steam -or -not (Test-Path $steam)) { Fail 'Steam is not running and steam.exe was not found. Start Steam, then try again.' }
        Start-Process -FilePath $steam -ArgumentList '-silent'
    }
    $t0 = Get-Date
    while (-not (Test-SteamReady)) {
        if (((Get-Date) - $t0).TotalSeconds -gt 180) { Fail 'Steam did not start and log in within 3 minutes. Log in to Steam, then try again.' }
        Start-Sleep -Seconds 2
    }
}
$env:SteamAppId = '1962700'
$env:SteamGameId = '1962700'
if ($args.Count -gt 0) { Start-Process -FilePath $exe -WorkingDirectory $PSScriptRoot -ArgumentList $args }
else { Start-Process -FilePath $exe -WorkingDirectory $PSScriptRoot }
