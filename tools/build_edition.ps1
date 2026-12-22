param([ValidateSet('demo','full')][string]$Edition)
$ErrorActionPreference = 'Stop'
$isDemo = $Edition -eq 'demo'

# Переключаем DEMO_EDITION в demo_mark.py ПЕРЕД компиляцией.
$modeFile = Join-Path $PWD 'demo_mark.py'
$source = [IO.File]::ReadAllText($modeFile)
$mode = if ($isDemo) { 'True' } else { 'False' }
$source = $source -replace 'DEMO_EDITION = (True|False)', ('DEMO_EDITION = ' + $mode)
[IO.File]::WriteAllText($modeFile, $source, (New-Object Text.UTF8Encoding $false))

if (-not (Test-Path 'jre')) { throw 'jre folder missing (prepare job artifact)' }
if (-not (Test-Path 'models')) { throw 'models folder missing (prepare job artifact)' }

$flags = @(
  '--standalone',
  '--assume-yes-for-downloads',
  '--enable-plugin=tk-inter',
  '--include-package=filelock',
  '--include-package=huggingface_hub',
  '--include-package=faster_whisper',
  '--include-package-data=faster_whisper',
  '--include-module=demo_mark',
  '--windows-icon-from-ico=diktik.ico',
  '--windows-console-mode=disable',
  '--company-name=Mamonov Software',
  '--product-name=VoiceNote',
  '--file-description=VoiceNote - speech to text',
  '--file-version=1.0.0.0',
  '--product-version=1.0.0.0',
  '--copyright=Copyright (c) Evgeniy Mamonov. All rights reserved.',
  '--output-dir=dist',
  '--output-filename=diktik.exe'
)
python -m nuitka @flags diktik.py
if ($LASTEXITCODE -ne 0) { throw 'Nuitka compilation failed' }

$dist = 'dist\diktik.dist'
if (-not (Test-Path $dist)) { throw 'build folder not found' }
if (Test-Path 'dist\Diktik') { Remove-Item 'dist\Diktik' -Recurse -Force }
Rename-Item -LiteralPath $dist -NewName 'Diktik' -Force
Copy-Item -Path 'jre' -Destination 'dist\Diktik\jre' -Recurse -Force
Copy-Item -Path 'models' -Destination 'dist\Diktik\models' -Recurse -Force

function Sign-File($file) {
  if ($env:SIGN_PFX_BASE64 -and $env:SIGN_PFX_PASSWORD) {
    $pfx = Join-Path $env:RUNNER_TEMP ('sign-' + $Edition + '.pfx')
    [IO.File]::WriteAllBytes($pfx, [Convert]::FromBase64String($env:SIGN_PFX_BASE64))
    $cert = New-Object Security.Cryptography.X509Certificates.X509Certificate2($pfx, $env:SIGN_PFX_PASSWORD, 'Exportable,PersistKeySet')
    $sig = Set-AuthenticodeSignature -FilePath $file -Certificate $cert -TimestampServer 'http://timestamp.digicert.com'
    if (-not $sig.SignerCertificate -or $sig.SignerCertificate.Thumbprint -ne $cert.Thumbprint) { throw 'Signing failed' }
    Write-Host ('Signature status: ' + $sig.Status)
    Remove-Item $pfx -Force
  }
}
Sign-File (Join-Path $PWD 'dist\Diktik\diktik.exe')

$out = Join-Path $PWD 'dist'
$appId = if ($isDemo) { 'DiktikDemo' } else { 'Diktik' }
$appName = if ($isDemo) { 'Diktik / VoiceNote DEMO' } else { 'Diktik / VoiceNote' }
$shortEn = if ($isDemo) { 'VoiceNote DEMO' } else { 'VoiceNote' }
$shortRu = if ($isDemo) { 'Диктик ДЕМО' } else { 'Диктик' }
$baseName = if ($isDemo) { 'Ustanovka Diktik VoiceNote' } else { 'Diktik-Full-Setup' }
$defaultDir = if ($isDemo) { '{autopf}\DiktikDemo' } else { '{autopf}\Diktik' }
$iss = @"
[Setup]
AppId=$appId
AppName=$appName
AppVersion=1.0.0
AppPublisher=Mamonov Software
DefaultDirName=$defaultDir
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\diktik.exe
OutputDir=$out
OutputBaseFilename=$baseName
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
SetupIconFile=$PWD\diktik.ico
PrivilegesRequired=lowest
ShowLanguageDialog=no
[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"
[CustomMessages]
en.AppShortcut=$shortEn
ru.AppShortcut=$shortRu
[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
[InstallDelete]
Type: files; Name: "{app}\demo.flag"
Type: files; Name: "{app}\full.flag"
Type: files; Name: "{app}\license_AG.dat"
Type: files; Name: "{userappdata}\MAMONOV\.demo_date_AG"
[Registry]
Root: HKCU; Subkey: "Software\MAMONOV"; ValueName: "first_AG"; Flags: deletevalue
[Files]
Source: "$PWD\dist\Diktik\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{group}\{cm:AppShortcut}"; Filename: "{app}\diktik.exe"
Name: "{autodesktop}\{cm:AppShortcut}"; Filename: "{app}\diktik.exe"; Tasks: desktopicon
[Run]
Filename: "{app}\diktik.exe"; Description: "{cm:LaunchProgram,Diktik}"; Flags: nowait postinstall skipifsilent
"@
$issPath = Join-Path $env:RUNNER_TEMP ($Edition + '.iss')
[IO.File]::WriteAllText($issPath, $iss, (New-Object Text.UTF8Encoding $true))
$iscc = @('C:\Program Files (x86)\Inno Setup 6\ISCC.exe', 'C:\Program Files\Inno Setup 6\ISCC.exe') | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { choco install innosetup -y --no-progress; if ($LASTEXITCODE -ne 0) { throw 'Inno Setup installation failed' }; $iscc = 'C:\Program Files (x86)\Inno Setup 6\ISCC.exe' }
& $iscc $issPath
if ($LASTEXITCODE -ne 0) { throw 'Installer compilation failed' }
$installer = "$out\$baseName.exe"
if (-not (Test-Path $installer)) { throw ('Installer missing: ' + $installer) }
Sign-File $installer

$check = Join-Path $env:RUNNER_TEMP ('installed-' + $Edition)
if (Test-Path $check) { Remove-Item $check -Recurse -Force }
New-Item -ItemType Directory $check -Force | Out-Null
foreach ($name in @('demo.flag','full.flag','license_AG.dat')) { Set-Content "$check\$name" 'obsolete-test-state' }
$p = Start-Process $installer -ArgumentList @('/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/SP-',"/DIR=`"$check`"") -Wait -PassThru
if ($p.ExitCode -ne 0) { throw 'Installer test failed' }
foreach ($name in @('demo.flag','full.flag','license_AG.dat')) { if (Test-Path "$check\$name") { throw ('Obsolete marker retained: ' + $name) } }
if ((Get-FileHash "$check\diktik.exe").Hash -ne (Get-FileHash 'dist\Diktik\diktik.exe').Hash) { throw 'Installed binary hash differs' }

Write-Host "Verified $Edition installer: no trial markers; DEMO_EDITION = $mode."
