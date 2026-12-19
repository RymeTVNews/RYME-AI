# Installation en une ligne de RYME AI (edition carte graphique, Windows 10/11)
# Usage (dans PowerShell) :
#   irm https://raw.githubusercontent.com/RymeTVNews/RYME-AI/main/install-online.ps1 | iex
# Edition Compact (30 Go maximum) : ajoutez d'abord  $env:RYME_COMPACT = "1"
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$target = Join-Path $env:USERPROFILE "RYME_AI"
$zip = Join-Path $env:TEMP "RYME-AI.zip"
$tmp = Join-Path $env:TEMP "RYME-AI-extract"

Write-Host ">> Telechargement de RYME AI depuis GitHub..." -ForegroundColor Cyan
Invoke-WebRequest -UseBasicParsing "https://github.com/RymeTVNews/RYME-AI/archive/refs/heads/main.zip" -OutFile $zip
if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
Expand-Archive $zip -DestinationPath $tmp -Force
$src = (Get-ChildItem $tmp | Select-Object -First 1).FullName
New-Item -ItemType Directory -Force $target | Out-Null
Copy-Item (Join-Path $src "*") $target -Recurse -Force
Remove-Item $zip -Force -ErrorAction SilentlyContinue
Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
Write-Host (">> Fichiers copies dans " + $target) -ForegroundColor Cyan

Set-Location $target
$extra = @(); if ($env:RYME_COMPACT -eq "1") { $extra = @("-SansVideo") }
if ($env:RYME_CPU -eq "1") { $extra = @("-Cpu") }
powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $target "install.ps1") @extra
