# ============================================================
#  RYME AI - Desktop Shortcut Creator
#  Creates a desktop shortcut "RYME AI" that opens
#  RYME AI directly with a single double-click.
# ============================================================

$s = $PSScriptRoot
$ws = New-Object -ComObject WScript.Shell
$desktop = [Environment]::GetFolderPath('Desktop')
$linkPath = $desktop + '\RYME AI.lnk'

$link = $ws.CreateShortcut($linkPath)
$link.TargetPath = 'cmd.exe'
$link.Arguments = '/c ""' + $s + '\start.bat""'
$link.WorkingDirectory = $s
$link.WindowStyle = 7   # minimized window
$link.Description = 'Open RYME AI locally (GPU)'
$link.Save()

Write-Host ''
Write-Host 'OK: Desktop shortcut created: "RYME AI"'
Write-Host 'Double-click it on the desktop to open RYME AI directly.'
Write-Host ''
