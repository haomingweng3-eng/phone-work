$ErrorActionPreference = 'Stop'
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$daemon = Join-Path $scriptDir 'pc_bridge_daemon.py'
$py = 'D:\phone-work\cloud-backend\.venv\Scripts\pythonw.exe'
if (-not (Test-Path $py)) { $py = 'D:\phone-work\cloud-backend\.venv\Scripts\python.exe' }

# Stop existing pc_bridge_daemon instances first
Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*pc_bridge_daemon.py*' } | ForEach-Object {
    Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
}
Start-Sleep -Milliseconds 300

$res = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{
    CommandLine = "`"$py`" `"$daemon`""
    CurrentDirectory = $scriptDir
}
if ($res.ReturnValue -ne 0) {
    throw "Failed to launch PC Bridge daemon (rc=$($res.ReturnValue))"
}
Write-Host "Phone Work PC Bridge started (PID=$($res.ProcessId)). Authorized roots: Desktop & Documents."
