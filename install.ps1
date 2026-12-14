# Installation de RYME AI - edition carte graphique (Windows 10/11, NVIDIA 12 Go minimum, 20 Go et plus recommande)
# Options : -Cpu (PC SANS carte NVIDIA : images par processeur, Stable Diffusion 1.5 + LCM, films en images animees)
#           -Compact (edition 30 Go maximum : images + films en images animees, sans video IA)
#           -Pro (force les modeles video Pro) / -SansPro (jamais) / -Verifier (liste ce qui manque, ne telecharge rien)
param([switch]$Cpu, [switch]$Compact, [switch]$Pro, [switch]$SansPro, [switch]$Verifier)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
Set-Location $PSScriptRoot

function Say($m) { Write-Host ("`n>> " + $m) -ForegroundColor Cyan }
function Warn($m) { Write-Host ("   " + $m) -ForegroundColor Yellow }
function Fail($m) { Write-Host ("`nERREUR : " + $m) -ForegroundColor Red; Read-Host "Appuyez sur Entree pour fermer"; exit 1 }
function Refresh-Path { $env:Path = [Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [Environment]::GetEnvironmentVariable("Path","User") }
function Winget-Install($id, $label) {
    Say ("Installation : " + $label)
    winget install --id $id -e --silent --accept-package-agreements --accept-source-agreements
    if ($LASTEXITCODE -ne 0) { Warn ("(winget code " + $LASTEXITCODE + " : probablement deja installe, on continue)") }
}
function Find-Python {
    foreach ($c in @("$env:LOCALAPPDATA\Programs\Python\Python312\python.exe", "C:\Program Files\Python312\python.exe")) { if (Test-Path $c) { return $c } }
    if (Get-Command py -ErrorAction SilentlyContinue) {
        $p = & py -3.12 -c "import sys;print(sys.executable)" 2>$null
        if ($p -and (Test-Path $p)) { return $p }
    }
    return $null
}

# Telecharge un fichier avec reprise automatique (fichier .part tant que ce n'est pas fini). Renvoie $true si le fichier est en place.
function Get-Model($url, $dest, $label, $gb) {
    if (Test-Path $dest) { return $true }
    New-Item -ItemType Directory -Force (Split-Path $dest) | Out-Null
    $part = $dest + ".part"
    Say ("Telechargement : " + $label + " (environ " + $gb + " Go)")
    & curl.exe -L -C - --retry 8 --retry-delay 5 --fail -o $part $url
    if ($LASTEXITCODE -ne 0) { Warn ("Echec du telechargement de " + $label + " (code " + $LASTEXITCODE + "). Relancez l'installation : elle reprendra.") ; return $false }
    if ((Get-Item $part).Length -lt 1000000) { Remove-Item $part -Force; Warn ($label + " : fichier recu invalide."); return $false }
    Move-Item $part $dest -Force
    return $true
}

# 1. Carte graphique (ou memoire du PC en edition Processeur)
$vram = 0
if ($Cpu) {
    $ramGb = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB, 1)
    Write-Host ("Memoire vive (RAM) : " + $ramGb + " Go") -ForegroundColor Green
    $pf = @(Get-CimInstance Win32_PageFileUsage)
    foreach ($f in $pf) { Write-Host ("Memoire virtuelle : " + $f.Name + " - " + [math]::Round($f.AllocatedBaseSize/1024,1) + " Go alloues") }
    Write-Host "Edition PROCESSEUR : les calculs se font sur le processeur et la RAM, sans carte graphique." -ForegroundColor Green
    Write-Host "La memoire virtuelle (fichier d'echange sur le disque) evite les plantages mais est bien plus lente que la RAM : un SSD est fortement conseille." -ForegroundColor Yellow
    if ($ramGb -lt 6) { Warn "Moins de 6 Go de RAM : le petit modele de texte (qwen3:1.7b) sera utilise." }
} else {
Say "Verification de la carte graphique"
if (-not (Get-Command nvidia-smi -ErrorAction SilentlyContinue)) {
    Fail "Carte NVIDIA introuvable (nvidia-smi absent). Installez le pilote depuis nvidia.com/drivers puis relancez."
}
$vram = [int](& nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits | Select-Object -First 1)
$gpuName = (& nvidia-smi --query-gpu=name --format=csv,noheader | Select-Object -First 1)
Write-Host ("Carte : " + $gpuName + " - memoire video : " + [math]::Round($vram/1024,1) + " Go")
if ($vram -lt 11500) {
    $r = Read-Host "Moins de 12 Go de VRAM : les videos seront tres lentes ou echoueront. Continuer quand meme ? (o/n)"
    if ($r -ne "o") { exit 1 }
}
$wantPro = ($Pro -or ($vram -ge 20000)) -and (-not $SansPro) -and (-not $Compact) -and (-not $Cpu)
if ($Cpu) { }
elseif ($Compact) { Write-Host "Edition COMPACT (30 Go maximum) : images IA, retouche, films en images animees avec voix et sous-titres. Pas de video IA." -ForegroundColor Green }
elseif ($wantPro) { Write-Host "Qualite video : PRO (Wan 2.2 14B) + standard" -ForegroundColor Green } else { Write-Host "Qualite video : standard (Wan 2.2 5B)" -ForegroundColor Green }
}

