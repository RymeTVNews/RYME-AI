# Installation de la voix clonee locale (XTTS-v2) pour RYME AI - Windows 10/11, carte NVIDIA conseillee
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$root = Split-Path $PSScriptRoot -Parent
Set-Location $root
function Say($m) { Write-Host ("`n>> " + $m) -ForegroundColor Cyan }
function Fail($m) { Write-Host ("`nERREUR : " + $m) -ForegroundColor Red; Read-Host "Appuyez sur Entree pour fermer"; exit 1 }
function Find-Python {
    foreach ($c in @("$env:LOCALAPPDATA\Programs\Python\Python312\python.exe", "C:\Program Files\Python312\python.exe")) { if (Test-Path $c) { return $c } }
    if (Get-Command py -ErrorAction SilentlyContinue) { $p = & py -3.12 -c "import sys;print(sys.executable)" 2>$null; if ($p -and (Test-Path $p)) { return $p } }
    return $null
}

Write-Host "Le modele de voix XTTS-v2 est publie sous la licence Coqui Public Model License : USAGE NON COMMERCIAL uniquement." -ForegroundColor Yellow
Write-Host "Licence : https://coqui.ai/cpml  -  N'utilisez que des enregistrements de personnes qui ont donne leur accord."
$r = Read-Host "J'accepte ces conditions (o/n)"
if ($r -ne "o") { exit 1 }

$py = Find-Python
if (-not $py) {
    Say "Installation de Python 3.12"
    winget install --id Python.Python.3.12 -e --silent --accept-package-agreements --accept-source-agreements
    $env:Path = [Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [Environment]::GetEnvironmentVariable("Path","User")
    $py = Find-Python
}
if (-not $py) { Fail "Python 3.12 introuvable. Redemarrez le PC et relancez." }

Say "Creation de l'environnement de voix (.venv-voix)"
if (-not (Test-Path ".venv-voix\Scripts\python.exe")) { & $py -m venv .venv-voix }
$vp = ".\.venv-voix\Scripts\python.exe"
& $vp -m pip install --upgrade pip
Say "Installation de PyTorch (carte NVIDIA) - environ 3 Go"
& $vp -m pip install torch torchaudio --index-url https://download.pytorch.org/whl/cu128
if ($LASTEXITCODE -ne 0) { Fail "Installation de PyTorch echouee (connexion internet ?)." }
Say "Installation du moteur de voix"
& $vp -m pip install coqui-tts
if ($LASTEXITCODE -ne 0) { Fail "Installation du moteur de voix echouee." }
$cuda = & $vp -c "import torch;print(torch.cuda.is_available())"
if ($cuda -ne "True") { Write-Host "ATTENTION : la carte graphique n'est pas utilisee (calcul sur processeur, tres lent)." -ForegroundColor Yellow }

Say "Telechargement du modele de voix (environ 1,8 Go)"
$env:COQUI_TOS_AGREED = "1"
& $vp voix\worker.py --prechauffer
if ($LASTEXITCODE -ne 0) { Fail "Telechargement du modele de voix echoue. Relancez ce fichier." }

Write-Host "`nVOIX CLONEE INSTALLEE." -ForegroundColor Green
Write-Host "1. Mettez un enregistrement de 10 a 30 secondes (WAV ou MP3, voix seule, sans musique) dans le dossier voix\references"
Write-Host "2. Double-cliquez sur NARRER_FILM.bat pour creer l'audio du texte voix\texte_film.txt"
Read-Host "Appuyez sur Entree pour fermer"
