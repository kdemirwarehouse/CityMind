# CityMind demosu: servisleri başlatır, bitmiş bir demo koşusu hazırlar, ekranı açar.
# Kullanım:  .\scripts\demo.ps1          (hazır demo koşusu varsa onu kullanır)
#            .\scripts\demo.ps1 -Yeni    (yeni bir koşu üretir, eskisini silmez)
param(
    [switch]$Yeni,
    [switch]$TarayiciAcma
)

$root = Split-Path -Parent $PSScriptRoot
$oncekiPort = $env:CITYMIND_PORT

function Test-BosPort([int]$Port) {
    if (Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue) { return $false }
    $dinleyici = New-Object System.Net.Sockets.TcpListener([System.Net.IPAddress]::Loopback, $Port)
    try { $dinleyici.Start(); $dinleyici.Stop(); return $true } catch { return $false }
}

function Test-BitmisKosu([string]$Klasor) {
    $manifest = Join-Path $Klasor 'manifest.json'
    $telemetri = Join-Path $Klasor 'telemetry.jsonl'
    if (-not ((Test-Path $manifest) -and (Test-Path $telemetri))) { return $false }
    if ((Get-Item $telemetri).Length -eq 0) { return $false }
    return (Get-Content $manifest -Raw | ConvertFrom-Json).status -eq 'completed'
}

Push-Location $root
try {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { throw 'Docker kurulu değil.' }
    docker info --format '{{.ServerVersion}}' | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Docker çalışmıyor. Docker Desktop''ı açıp tekrar deneyin.' }

    # Bu proje zaten çalışıyorsa aynı portta kalır; yoksa boş bir port seçilir.
    $port = 0
    if (docker compose ps --status running --quiet backend) {
        if ("$(docker compose port backend 8000)" -match ':(\d+)$') { $port = [int]$Matches[1] }
    }
    if ($port -eq 0) {
        $istenen = 8000
        if ($oncekiPort) { $istenen = [int]$oncekiPort }
        $port = @($istenen) + (8010..8099) | Where-Object { Test-BosPort $_ } | Select-Object -First 1
        if (-not $port) { throw 'Boş port bulunamadı.' }
        if ($port -ne $istenen) { Write-Host "Port $istenen dolu, $port kullanılacak." }
    }
    $env:CITYMIND_PORT = "$port"

    Write-Host 'Servisler başlatılıyor (ilk seferde birkaç dakika sürebilir)...'
    docker compose up --build --detach
    if ($LASTEXITCODE -ne 0) { throw 'docker compose başlatılamadı. Ayrıntı için yukarıdaki çıktıya bakın.' }

    # "localhost" Windows'ta önce IPv6'yı deneyip 2 saniye gecikebiliyor.
    $adres = "http://127.0.0.1:$port/dashboard/"
    $hazir = $false
    foreach ($deneme in 1..60) {
        try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 $adres | Out-Null; $hazir = $true; break }
        catch { Start-Sleep -Seconds 1 }
    }
    if (-not $hazir) { throw "Ekran açılmadı: $adres  (docker compose logs backend)" }

    $kosu = 'build/demo-run'
    $tamYol = Join-Path $root 'build\demo-run'
    $dolu = (Test-Path $tamYol) -and (Get-ChildItem -Force $tamYol | Select-Object -First 1)
    $bitmis = Test-BitmisKosu $tamYol
    if ($Yeni -or ($dolu -and -not $bitmis)) {
        # Koşu dolu klasöre yazamaz; eskiyi silmek yerine yeni klasör açılır.
        if ($dolu) {
            $kosu = 'build/demo-run-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
            $tamYol = Join-Path $root $kosu.Replace('/', '\')
        }
        $bitmis = $false
    }
    if (-not $bitmis) {
        Write-Host "Demo koşusu üretiliyor: $kosu"
        docker compose run --rm -T prepare python -m simulator.sumo.run --output $kosu
        if ($LASTEXITCODE -ne 0) { throw 'Demo koşusu üretilemedi.' }
        if (-not (Test-BitmisKosu $tamYol)) { throw "Koşu tamamlanmadı: $tamYol" }
    }

    $dosya = Join-Path $tamYol 'telemetry.jsonl'
    Set-Clipboard -Value $dosya -ErrorAction SilentlyContinue
    if (-not $TarayiciAcma) { Start-Process $adres }

    Write-Host ''
    Write-Host "Ekran : $adres"
    Write-Host "Dosya : $dosya  (panoya kopyalandı)"
    Write-Host 'Ekranda "Bitmiş koşuyu aç" > dosya adı kutusuna Ctrl+V, Enter > "Oynat".'
}
catch {
    Write-Host "Hata: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
finally {
    $env:CITYMIND_PORT = $oncekiPort
    Pop-Location
}
