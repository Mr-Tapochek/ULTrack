param(
    [string]$PublicOrigin = "",
    [int]$Port = 8000
)

$ErrorActionPreference = "Stop"

$applistDir = $PSScriptRoot
$repoRoot = Split-Path -Parent $applistDir
$python = Join-Path $repoRoot "venv\Scripts\python.exe"
$managePy = Join-Path $applistDir "manage.py"

if (-not (Test-Path $python)) {
    throw "Не найден Python: $python"
}

# Разрешаем заход по LAN-IP и по адресу HTTPS-туннеля.
$env:DJANGO_ALLOWED_HOSTS = "*"
if ($PublicOrigin) {
    $env:DJANGO_CSRF_TRUSTED_ORIGINS = $PublicOrigin.TrimEnd('/')
}

& $python $managePy migrate --noinput
& $python $managePy runserver "0.0.0.0:$Port"
