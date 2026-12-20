param([switch]$CorreoReal)

$ErrorActionPreference = 'Stop'
$raiz = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $raiz 'backend'
$frontend = Join-Path $raiz 'frontend'
$python = Join-Path $backend '.venv\Scripts\python.exe'
$cloudflared = Join-Path $backend 'storage\tools\cloudflared.exe'
$vite = Join-Path $frontend 'node_modules\vite\bin\vite.js'
$logs = Join-Path $backend 'storage\tunnel-logs'
$procesos = @()

foreach ($archivo in @($python, $cloudflared, $vite)) {
    if (-not (Test-Path -LiteralPath $archivo)) {
        throw "Falta una dependencia: $archivo. Consulta la guía de Cloudflare en README.MD."
    }
}
if (-not (Get-Command node -ErrorAction SilentlyContinue)) { throw 'Node.js no está disponible.' }
foreach ($puerto in @(8001, 4180)) {
    $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $puerto)
    try { $listener.Start() } catch { throw "El puerto local $puerto está ocupado." } finally { $listener.Stop() }
}

New-Item -ItemType Directory -Force -Path $logs | Out-Null
$tunnelErr = Join-Path $logs 'cloudflared-error.log'
$tunnelOut = Join-Path $logs 'cloudflared.log'
$oldEnv = @{}
foreach ($key in @('TRUSTED_ORIGINS', 'FRONTEND_BASE_URL', 'SESSION_COOKIE_SECURE', 'EMAIL_MODE', 'VITE_API_TARGET', 'CLOUDFLARE_PREVIEW_HOST')) {
    $oldEnv[$key] = [Environment]::GetEnvironmentVariable($key, 'Process')
}

try {
    Push-Location $frontend
    try { & npm.cmd run build; if ($LASTEXITCODE -ne 0) { throw 'No se pudo compilar el frontend.' } }
    finally { Pop-Location }

    $tunel = Start-Process -FilePath $cloudflared -ArgumentList 'tunnel','--no-autoupdate','--url','http://127.0.0.1:4180' -WorkingDirectory $raiz -WindowStyle Hidden -RedirectStandardOutput $tunnelOut -RedirectStandardError $tunnelErr -PassThru
    $procesos += $tunel
    $url = $null
    for ($i = 0; $i -lt 60 -and -not $url; $i++) {
        if ($tunel.HasExited) { throw "Cloudflare no pudo iniciar. Revisa $tunnelErr." }
        $texto = (Get-Content -LiteralPath $tunnelErr -Raw -ErrorAction SilentlyContinue) + (Get-Content -LiteralPath $tunnelOut -Raw -ErrorAction SilentlyContinue)
        if ($texto -match 'https://[a-z0-9-]+\.trycloudflare\.com') { $url = $Matches[0] }
        if (-not $url) { Start-Sleep -Milliseconds 500 }
    }
    if (-not $url) { throw "Cloudflare no devolvió una dirección a tiempo. Revisa $tunnelErr." }

    $env:TRUSTED_ORIGINS = $url
    $env:FRONTEND_BASE_URL = $url
    $env:SESSION_COOKIE_SECURE = 'true'
    $env:EMAIL_MODE = if ($CorreoReal) { 'smtp' } else { 'file' }
    $env:VITE_API_TARGET = 'http://127.0.0.1:8001'
    $env:CLOUDFLARE_PREVIEW_HOST = ([uri]$url).Host

    if ($CorreoReal) {
        Push-Location $backend
        try {
            & $python -m app.scripts.enviar_correos_tickets --check-smtp
            if ($LASTEXITCODE -ne 0) { throw 'No se pudo verificar Gmail; no se inició el procesador.' }
        } finally { Pop-Location }
    }

    $api = Start-Process -FilePath $python -ArgumentList '-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8001' -WorkingDirectory $backend -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logs 'api.log') -RedirectStandardError (Join-Path $logs 'api-error.log') -PassThru
    $procesos += $api
    $node = (Get-Command node).Source
    $ui = Start-Process -FilePath $node -ArgumentList "`"$vite`"",'preview','--host','127.0.0.1','--port','4180','--strictPort' -WorkingDirectory $frontend -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logs 'frontend.log') -RedirectStandardError (Join-Path $logs 'frontend-error.log') -PassThru
    $procesos += $ui

    $ready = $false
    for ($i = 0; $i -lt 40 -and -not $ready; $i++) {
        if ($api.HasExited -or $ui.HasExited -or $tunel.HasExited) { throw "Un servicio terminó inesperadamente. Revisa $logs." }
        try {
            $status = Invoke-RestMethod -Uri 'http://127.0.0.1:4180/api/health' -Headers @{ Host = ([uri]$url).Host } -TimeoutSec 2
            if ($status.estado -eq 'ok') { $ready = $true }
        } catch { Start-Sleep -Milliseconds 500 }
    }
    if (-not $ready) { throw "La aplicación no respondió a tiempo. Revisa $logs." }

    if ($CorreoReal) {
        $worker = Start-Process -FilePath $python -ArgumentList '-m','app.scripts.enviar_correos_tickets','--live' -WorkingDirectory $backend -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logs 'correo.log') -RedirectStandardError (Join-Path $logs 'correo-error.log') -PassThru
        $procesos += $worker
        Start-Sleep -Seconds 2
        if ($worker.HasExited) { throw "El procesador de correo no pudo iniciar. Revisa $logs." }
    }

    Write-Host "`nAplicación disponible en: $url"
    Write-Host 'Mantén esta ventana abierta. Para detener el acceso, presiona Ctrl+C.'
    if ($CorreoReal) { Write-Host 'El procesador de correos está activo en modo SMTP.' }
    else { Write-Host 'El correo de pruebas se guarda localmente; no se envía por SMTP.' }
    while (-not $api.HasExited -and -not $ui.HasExited -and -not $tunel.HasExited -and (-not $CorreoReal -or -not $worker.HasExited)) { Start-Sleep -Seconds 2 }
    throw "Un servicio se detuvo. Revisa $logs."
}
finally {
    foreach ($proceso in $procesos) {
        if ($proceso -and -not $proceso.HasExited) { Stop-Process -Id $proceso.Id -ErrorAction SilentlyContinue }
    }
    foreach ($key in $oldEnv.Keys) { [Environment]::SetEnvironmentVariable($key, $oldEnv[$key], 'Process') }
}