# 2. Catalogue des modeles et espace disque
$cat = Get-Content (Join-Path $PSScriptRoot "ryme\media\models.json") -Raw -Encoding UTF8 | ConvertFrom-Json
$packs = @("image", "video"); if ($wantPro) { $packs += "pro" }
$prof = $cat.profiles.complet; $extraIds = @()
if ($Compact) { $prof = $cat.profiles.compact; $packs = @($prof.packs); $extraIds = @($prof.ids) }
if ($Cpu) { $prof = $cat.profiles.cpu; $packs = @($prof.packs); $extraIds = @($prof.ids) }
$llm = $prof.llm
if ($Cpu -and $ramGb -lt 6) { $llm = "qwen3:1.7b" }
$comfy = Join-Path $PSScriptRoot "ComfyUI_windows_portable"
$models = Join-Path $comfy "ComfyUI\models"
$todo = @($cat.files | Where-Object { ($packs -contains $_.pack) -or ($extraIds -contains $_.id) })
$needGb = 0
if (-not (Test-Path "$comfy\python_embeded\python.exe")) { $needGb += 10 }   # ComfyUI : archive 2 Go + dossier decompresse 7 Go (l'archive est supprimee ensuite)
foreach ($f in $todo) { if (-not (Test-Path (Join-Path $models $f.dest))) { $needGb += $f.gb } }
$drive = (Get-Item $PSScriptRoot).PSDrive
$freeGb = [math]::Round($drive.Free / 1GB, 0)
if ($Compact -or $Cpu) { Write-Host ("Place occupee une fois installe (estimation) : environ " + $prof.overhead_gb + " Go de programmes + " + [math]::Round((($todo | Measure-Object gb -Sum).Sum),0) + " Go de modeles, soit moins de 30 Go.") }
Write-Host ("A telecharger : environ " + [math]::Round($needGb,0) + " Go - espace libre sur " + $drive.Name + ": : " + $freeGb + " Go")
if ($Verifier) {
    foreach ($f in $todo) { if (Test-Path (Join-Path $models $f.dest)) { Write-Host ("  OK       " + $f.dest) } else { Write-Host ("  MANQUANT " + $f.dest) -ForegroundColor Yellow } }
    exit 0
}
if ($freeGb -lt ($needGb + 5)) { Fail ("Espace disque insuffisant : il faut environ " + [math]::Round($needGb + 5,0) + " Go libres sur " + $drive.Name + ":.") }

# 3. Programmes de base
if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
    Fail "winget est introuvable. Ouvrez le Microsoft Store, mettez a jour 'Programme d'installation d'application', puis relancez."
}
$py = Find-Python
if (-not $py) { Winget-Install "Python.Python.3.12" "Python 3.12"; Refresh-Path; $py = Find-Python }
if (-not $py) { Fail "Python 3.12 introuvable apres installation. Redemarrez le PC et relancez." }
Write-Host ("Python : " + $py)

$ollama = (Get-Command ollama -ErrorAction SilentlyContinue).Source
if (-not $ollama) { Winget-Install "Ollama.Ollama" "Ollama (moteur d'IA)"; Refresh-Path; $ollama = (Get-Command ollama -ErrorAction SilentlyContinue).Source }
if (-not $ollama) { $ollama = "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" }
if (-not (Test-Path $ollama)) { Fail "Ollama introuvable apres installation. Redemarrez le PC et relancez." }

