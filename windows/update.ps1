# Only for Git checkouts with a tracking branch. Never reset local work.
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Push-Location $root
try {
    if (-not (Test-Path -LiteralPath '.git')) { throw 'Git checkout required.' }
    $changes = git status --porcelain
    if ($LASTEXITCODE -ne 0 -or $changes) { throw 'Check git status before updating.' }
    git pull --ff-only
    if ($LASTEXITCODE -ne 0) { throw 'Fast-forward update failed.' }
    & (Join-Path $PSScriptRoot 'install.ps1')
} finally {
    Pop-Location
}
