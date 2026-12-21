# Remove only this checkout's launchers and PATH entry. Keep projects and local data.
[CmdletBinding(SupportsShouldProcess)]
param()
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$bin = Join-Path $root 'windows\bin'
$start = Join-Path $root 'windows\start.cmd'
$oldPath = [Environment]::GetEnvironmentVariable('Path','User')
if ($oldPath) {
    $kept = @($oldPath.Split(';') | Where-Object { $_ -ne $bin })
    $newPath = $kept -join ';'
    if ($oldPath -ne $newPath -and $PSCmdlet.ShouldProcess($bin,'Remove from user PATH')) {
        [Environment]::SetEnvironmentVariable('Path',$newPath,'User')
    }
}
$shell = New-Object -ComObject WScript.Shell
foreach ($location in @('Desktop','Programs')) {
    $folder = [Environment]::GetFolderPath($location)
    if (-not $folder) { continue }
    $link = Join-Path $folder 'CAD Workbench.lnk'
    if ((Test-Path -LiteralPath $link) -and $shell.CreateShortcut($link).TargetPath -eq $start) {
        if ($PSCmdlet.ShouldProcess($link,'Remove shortcut')) {
            Remove-Item -LiteralPath $link
        }
    }
}
