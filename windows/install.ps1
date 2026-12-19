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
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $Root

function Step($t) { Write-Host "==> $t" -ForegroundColor Cyan }

Step "uv pruefen"
$uv = Get-Command uv -ErrorAction SilentlyContinue
if (-not $uv) {
  Write-Host "uv ist nicht installiert. Bitte zuerst uv installieren (https://docs.astral.sh/uv/getting-started/installation/)," -ForegroundColor Yellow
  Write-Host "z. B. mit: winget install --id=astral-sh.uv -e   und danach dieses Skript erneut ausfuehren." -ForegroundColor Yellow
  exit 1
}
& uv --version

Step "Python 3.12 und festgelegte Abhaengigkeiten aus uv.lock installieren"
& uv python install 3.12
if ($LASTEXITCODE -ne 0) { throw "uv python install fehlgeschlagen" }
& uv sync --frozen --no-dev --python 3.12
if ($LASTEXITCODE -ne 0) { throw "uv sync fehlgeschlagen" }

$Py = Join-Path $Root ".venv\Scripts\python.exe"
Step "CAD-Kern pruefen"
& $Py -c "import build123d, nanocct; from cadwb.geometry.build import kernel_versions; print(kernel_versions())"
if ($LASTEXITCODE -ne 0) { throw "CAD-Kern laesst sich nicht laden" }
if (-not (Test-Path (Join-Path $Root "cadwb\service\static\index.html"))) { throw "Gebuendeltes Frontend fehlt (cadwb\service\static)" }

Step "Selbsttest: Platte rechnen und exportieren (offline)"
$tmp = Join-Path $env:TEMP ("cadwb-selbsttest-" + [guid]::NewGuid().ToString("N").Substring(0, 8))
& $Py -m cadwb.cli.main --json init --template plate "$tmp\Platte Test" | Out-Null
& $Py -m cadwb.cli.main --json -C "$tmp\Platte Test" check
if ($LASTEXITCODE -ne 0) { throw "Selbsttest fehlgeschlagen" }
Remove-Item -Recurse -Force $tmp

if (-not $NoPath) {
  Step "cad-cli fuer Claude Code und Codex in den Benutzer-PATH eintragen"
  $bin = Join-Path $Root "windows\bin"
  $cur = [Environment]::GetEnvironmentVariable("Path", "User")
  if (($cur -split ";") -notcontains $bin) {
    [Environment]::SetEnvironmentVariable("Path", ($cur.TrimEnd(";") + ";" + $bin), "User")
    Write-Host "Eingetragen: $bin (neues Terminal oeffnen)"
  } else { Write-Host "Bereits vorhanden: $bin" }
}

if (-not $NoShortcut) {
  Step "Verknuepfungen anlegen"
  $sh = New-Object -ComObject WScript.Shell
  foreach ($dir in @([Environment]::GetFolderPath("Desktop"), (Join-Path ([Environment]::GetFolderPath("Programs")) ""))) {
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
