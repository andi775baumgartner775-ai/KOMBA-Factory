<#
  CAD Workbench 0.1 - Einrichtung unter Windows x64 (einmalig, benoetigt Internet).
  Danach startet die App ohne Netzwerk (start.cmd ruft die lokale Python-Umgebung direkt auf).

  Aufruf aus dem App-Ordner:
    powershell -ExecutionPolicy Bypass -File windows\install.ps1
  Optionen:
    -NoShortcut   keine Verknuepfungen auf Desktop und im Startmenue anlegen
    -NoPath       cad-cli nicht in den Benutzer-PATH eintragen
#>
param([switch]$NoShortcut, [switch]$NoPath)
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8   # cad-cli schreibt UTF-8
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $Root

function Step($t) { Write-Host "==> $t" -ForegroundColor Cyan }

# Native Programme aufrufen. Ihre stderr-Ausgaben (Fortschritt von uv) sind keine Fehler;
# massgeblich ist nur der Exitcode. Windows PowerShell 5.1 wuerde sie bei umgeleiteter Ausgabe sonst
# als Fehler werten und das Skript abbrechen.
function Invoke-Native {
  param([string]$Exe, [string[]]$Arguments, [string]$What, [switch]$Quiet)
  $old = $ErrorActionPreference
  $ErrorActionPreference = "Continue"
  try {
    if ($Quiet) { & $Exe @Arguments 2>&1 | Out-Null } else { & $Exe @Arguments 2>&1 | ForEach-Object { "$_" } }
    $code = $LASTEXITCODE
  } finally { $ErrorActionPreference = $old }
  if ($code -ne 0) { throw "$What fehlgeschlagen (Exitcode $code)" }
}

Step "Schreibrechte im App-Ordner pruefen"
try {
  $probe = Join-Path $Root (".schreibtest-" + [guid]::NewGuid().ToString("N"))
  Set-Content -Path $probe -Value "ok" -ErrorAction Stop
  Remove-Item $probe -Force
} catch {
  Write-Host "Im Ordner $Root darf nicht geschrieben werden (z. B. unter 'C:\Program Files')." -ForegroundColor Yellow
  Write-Host "Bitte den App-Ordner z. B. nach $env:LOCALAPPDATA\CAD Workbench verschieben." -ForegroundColor Yellow
  exit 1
}

Step "uv pruefen"
$uv = Get-Command uv -ErrorAction SilentlyContinue
if (-not $uv) {
  Write-Host "uv ist nicht installiert. Bitte zuerst uv installieren (https://docs.astral.sh/uv/getting-started/installation/)," -ForegroundColor Yellow
  Write-Host "z. B. mit: winget install --id=astral-sh.uv -e   und danach dieses Skript erneut ausfuehren." -ForegroundColor Yellow
  exit 1
}
Invoke-Native uv @("--version") "uv --version"

Step "Python 3.12 und festgelegte Abhaengigkeiten aus uv.lock installieren"
# Nur das von uv verwaltete Python verwenden (reproduzierbar, nicht die Store-Version)
$env:UV_PYTHON_PREFERENCE = "only-managed"
Invoke-Native uv @("python", "install", "3.12") "uv python install"
Invoke-Native uv @("sync", "--frozen", "--no-dev", "--python", "3.12") "uv sync"

$Py = Join-Path $Root ".venv\Scripts\python.exe"
Step "CAD-Kern pruefen"
Invoke-Native $Py @("-c", "import build123d, nanocct; from cadwb.geometry.build import kernel_versions; print(kernel_versions())") "Laden des CAD-Kerns"
if (-not (Test-Path (Join-Path $Root "cadwb\service\static\index.html"))) { throw "Gebuendeltes Frontend fehlt (cadwb\service\static)" }

Step "Selbsttest: Platte rechnen und exportieren (offline)"
$tmp = Join-Path $env:TEMP ("cadwb-selbsttest-" + [guid]::NewGuid().ToString("N").Substring(0, 8))
$env:CADWB_STATE_DIR = Join-Path $tmp "state"   # Selbsttest beruehrt keine echten Laufzeitdaten
Invoke-Native $Py @("-m", "cadwb.cli.main", "--json", "init", "--template", "plate", (Join-Path $tmp "Platte Test")) "Selbsttest (Projekt anlegen)" -Quiet
Invoke-Native $Py @("-m", "cadwb.cli.main", "-C", (Join-Path $tmp "Platte Test"), "check") "Selbsttest (Pruefbericht)"
Invoke-Native $Py @("-m", "cadwb.cli.main", "--json", "-C", (Join-Path $tmp "Platte Test"), "export", "--format", "stl") "Selbsttest (STL-Export)" -Quiet
Remove-Item Env:\CADWB_STATE_DIR
Remove-Item -Recurse -Force $tmp

if (-not $NoPath) {
  Step "cad-cli fuer Claude Code und Codex in den Benutzer-PATH eintragen"
  $bin = Join-Path $Root "windows\bin"
  $cur = [Environment]::GetEnvironmentVariable("Path", "User")
  if ($null -eq $cur) { $cur = "" }
  $parts = @($cur -split ";" | Where-Object { $_ -ne "" })
  if ($parts -notcontains $bin) {
    [Environment]::SetEnvironmentVariable("Path", (($parts + $bin) -join ";"), "User")
    Write-Host "Eingetragen: $bin (neues Terminal oeffnen)"
  } else { Write-Host "Bereits vorhanden: $bin" }
}

if (-not $NoShortcut) {
  Step "Verknuepfungen anlegen"
  $sh = New-Object -ComObject WScript.Shell
  foreach ($dir in @([Environment]::GetFolderPath("Desktop"), [Environment]::GetFolderPath("Programs"))) {
    if (-not $dir -or -not (Test-Path $dir)) { continue }
    $lnk = $sh.CreateShortcut((Join-Path $dir "CAD Workbench.lnk"))
    $lnk.TargetPath = Join-Path $Root "windows\start.cmd"
    $lnk.WorkingDirectory = $Root
    $lnk.WindowStyle = 7
    $lnk.Description = "Lokale CAD-Workbench fuer FDM"
    $lnk.IconLocation = (Join-Path $Root "windows\cadwb.ico")
    $lnk.Save()
    Write-Host "Verknuepfung: $dir\CAD Workbench.lnk"
  }
}
Step "Fertig. Start ueber die Verknuepfung 'CAD Workbench' oder windows\start.cmd [Projektordner]."
