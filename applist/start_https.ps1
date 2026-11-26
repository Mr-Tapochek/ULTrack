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

function Get-LanIps {
    # IPv4-адреса компьютера без loopback и автоконфигурации 169.254.x.x.
    @(Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
        Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254.*' } |
        ForEach-Object { $_.IPAddress })
}

# OpenSSL пишет прогресс в stderr; при $ErrorActionPreference='Stop' PowerShell
# считает это ошибкой, поэтому на время вызова снимаем строгость.
function Invoke-Openssl {
    param([string[]]$Arguments)
    $oldPreference = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & $openssl @Arguments 2>$null
        if ($LASTEXITCODE -ne 0) {
            throw "openssl завершился с кодом $LASTEXITCODE"
        }
    }
    finally {
        $ErrorActionPreference = $oldPreference
    }
}

function New-Certificate {
    $ips = @(Get-LanIps | ForEach-Object { "IP:$_" })
    $sanParts = @("DNS:localhost", "IP:127.0.0.1") + $ips
    $san = $sanParts -join ","
    Write-Host "Создаю сертификат с адресами: $san"
    Invoke-Openssl @(
        "req", "-x509", "-newkey", "rsa:2048", "-nodes",
        "-keyout", $keyFile, "-out", $certFile, "-days", "365",
        "-subj", "/CN=ULTrack", "-addext", "subjectAltName=$san"
    )
}

function Get-CertificateIps {
    # Извлекает IP-адреса из SAN существующего сертификата.
    if (-not (Test-Path $certFile)) { return @() }
    $text = Invoke-Openssl @("x509", "-in", $certFile, "-noout", "-ext", "subjectAltName") | Out-String
    [regex]::Matches($text, 'IP Address:([0-9A-Fa-f\.:]+)') | ForEach-Object { $_.Groups[1].Value }
}

if (-not (Test-Path $certFile) -or -not (Test-Path $keyFile)) {
    New-Certificate
}
else {
    # Если LAN-IP изменился, старый сертификат не покрывает новый адрес:
    # браузер откажется подключаться. Пересоздаём сертификат автоматически.
    $certIps = @(Get-CertificateIps)
    $missing = @(Get-LanIps | Where-Object { $certIps -notcontains $_ })
    if ($missing.Count -gt 0) {
        Write-Host "IP изменился ($($missing -join ', ')), а в сертификате его нет — пересоздаю сертификат."
        New-Certificate
    }
}

$env:DJANGO_ALLOWED_HOSTS = "*"
$env:ULTRACK_PORT = "$Port"

& $python (Join-Path $applistDir "manage.py") migrate --noinput
& $python (Join-Path $applistDir "https_server.py")
