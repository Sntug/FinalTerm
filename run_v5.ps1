param([int]$Port = 8505)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$env:MXH_RELEASE = 'v5'
$env:PYTHONPATH = '.;quality/checks;handoff/mxh_contract_v2'
$env:PYTHONIOENCODING = 'utf-8'
$runtimePython = Join-Path $PSScriptRoot '.venv-a4/v5_finalize/runtime_env/Scripts/python.exe'
$runtimeEnv = Join-Path $PSScriptRoot '.venv-a4/v5_finalize/runtime/env.json'
if (Test-Path -LiteralPath $runtimeEnv) {
    $settings = Get-Content -LiteralPath $runtimeEnv -Raw | ConvertFrom-Json
    $env:NEO4J_URI = $settings.NEO4J_URI
    $env:NEO4J_USER = $settings.NEO4J_USER
    $env:NEO4J_PASSWORD = $settings.NEO4J_PASSWORD
    $runtimeStart = Join-Path $PSScriptRoot '.venv-a4/v5_finalize/runtime/start-neo4j.ps1'
    $dbReady = Test-NetConnection -ComputerName '127.0.0.1' -Port 17688 -InformationLevel Quiet -WarningAction SilentlyContinue
    if (-not $dbReady -and (Test-Path -LiteralPath $runtimeStart)) {
        Start-Process -FilePath 'powershell.exe' -ArgumentList @('-NoProfile', '-File', ('"{0}"' -f $runtimeStart)) -WindowStyle Hidden | Out-Null
        $deadline = (Get-Date).AddSeconds(60)
        do {
            Start-Sleep -Seconds 1
            $probe = [System.Net.Sockets.TcpClient]::new()
            try { $dbReady = $probe.ConnectAsync('127.0.0.1', 17688).Wait(300) } catch { $dbReady = $false } finally { $probe.Dispose() }
        } while (-not $dbReady -and (Get-Date) -lt $deadline)
        if (-not $dbReady) { throw 'Neo4j v5 did not become ready; inspect the private runtime logs.' }
    }
}
if (Test-Path -LiteralPath $runtimePython) {
    & $runtimePython -m streamlit run app/Home.py --server.address 127.0.0.1 --server.port $Port
} else {
    python -m streamlit run app/Home.py --server.address 127.0.0.1 --server.port $Port
}
