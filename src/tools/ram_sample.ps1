# RAM / commit / VRAM sampler for streaming measurements (research/terrain/streaming.md "Per-cell cost" and "Acceptance test").
# Scripts cannot run with -File on this machine (execution policy), so it is started like machine_snapshot.ps1, parameters in environment variables:
#   powershell -NoProfile -Command "$env:RS_OUT='<csv>'; $env:RS_STOP='<stopfile>'; Get-Content -Raw 'src/tools/ram_sample.ps1' | Invoke-Expression"
# Env: RS_OUT (csv, required), RS_INTERVAL (s, default 2), RS_STOP (stop file path, optional), RS_MAX (max seconds, default 3600).
# One CSV row per sample: local time, game and editor working set + private bytes (MB), system available RAM, system commit used and limit (MB),
# pagefile in use (MB) and GPU memory used (MB, nvidia-smi, whole GPU). Private bytes (commit) is the number that matters: the working set
# is trimmed by Windows under memory pressure (research/terrain/import_biome_batches.md "RAM limit reached"). Stops when RS_STOP exists or after RS_MAX s.
$rsOut = $env:RS_OUT
if (-not $rsOut) { throw "RS_OUT not set" }
$rsInterval = 2; if ($env:RS_INTERVAL) { $rsInterval = [int]$env:RS_INTERVAL }
$rsMax = 3600; if ($env:RS_MAX) { $rsMax = [int]$env:RS_MAX }
$rsStop = $env:RS_STOP
$rsStart = Get-Date
if (-not (Test-Path $rsOut)) {
    "time,game_ws_mb,game_priv_mb,editor_ws_mb,editor_priv_mb,sys_avail_mb,sys_commit_used_mb,sys_commit_limit_mb,pagefile_used_mb,gpu_used_mb" | Set-Content -Path $rsOut -Encoding ascii
}
function Get-ProcSumMB($name, $prop) {
    # 'UnrealEditor' also covers the cook process UnrealEditor-Cmd
    $names = @($name); if ($name -eq 'UnrealEditor') { $names = @('UnrealEditor', 'UnrealEditor-Cmd') }
    $p = Get-Process -Name $names -ErrorAction SilentlyContinue
    if (-not $p) { return 0 }
    return [math]::Round((($p | Measure-Object $prop -Sum).Sum) / 1MB)
}
while ($true) {
    if ($rsStop -and (Test-Path $rsStop)) { break }
    if (((Get-Date) - $rsStart).TotalSeconds -gt $rsMax) { break }
    $os = Get-CimInstance Win32_OperatingSystem
    $pf = Get-CimInstance Win32_PageFileUsage | Select-Object -First 1
    $gpu = ""
    try { $gpu = (& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits 2>$null | Select-Object -First 1).Trim() } catch { $gpu = "" }
    $limit = [math]::Round($os.TotalVirtualMemorySize / 1KB)
    $used = [math]::Round(($os.TotalVirtualMemorySize - $os.FreeVirtualMemory) / 1KB)
    $row = "{0},{1},{2},{3},{4},{5},{6},{7},{8},{9}" -f (Get-Date -Format 's'),
        (Get-ProcSumMB 'Subnautica2-Win64-Shipping' 'WorkingSet64'), (Get-ProcSumMB 'Subnautica2-Win64-Shipping' 'PrivateMemorySize64'),
        (Get-ProcSumMB 'UnrealEditor' 'WorkingSet64'), (Get-ProcSumMB 'UnrealEditor' 'PrivateMemorySize64'),
        [math]::Round($os.FreePhysicalMemory / 1KB), $used, $limit, $pf.CurrentUsage, $gpu
    Add-Content -Path $rsOut -Value $row
    Start-Sleep -Seconds $rsInterval
}
