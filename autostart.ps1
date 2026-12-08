# Starts the portal (minimized) when you sign in to Windows. Use -Remove to undo.
param([switch]$Remove)
$ErrorActionPreference = 'Stop'
$link = Join-Path ([Environment]::GetFolderPath('Startup')) 'Job Portal.lnk'

if ($Remove) {
    if (Test-Path $link) { Remove-Item $link }
    Write-Host 'Job Portal will no longer start at sign-in.'
    return
}
$shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($link)
$shortcut.TargetPath = "$PSHOME\powershell.exe"
$shortcut.Arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$PSScriptRoot\start.ps1`""
$shortcut.WorkingDirectory = $PSScriptRoot
$shortcut.WindowStyle = 7  # minimized
$shortcut.Save()
Write-Host "Job Portal will start at sign-in. Shortcut: $link"
