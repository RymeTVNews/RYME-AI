# Installation de RYME AI - edition carte graphique (Windows 10/11, NVIDIA 12 Go minimum, 20 Go et plus recommande)
# Options : -Cpu (PC SANS carte NVIDIA : images par processeur, Stable Diffusion 1.5 + LCM, films en images animees)
#           -Compact (edition 30 Go maximum : images + films en images animees, sans video IA)
#           -Pro (force les modeles video Pro) / -SansPro (jamais) / -Verifier (liste ce qui manque, ne telecharge rien)
#           -Reparer (met ComfyUI a jour, reinstalle ses composants et retelecharge les modeles incomplets) / -Cuda (installe aussi le kit CUDA Toolkit, facultatif) / -SansPilote (ne touche pas au pilote NVIDIA)
param([switch]$Cpu, [switch]$Compact, [switch]$Pro, [switch]$SansPro, [switch]$Verifier, [switch]$Reparer, [switch]$Cuda, [switch]$SansPilote)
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


# --- Pilote NVIDIA / CUDA ---
$DRIVER_MIN = 580   # ComfyUI actuel (CUDA 13) exige un pilote 580 ou plus ; en dessous on utilise la version CUDA 12.6 (pilote 528 ou plus)
$DRIVER_MIN_126 = 528
function Find-NvSmi {
    $c = Get-Command nvidia-smi -ErrorAction SilentlyContinue
    if ($c) { return $c.Source }
    foreach ($p in @("$env:SystemRoot\System32\nvidia-smi.exe", "$env:ProgramFiles\NVIDIA Corporation\NVSMI\nvidia-smi.exe")) { if (Test-Path $p) { return $p } }
    return $null
}
function Get-DriverVersion {
    $n = Find-NvSmi
    if (-not $n) { return 0 }
    try { $v = (& $n --query-gpu=driver_version --format=csv,noheader | Select-Object -First 1).Trim(); return [double]($v -replace ",", ".") } catch { return 0 }
}
function Install-NvidiaDriver {
    Say "Installation du pilote NVIDIA (CUDA) pour Windows 10 64 bits - la fenetre de l'installeur NVIDIA peut s'afficher a l'ecran, acceptez-la"
    $url = $null
    foreach ($pf in @(929, 933, 995, 934, 936)) {
        try {
            $api = "https://gfwsl.geforce.com/services_toolkit/services/com/nvidia/services/AjaxDriverService.php?func=DriverManualLookup&psid=120&pfid=$pf&osID=57&languageCode=1033&beta=0&isWHQL=0&dltype=-1&dch=1&upCRD=1&qnf=0&sort1=1&numberOfResults=1"
            $r = Invoke-RestMethod -Uri $api -TimeoutSec 30
            $u = $r.IDS[0].downloadInfo.DownloadURL
            if ($u) { $url = $u; break }
        } catch { }
    }
    if (-not $url) {
        Warn "Impossible de trouver automatiquement le pilote. La page de telechargement NVIDIA va s'ouvrir :"
        Warn "choisissez GeForce RTX 30 Series > RTX 3080 Ti > Windows 10 64-bit > Studio, telechargez, installez, redemarrez le PC, puis relancez INSTALLER_RYME_AI.bat."
        Start-Process "https://www.nvidia.com/Download/index.aspx"
        return $false
    }
    $exe = Join-Path $env:TEMP "nvidia-driver-ryme.exe"
    & curl.exe -L -C - --retry 5 --fail -o $exe $url
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $exe)) { Warn "Telechargement du pilote echoue."; Start-Process "https://www.nvidia.com/Download/index.aspx"; return $false }
    Start-Process -FilePath $exe -ArgumentList "-s", "-noreboot", "-noeula" -Wait
    Remove-Item $exe -ErrorAction SilentlyContinue
    return $true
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
$drv = Get-DriverVersion
$gpuName = ""; $vram = 0
if ($drv -gt 0) {
    $nv = Find-NvSmi
    $vram = [int](& $nv --query-gpu=memory.total --format=csv,noheader,nounits | Select-Object -First 1)
    $gpuName = (& $nv --query-gpu=name --format=csv,noheader | Select-Object -First 1)
    Write-Host ("Carte : " + $gpuName + " - memoire video : " + [math]::Round($vram/1024,1) + " Go - pilote NVIDIA " + $drv)
} else {
    $vc = @(Get-CimInstance Win32_VideoController | Where-Object { $_.Name -match "NVIDIA" })
    if ($vc.Count -eq 0) { Fail "Aucune carte NVIDIA detectee. Cette edition demande une carte NVIDIA (utilisez RYME AI CPU sinon)." }
    Write-Host ("Carte detectee : " + $vc[0].Name + " - pilote NVIDIA absent ou illisible : il va etre installe.") -ForegroundColor Yellow
    $vram = 12288
}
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

