param(
    [int]$Port = 8000
)

$ErrorActionPreference = "Stop"

$applistDir = $PSScriptRoot
$repoRoot = Split-Path -Parent $applistDir
$python = Join-Path $repoRoot "venv\Scripts\python.exe"
$certDir = Join-Path $applistDir ".https"
$certFile = Join-Path $certDir "cert.pem"
$keyFile = Join-Path $certDir "key.pem"

if (-not (Test-Path $python)) {
    throw "Не найден Python: $python"
}

New-Item -ItemType Directory -Path $certDir -Force | Out-Null

$openssl = (Get-Command openssl -ErrorAction SilentlyContinue | Select-Object -First 1).Source
if (-not $openssl) {
    $gitOpenSsl = "C:\Program Files\Git\usr\bin\openssl.exe"
    if (Test-Path $gitOpenSsl) { $openssl = $gitOpenSsl }
}
if (-not $openssl) {
    throw "Не найден openssl. Установите Git for Windows или openssl."
}

if (-not (Test-Path $certFile) -or -not (Test-Path $keyFile)) {
    $ips = @(Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
        Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' } |
        ForEach-Object { "IP:$($_.IPAddress)" })
    $sanParts = @("DNS:localhost", "IP:127.0.0.1") + $ips
    $san = $sanParts -join ","

    # OpenSSL пишет прогресс генерации ключа в stderr; при $ErrorActionPreference='Stop'
    # PowerShell считает это ошибкой, поэтому на время вызова снимаем строгость.
    $oldPreference = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & $openssl req -x509 -newkey rsa:2048 -nodes `
            -keyout $keyFile -out $certFile -days 365 `
            -subj "/CN=ULTrack" -addext "subjectAltName=$san" 2>$null
        if ($LASTEXITCODE -ne 0) {
            throw "Не удалось создать сертификат (openssl, код $LASTEXITCODE)"
        }
    }
    finally {
        $ErrorActionPreference = $oldPreference
    }
}

$env:DJANGO_ALLOWED_HOSTS = "*"
$env:ULTRACK_PORT = "$Port"

& $python (Join-Path $applistDir "manage.py") migrate --noinput
& $python (Join-Path $applistDir "https_server.py")
