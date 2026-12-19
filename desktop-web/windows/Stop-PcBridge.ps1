$stopped = 0
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*pc_bridge_daemon.py*' } | ForEach-Object {
    Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
    $stopped++
}
Write-Host "Stopped $stopped PC Bridge process(es)."
