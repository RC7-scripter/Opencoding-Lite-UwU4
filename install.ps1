# Windows PowerShell
$ErrorActionPreference = "Stop"
foreach ($p in "python", "git") {
  if (-not (Get-Command $p -ErrorAction SilentlyContinue)) { Write-Host "Install $p first (winget install Python.Python.3.12 / Git.Git), then rerun."; return }
}
$dir = "$HOME\open-coding-lite"
if (-not (Test-Path $dir)) { git clone https://github.com/RC7-scripter/Opencoding-Lite-UwU4 $dir }
Set-Content "$env:LOCALAPPDATA\Microsoft\WindowsApps\ocl.cmd" "@python `"$dir\ocl.py`" %*" -Encoding Default
Write-Host "Done. Open a new window and run: ocl"
