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

Write-Host "Локальный сервер для туннеля запущен на порту $Port (PID $($server.Id))."
Write-Host "Ниже появится строка 'Forwarding HTTP traffic from https://...' — это публичная ссылка."
Write-Host "Для остановки нажмите Ctrl+C (сервер закроется автоматически)."

try {
    & ssh -o StrictHostKeyChecking=no -o ServerAliveInterval=10 -o ServerAliveCountMax=6 -R "80:127.0.0.1:$Port" serveo.net
}
finally {
    if (-not $server.HasExited) {
        Stop-Process -Id $server.Id -Force -ErrorAction SilentlyContinue
    }
}
