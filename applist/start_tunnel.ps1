param(
    [int]$Port = 8001
)

# Публичная ссылка через бесплатный туннель serveo.net.
# Поднимает локальный HTTP-сервер (внутри туннеля) и SSH-туннель,
# который печатает публичный адрес вида https://xxxx.serveousercontent.com.
# Адрес меняется при каждом запуске, пока не добавить свой SSH-ключ в serveo.

$ErrorActionPreference = "Stop"

$applistDir = $PSScriptRoot
$repoRoot = Split-Path -Parent $applistDir
$python = Join-Path $repoRoot "venv\Scripts\python.exe"

if (-not (Test-Path $python)) {
    throw "Не найден Python: $python"
}

$env:ULTRACK_PLAIN_HTTP = "1"
$env:ULTRACK_HOST = "127.0.0.1"
$env:ULTRACK_PORT = "$Port"
$env:DJANGO_ALLOWED_HOSTS = "*"
# Схему https Django видит благодаря https_server.py, но на всякий случай
# доверяем любому поддомену туннеля.
$env:DJANGO_CSRF_TRUSTED_ORIGINS = "https://*.serveo.net,https://*.serveousercontent.com"

# Сначала применяем миграции в видимой консоли.
& $python (Join-Path $applistDir "manage.py") migrate --noinput

$server = Start-Process -FilePath $python `
    -ArgumentList "`"$(Join-Path $applistDir 'https_server.py')`"" `
    -WorkingDirectory $applistDir -PassThru -WindowStyle Hidden

if (-not (Get-Command ssh -ErrorAction SilentlyContinue)) {
    Stop-Process -Id $server.Id -Force -ErrorAction SilentlyContinue
    throw "Не найден ssh. Установите OpenSSH Client (Windows 10/11: «Дополнительные компоненты»)."
}

Write-Host "Локальный сервер для туннеля запущен на порту $Port (PID $($server.Id))."
Write-Host "Ниже появится строка 'Forwarding HTTP traffic from https://...' — это публичная ссылка."
Write-Host "Если Serveo закроет туннель, скрипт переподключится автоматически; адрес может измениться."
Write-Host "Для остановки нажмите Ctrl+C (сервер закроется автоматически)."

$sshArgs = @(
    "-o", "StrictHostKeyChecking=no",
    "-o", "ServerAliveInterval=10",
    "-o", "ServerAliveCountMax=6",
    "-o", "ExitOnForwardFailure=yes",
    "-R", "80:127.0.0.1:$Port",
    "serveo.net"
)

try {
    while ($true) {
        Write-Host ("[{0}] Подключаюсь к serveo.net..." -f (Get-Date -Format "HH:mm:ss"))
        & ssh @sshArgs
        Write-Host ("[{0}] Туннель закрылся (код {1}). Повтор через 5 секунд." -f (Get-Date -Format "HH:mm:ss"), $LASTEXITCODE)
        Start-Sleep -Seconds 5
    }
}
finally {
    if (-not $server.HasExited) {
        Stop-Process -Id $server.Id -Force -ErrorAction SilentlyContinue
    }
}
