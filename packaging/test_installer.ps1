# Installer round trip: silent install -> self-check with models -> real start -> uninstall blocked while running
# -> uninstall -> everything gone. Settings / logs go to a test folder; your own data isn't touched. It briefly adds a
# Start menu entry and an uninstall entry for your account (removed again at the end).
# Usage, after packaging\build.ps1:  powershell -ExecutionPolicy Bypass -File packaging\test_installer.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot
$version = & "$root\.venv\Scripts\python.exe" -c "import sys; sys.path.insert(0, r'$root'); from app.settings import APP_VERSION; print(APP_VERSION)"
$setup = "$root\dist\AIMeetingAssistant-Setup-$version.exe"
$test = "$root\.build-tmp\install-test"
$dir = "$test\app"
$data = "$test\data"
Remove-Item $test -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force "$data\roam\AIMeetingAssistant", "$data\local" | Out-Null
"[ai]`r`nprovider=pytest-unconfigured" | Set-Content "$data\roam\AIMeetingAssistant\settings.ini" -Encoding ascii

function Say($text) { Write-Host "== $text" }

$t = Get-Date
$p = Start-Process $setup -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/DIR=`"$dir`"", "/LOG=`"$test\install.log`"" -Wait -PassThru
Say ("install exit {0} in {1:N0} s" -f $p.ExitCode, ((Get-Date) - $t).TotalSeconds)
$exe = "$dir\AIMeetingAssistant.exe"
$lnk = "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\AI Meeting Assistant.lnk"
$key = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\{4100A2F8-D9FD-4657-9E50-1F1A85674E5D}_is1"
Say ("exe {0}, start menu {1}, uninstall entry {2} ({3})" -f (Test-Path $exe), (Test-Path $lnk), (Test-Path $key), (Get-ItemProperty $key).DisplayName)
Say ("installed size {0:N0} MB" -f ((Get-ChildItem $dir -Recurse -File | Measure-Object Length -Sum).Sum / 1MB))

# models for the self-check: snapshot files only (robocopy follows the cache's symlinks), not the shared blob store
foreach ($m in "models--mobiuslabsgmbh--faster-whisper-large-v3-turbo", "models--intfloat--multilingual-e5-small") {
    robocopy "$root\models\$m" "$dir\models\$m" /E /XD blobs /NFL /NDL /NJH /NJS /NP | Out-Null
}
$env:APPDATA = "$data\roam"; $env:LOCALAPPDATA = "$data\local"
$t = Get-Date
& $exe --self-check "$test\self-check.txt" | Out-Null
Say ("self-check exit {0} in {1:N0} s" -f $LASTEXITCODE, ((Get-Date) - $t).TotalSeconds)
Get-Content "$test\self-check.txt"

# a real start: time until the log says Started, then memory
$t = Get-Date
$app = Start-Process $exe -PassThru
$log = "$data\local\AIMeetingAssistant\app.log"
while (-not ((Test-Path $log) -and (Select-String -Path $log -Pattern "Started\." -Quiet))) {
    if (((Get-Date) - $t).TotalSeconds -gt 60) { throw "no Started line within 60 s" }
    Start-Sleep -Milliseconds 200
}
Say ("start to 'Started': {0:N1} s" -f ((Get-Date) - $t).TotalSeconds)
Start-Sleep 3
$proc = Get-Process -Id $app.Id
Say ("idle app: working set {0:N0} MB, private {1:N0} MB" -f ($proc.WorkingSet64 / 1MB), ($proc.PrivateMemorySize64 / 1MB))
Select-String -Path $log -Pattern "ERROR|Traceback|Started|Capture" | ForEach-Object { $_.Line.Substring(0, [Math]::Min(160, $_.Line.Length)) }

$p = Start-Process "$dir\unins000.exe" -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART" -Wait -PassThru
Say ("uninstall while running: exit {0}, app still installed: {1}" -f $p.ExitCode, (Test-Path $exe))
Stop-Process -Id $app.Id -Force
Start-Sleep 2

$p = Start-Process "$dir\unins000.exe" -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART" -Wait -PassThru
Start-Sleep 3  # the uninstaller finishes deleting itself after it exits
Say ("uninstall exit {0}; folder left: {1}; models left: {2}; start menu: {3}; uninstall entry: {4}" -f $p.ExitCode,
    (Test-Path $dir), (Test-Path "$dir\models"), (Test-Path $lnk), (Test-Path $key))
if (Test-Path $dir) { Get-ChildItem $dir -Recurse | Select-Object -First 10 FullName }
Remove-Item $test -Recurse -Force -ErrorAction SilentlyContinue
