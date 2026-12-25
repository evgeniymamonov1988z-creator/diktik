<#
.SYNOPSIS
    Подписывает установщики сертификатом GlobalSign Code Signing (ключ на Рутокене) и проверяет подпись.

.DESCRIPTION
    Два режима работы:

      1) SIGN_PIN задан (рекомендуется для CI) — подпись через jsign и PKCS#11-библиотеку
         Рутокена (rtpkcs11ecp.dll). PIN берётся из переменной окружения SIGN_PIN
         (в GitHub Actions — из секрета репозитория SIGN_PIN). Полностью автоматический режим.
         Учтите: PIN передаётся jsign в командной строке, поэтому запускать это стоит только
         на выделенном self-hosted раннере.

      2) SIGN_PIN не задан — подпись через signtool sign /a (сертификат из хранилища
         CurrentUser\My). PIN пользователь вводит в окне Рутокена.
         Нужен установленный signtool (SIGNTOOL_PATH или C:\Users\evgen\signing-tools\signtool\signtool.exe).

    После подписи каждый файл проверяется: статус подписи Valid, отпечаток сертификата
    должен совпадать с FEEB0D4D2E91BF4CEAC5F204C0131A5F33AC4799, должна быть метка времени.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Path,
    [string]$Filter = '*.exe'
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$ExpectedThumbprint = 'FEEB0D4D2E91BF4CEAC5F204C0131A5F33AC4799'
$TsaUrl             = 'http://timestamp.globalsign.com/tsa/r45standard'
$Pkcs11Library      = if ($env:RUTOKEN_PKCS11) { $env:RUTOKEN_PKCS11 } else { 'C:\Windows\System32\rtpkcs11ecp.dll' }
$JsignVersion       = '7.7'
$JsignUrl           = "https://github.com/ebourg/jsign/releases/download/$JsignVersion/jsign-$JsignVersion.jar"
$JsignSha256        = '61045bff112a523422fc0a8aa90b45c3606666608ad07b180809adc25dea4db1'

$files = @(Get-ChildItem -LiteralPath $Path -Filter $Filter -File | Sort-Object Name)
if ($files.Count -eq 0) { throw "В '$Path' нет файлов по маске '$Filter'" }
$paths = @($files | ForEach-Object { $_.FullName })

function Find-Java {
    $cmd = Get-Command java.exe -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    if ($env:JAVA_HOME) {
        $p = Join-Path $env:JAVA_HOME 'bin\java.exe'
        if (Test-Path -LiteralPath $p) { return $p }
    }
    throw 'java.exe не найден (для jsign нужен JDK 11+)'
}

function Find-Signtool {
    if ($env:SIGNTOOL_PATH -and (Test-Path -LiteralPath $env:SIGNTOOL_PATH)) { return $env:SIGNTOOL_PATH }
    $cmd = Get-Command signtool.exe -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $candidates = @(
        'C:\Users\evgen\signing-tools\signtool\signtool.exe',
        (Join-Path $env:USERPROFILE 'signing-tools\signtool\signtool.exe')
    )
    $sdk = Get-ChildItem 'C:\Program Files (x86)\Windows Kits\10\bin\*\x64\signtool.exe' -ErrorAction SilentlyContinue
    if ($sdk) { $candidates += @($sdk | ForEach-Object { $_.FullName }) }
    foreach ($c in $candidates) { if ($c -and (Test-Path -LiteralPath $c)) { return $c } }
    return $null
}

function Get-JsignJar {
    $dir = if ($env:RUNNER_TOOL_CACHE) { $env:RUNNER_TOOL_CACHE } else { Join-Path ([IO.Path]::GetTempPath()) 'jsign' }
    $jar = Join-Path $dir "jsign-$JsignVersion.jar"
    if (-not (Test-Path -LiteralPath $jar)) {
        New-Item -ItemType Directory -Force -Path $dir | Out-Null
        Write-Host "Скачиваю jsign $JsignVersion : $JsignUrl"
        try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch { }
        Invoke-WebRequest -Uri $JsignUrl -OutFile $jar -UseBasicParsing
    }
    $hash = (Get-FileHash -LiteralPath $jar -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($hash -ne $JsignSha256) { throw "SHA-256 jsign не совпала: $hash" }
    return $jar
}

if ($env:SIGN_PIN) {
    Write-Host "Режим: jsign + PKCS#11 ($Pkcs11Library)"
    if (-not (Test-Path -LiteralPath $Pkcs11Library)) { throw "Не найдена библиотека PKCS#11: $Pkcs11Library" }
    $java = Find-Java
    $jar = Get-JsignJar
    $cfg = Join-Path ([IO.Path]::GetTempPath()) 'rutoken-pkcs11.cfg'
    @('name = RutokenECP', "library = $Pkcs11Library") | Set-Content -LiteralPath $cfg -Encoding Ascii
    $jsignArgs = @(
        '-jar', $jar,
        '--keystore', $cfg,
        '--storetype', 'PKCS11',
        '--storepass', $env:SIGN_PIN,
        '--alg', 'SHA-256',
        '--tsaurl', $TsaUrl,
        '--tsmode', 'RFC3161',
        '--replace'
    )
    if ($env:SIGN_ALIAS) { $jsignArgs += @('--alias', $env:SIGN_ALIAS) }
    $jsignArgs += $paths
    & $java @jsignArgs
    if ($LASTEXITCODE -ne 0) { throw "jsign завершился с кодом $LASTEXITCODE" }
} else {
    Write-Host 'Режим: signtool sign /a (PIN вводится в окне Рутокена)'
    $signtool = Find-Signtool
    if (-not $signtool) { throw 'signtool.exe не найден (задайте SIGNTOOL_PATH)' }
    $signArgs = @('sign', '/a', '/tr', $TsaUrl, '/td', 'SHA256', '/fd', 'SHA256') + $paths
    & $signtool @signArgs
    if ($LASTEXITCODE -ne 0) { throw "signtool завершился с кодом $LASTEXITCODE" }
}

$failed = 0
foreach ($f in $files) {
    $sig = Get-AuthenticodeSignature -LiteralPath $f.FullName
    $ok = ($sig.Status -eq 'Valid') -and
          ($null -ne $sig.SignerCertificate) -and
          ($sig.SignerCertificate.Thumbprint -eq $ExpectedThumbprint) -and
          ($null -ne $sig.TimeStamperCertificate)
    if ($ok) {
        Write-Host ("OK   {0} | {1} | сертификат {2}" -f $f.Name, $sig.Status, $sig.SignerCertificate.Thumbprint)
    } else {
        $failed++
        $signer = if ($sig.SignerCertificate) { $sig.SignerCertificate.Subject } else { '<нет>' }
        Write-Host ("FAIL {0} | status={1} | signer={2} | {3}" -f $f.Name, $sig.Status, $signer, $sig.StatusMessage)
    }
}
if ($failed -gt 0) { throw "Проверку не прошли файлов: $failed" }
Write-Host ("Подписано и проверено файлов: " + $files.Count)
