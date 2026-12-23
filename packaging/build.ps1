# Builds the app (PyInstaller), checks the build with --self-check, then makes the installer (Inno Setup).
# Usage, from the project folder:  powershell -ExecutionPolicy Bypass -File packaging\build.ps1
# Output: dist\AIMeetingAssistant\ (the app) and dist\AIMeetingAssistant-Setup-<version>.exe (the installer)
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"
Set-Location $root

# Build caches and temporary files stay on the project's drive (C: may be nearly full)
$tmp = Join-Path $root ".build-tmp"
New-Item -ItemType Directory -Force $tmp | Out-Null
$env:TEMP = $tmp
$env:TMP = $tmp
$env:PYINSTALLER_CONFIG_DIR = Join-Path $tmp "pyinstaller"

$version = & $python -c "from app.settings import APP_VERSION; print(APP_VERSION)"
Write-Host "Building AI Meeting Assistant $version"
& $python -m PyInstaller --noconfirm --clean --log-level WARN --distpath (Join-Path $root "dist") `
    --workpath (Join-Path $tmp "work") (Join-Path $PSScriptRoot "AIMeetingAssistant.spec")
if ($LASTEXITCODE) { throw "PyInstaller failed" }

$exe = Join-Path $root "dist\AIMeetingAssistant\AIMeetingAssistant.exe"
$report = Join-Path $root "dist\self-check.txt"
& $exe --self-check $report | Out-Null  # piping makes PowerShell wait for the windowed app
$checkFailed = $LASTEXITCODE
Get-Content $report
if ($checkFailed) { throw "The built app failed its self-check (see above and %LOCALAPPDATA%\AIMeetingAssistant\app.log)" }

# Inno Setup can be installed anywhere: its uninstall entry says where
$innoDirs = "HKCU:\Software", "HKLM:\Software", "HKLM:\Software\WOW6432Node" | ForEach-Object {
    (Get-ItemProperty "$_\Microsoft\Windows\CurrentVersion\Uninstall\Inno Setup 6_is1" -ErrorAction SilentlyContinue).InstallLocation }
$iscc = @($env:ISCC) + ($innoDirs | Where-Object { $_ } | ForEach-Object { Join-Path $_ "ISCC.exe" }) +
        @((Get-Command iscc.exe -ErrorAction SilentlyContinue).Source) |
        Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup 6 not found: install it (winget install JRSoftware.InnoSetup) or set `$env:ISCC" }
& $iscc /Q "/DAppVersion=$version" (Join-Path $PSScriptRoot "installer.iss")
if ($LASTEXITCODE) { throw "Inno Setup failed" }
Get-Item (Join-Path $root "dist\AIMeetingAssistant-Setup-$version.exe") | Select-Object Name, @{n = "MB"; e = { [math]::Round($_.Length / 1MB) } }