# Pilote NVIDIA (CUDA) : indispensable pour que ComfyUI utilise la carte graphique
$cuBuild = "nvidia"
if (-not $Cpu) {
    $drv = Get-DriverVersion
    if ($drv -lt $DRIVER_MIN -and -not $SansPilote) {
        Write-Host ("Pilote NVIDIA actuel : " + $(if ($drv -gt 0) { $drv } else { "absent" }) + " (minimum conseille : " + $DRIVER_MIN + ")") -ForegroundColor Yellow
        [void](Install-NvidiaDriver)
        $drv = Get-DriverVersion
        if ($drv -eq 0) {
            Write-Host "`nLe pilote vient d'etre installe : REDEMARREZ LE PC, puis relancez INSTALLER_RYME_AI.bat (l'installation reprendra)." -ForegroundColor Yellow
            Read-Host "Appuyez sur Entree pour fermer"; exit 0
        }
    }
    Write-Host ("Pilote NVIDIA : " + $drv) -ForegroundColor Green
    if ($drv -lt $DRIVER_MIN) {
        $cuBuild = "nvidia_cu126"
        if ($drv -lt $DRIVER_MIN_126) { Warn "Pilote NVIDIA trop ancien pour ComfyUI : mettez-le a jour (nvidia.com/drivers), redemarrez, puis relancez." }
        else { Warn "Pilote NVIDIA < 580 : on installe la version de ComfyUI compatible (CUDA 12.6)." }
    }
}
# Composants Windows necessaires a PyTorch (sans eux : erreur " DLL load failed ")
Winget-Install "Microsoft.VCRedist.2015+.x64" "Visual C++ (composants necessaires a l'IA)"
Winget-Install "Git.Git" "Git (outil pour les extensions ComfyUI)"
if ($Cuda -and -not $Cpu) { Winget-Install "Nvidia.CUDA" "CUDA Toolkit (facultatif, plusieurs Go)" }

$sevenZip = "C:\Program Files\7-Zip\7z.exe"
if (-not (Test-Path $sevenZip)) { Winget-Install "7zip.7zip" "7-Zip" }
if (-not (Test-Path $sevenZip)) { Fail "7-Zip introuvable apres installation." }
Winget-Install "Gyan.FFmpeg" "FFmpeg (montage video : assemblage, voix, sous-titres)"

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
function Get-ComfyArchive($build, $dest) {
    Say ("Telechargement de ComfyUI (" + $build + ", environ 2 Go)")
    $arc = Join-Path $PSScriptRoot ("ComfyUI_windows_portable_" + $build + ".7z")
    & curl.exe -L -C - --retry 5 --fail -o $arc ("https://github.com/Comfy-Org/ComfyUI/releases/latest/download/ComfyUI_windows_portable_" + $build + ".7z")
    if ($LASTEXITCODE -ne 0) { Fail "Telechargement de ComfyUI echoue. Relancez le script." }
    Say "Extraction de ComfyUI"
    & $sevenZip x $arc ("-o" + $dest) -y | Out-Null
    if ($LASTEXITCODE -ne 0) { Remove-Item $arc -ErrorAction SilentlyContinue; Fail "Extraction de ComfyUI echouee (archive abimee ou disque plein). Relancez le script." }
    Remove-Item $arc -ErrorAction SilentlyContinue
}
$buildFile = Join-Path $PSScriptRoot "comfy_build.txt"
$haveBuild = if (Test-Path $buildFile) { (Get-Content $buildFile -Raw).Trim() } else { "" }
if (-not (Test-Path "$comfy\python_embeded\python.exe")) {
    Get-ComfyArchive $cuBuild $PSScriptRoot
    Set-Content $buildFile $cuBuild -Encoding ASCII
} elseif (-not $Cpu -and $haveBuild -ne $cuBuild -and ($haveBuild -ne "" -or $Reparer -or $cuBuild -eq "nvidia_cu126")) {
    # ComfyUI deja la mais pas la bonne version pour ce pilote : on remplace le moteur Python et le programme, on GARDE les modeles
    Say "Mise a jour de ComfyUI pour votre pilote (vos modeles sont conserves)"
    $tmp = Join-Path $PSScriptRoot "_comfy_tmp"
    if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
    New-Item -ItemType Directory $tmp | Out-Null
    Get-ComfyArchive $cuBuild $tmp
    $new = Join-Path $tmp "ComfyUI_windows_portable"
    if (Test-Path "$new\python_embeded\python.exe") {
        Remove-Item "$comfy\python_embeded" -Recurse -Force
        Move-Item "$new\python_embeded" "$comfy\python_embeded"
        & robocopy "$new\ComfyUI" "$comfy\ComfyUI" /E /XD models user output input custom_nodes /NFL /NDL /NJH /NJS /NP | Out-Null
        Set-Content $buildFile $cuBuild -Encoding ASCII
    } else { Warn "Archive ComfyUI inattendue : conservation de l'ancienne version." }
    Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
} elseif ($Reparer) {
    Say "Mise a jour de ComfyUI"
    $upd = Join-Path $comfy "update\update.py"
    if (Test-Path $upd) {
        Push-Location $comfy
        $ErrorActionPreference = "Continue"
        & .\python_embeded\python.exe -s -m pip install --upgrade pip *> $null
        & .\python_embeded\python.exe .\update\update.py .\ComfyUI\
        & .\python_embeded\python.exe -s -m pip install -r .\ComfyUI\requirements.txt *> $null
        $ErrorActionPreference = "Stop"
        Pop-Location
    } else { Warn "Outil de mise a jour introuvable : ComfyUI conserve tel quel." }
}
$sf = Join-Path $PSScriptRoot "logs"; New-Item -ItemType Directory -Force $sf | Out-Null

# Reparation : un modele plus petit que prevu est un telechargement incomplet -> on le retelecharge
if ($Reparer) {
    foreach ($f in $todo) {
        $path = Join-Path $models $f.dest
        if ((Test-Path $path) -and ((Get-Item $path).Length / 1GB) -lt ($f.gb * 0.85)) {
            Warn ("Fichier incomplet supprime : " + $f.dest)
            Remove-Item $path -Force
        }
    }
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
$lnk2 = $ws.CreateShortcut((Join-Path ([Environment]::GetFolderPath("Desktop")) "RYME AI - Diagnostic.lnk"))
$lnk2.TargetPath = Join-Path $PSScriptRoot "DIAGNOSTIC.bat"
$lnk2.WorkingDirectory = $PSScriptRoot
$lnk2.Save()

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