$sevenZip = "C:\Program Files\7-Zip\7z.exe"
if (-not (Test-Path $sevenZip)) { Winget-Install "7zip.7zip" "7-Zip" }
if (-not (Test-Path $sevenZip)) { Fail "7-Zip introuvable apres installation." }
Winget-Install "Gyan.FFmpeg" "FFmpeg (montage video)"

# 4. Environnement Python de RYME
Say "Preparation de RYME AI"
if (Test-Path (Join-Path $PSScriptRoot "lite.flag")) { Remove-Item (Join-Path $PSScriptRoot "lite.flag") }
if (-not (Test-Path ".venv\Scripts\python.exe")) { & $py -m venv .venv }
& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { Fail "L'installation des composants Python a echoue (connexion internet ?)." }

# 5. Modele de texte (discussion, scenarios, descriptions)
Say ("Demarrage d'Ollama et telechargement du modele de texte " + $llm)
& $ollama list *> $null
if ($LASTEXITCODE -ne 0) { Start-Process $ollama -ArgumentList "serve" -WindowStyle Hidden; Start-Sleep -Seconds 6 }
& $ollama pull $llm
if ($LASTEXITCODE -ne 0) { Fail "Le telechargement du modele de texte a echoue. Relancez le script : il reprendra ou il s'est arrete." }
if ($prof.vision) {
    & $ollama pull moondream
    if ($LASTEXITCODE -ne 0) { Warn "(modele de vision non installe : les images jointes ne seront pas decrites dans la discussion)" }
}
$flag = Join-Path $PSScriptRoot "compact.flag"
if ($Compact -or $Cpu) { Set-Content $flag $llm -Encoding ASCII } elseif (Test-Path $flag) { Remove-Item $flag }
$cflag = Join-Path $PSScriptRoot "cpu.flag"
if ($Cpu) { Set-Content $cflag "cpu" -Encoding ASCII } elseif (Test-Path $cflag) { Remove-Item $cflag }

# 6. ComfyUI (moteur image / video)
if (-not (Test-Path "$comfy\python_embeded\python.exe")) {
    Say "Telechargement de ComfyUI (environ 2 Go)"
    $arc = Join-Path $PSScriptRoot "ComfyUI_windows_portable_nvidia.7z"
    & curl.exe -L -C - --retry 5 -o $arc "https://github.com/Comfy-Org/ComfyUI/releases/latest/download/ComfyUI_windows_portable_nvidia.7z"
    if ($LASTEXITCODE -ne 0) { Fail "Telechargement de ComfyUI echoue. Relancez le script." }
    Say "Extraction de ComfyUI"
    & $sevenZip x $arc ("-o" + $PSScriptRoot) -y | Out-Null
    Remove-Item $arc -ErrorAction SilentlyContinue
}

# 7. Modeles d'images et de videos (reprise automatique)
$failed = @()
foreach ($f in $todo) {
    $ok = Get-Model $f.url (Join-Path $models $f.dest) $f.id $f.gb
    if (-not $ok) { $failed += $f.dest }
}

# 8. Raccourci sur le bureau
Say "Creation du raccourci sur le bureau"
$ws = New-Object -ComObject WScript.Shell
$lnk = $ws.CreateShortcut((Join-Path ([Environment]::GetFolderPath("Desktop")) "RYME AI.lnk"))
$lnk.TargetPath = Join-Path $PSScriptRoot "LANCER_RYME_AI.bat"
$lnk.WorkingDirectory = $PSScriptRoot
$lnk.Save()

if ($failed.Count -gt 0) {
    Write-Host "`nINSTALLATION INCOMPLETE : ces fichiers n'ont pas pu etre telecharges :" -ForegroundColor Yellow
    $failed | ForEach-Object { Write-Host ("  - " + $_) -ForegroundColor Yellow }
    Write-Host "Relancez INSTALLER_RYME_AI.bat : seuls les fichiers manquants seront telecharges (reprise automatique)."
} else {
    Write-Host "`nINSTALLATION TERMINEE." -ForegroundColor Green
}
Write-Host "Double-cliquez sur le raccourci RYME AI sur votre bureau (ou LANCER_RYME_AI.bat). Le premier demarrage de ComfyUI prend 1 a 2 minutes."
$r = Read-Host "Lancer RYME AI maintenant ? (o/n)"
if ($r -eq "o") { Start-Process (Join-Path $PSScriptRoot "LANCER_RYME_AI.bat") }
