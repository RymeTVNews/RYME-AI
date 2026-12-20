# Installation de RYME AI (Windows 10/11, carte NVIDIA). Le moteur d'images et de videos est integre (PyTorch + diffusers) : plus de ComfyUI.
# Options : -Cpu (PC sans carte NVIDIA, plus lent) / -SansVideo (pas de modele video IA : films en images animees)
#           -Verifier (liste ce qui manque) / -Reparer (reinstalle les composants et retelecharge les modeles) / -SansPilote (ne touche pas au pilote NVIDIA)
param([switch]$Cpu, [switch]$SansVideo, [switch]$Verifier, [switch]$Reparer, [switch]$SansPilote, [switch]$Compact)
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
$DRIVER_MIN = 528   # PyTorch CUDA 12.6 : pilote 528 ou plus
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

function Get-Free { (Get-Item $PSScriptRoot).PSDrive.Free / 1GB }

# 1. Carte graphique
Say "Verification de la carte graphique"
$llm = "qwen3:14b"
if ($Cpu) {
    $ramGb = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB, 1)
    Write-Host ("Edition PROCESSEUR (RAM " + $ramGb + " Go) : images et videos par le processeur, beaucoup plus lent.") -ForegroundColor Yellow
    $llm = "qwen3:4b"
} else {
    $drv = Get-DriverVersion
    if ($drv -gt 0) {
        $nv = Find-NvSmi
        $gpuName = (& $nv --query-gpu=name --format=csv,noheader | Select-Object -First 1)
        $vram = [int](& $nv --query-gpu=memory.total --format=csv,noheader,nounits | Select-Object -First 1)
        Write-Host ("Carte : " + $gpuName + " - " + [math]::Round($vram/1024,1) + " Go - pilote " + $drv) -ForegroundColor Green
        if ($vram -lt 11500) { $llm = "qwen3:8b" }
    } else {
        $vc = @(Get-CimInstance Win32_VideoController | Where-Object { $_.Name -match "NVIDIA" })
        if ($vc.Count -eq 0) { Fail "Aucune carte NVIDIA detectee. Relancez avec l'option -Cpu (RYME AI CPU)." }
        Write-Host ("Carte detectee : " + $vc[0].Name + " - pilote absent : il va etre installe.") -ForegroundColor Yellow
    }
}
$freeGb = [math]::Round((Get-Free), 0)
Write-Host ("Espace libre : " + $freeGb + " Go (RYME AI utilise environ 60 Go : programmes, modeles texte, images et videos)")
if ($Verifier) { & .\.venv\Scripts\python.exe -m ryme.media.diag_cli; exit 0 }
if ($freeGb -lt 55) { Fail "Espace disque insuffisant : il faut environ 60 Go libres (utilisez -SansVideo pour en economiser une trentaine)." }

# 2. Programmes de base
if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { Fail "winget est introuvable. Ouvrez le Microsoft Store, mettez a jour 'Programme d'installation d'application', puis relancez." }
$py = Find-Python
if (-not $py) { Winget-Install "Python.Python.3.12" "Python 3.12"; Refresh-Path; $py = Find-Python }
if (-not $py) { Fail "Python 3.12 introuvable apres installation. Redemarrez le PC et relancez." }
Write-Host ("Python : " + $py)
$ollama = (Get-Command ollama -ErrorAction SilentlyContinue).Source
if (-not $ollama) { Winget-Install "Ollama.Ollama" "Ollama (moteur d'IA texte)"; Refresh-Path; $ollama = (Get-Command ollama -ErrorAction SilentlyContinue).Source }
if (-not $ollama) { $ollama = "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" }
if (-not (Test-Path $ollama)) { Fail "Ollama introuvable apres installation. Redemarrez le PC et relancez." }

# Pilote NVIDIA (CUDA)
$torchIndex = "https://download.pytorch.org/whl/cu126"
if ($Cpu) { $torchIndex = "https://download.pytorch.org/whl/cpu" }
else {
    $drv = Get-DriverVersion
    if ($drv -lt $DRIVER_MIN -and -not $SansPilote) {
        Write-Host ("Pilote NVIDIA actuel : " + $(if ($drv -gt 0) { $drv } else { "absent" }) + " (minimum : " + $DRIVER_MIN + ")") -ForegroundColor Yellow
        [void](Install-NvidiaDriver)
        $drv = Get-DriverVersion
        if ($drv -eq 0) {
            Write-Host "`nLe pilote vient d'etre installe : REDEMARREZ LE PC, puis relancez INSTALLER_RYME_AI.bat (l'installation reprendra)." -ForegroundColor Yellow
            Read-Host "Appuyez sur Entree pour fermer"; exit 0
        }
    }
    Write-Host ("Pilote NVIDIA : " + $drv) -ForegroundColor Green
}
Winget-Install "Microsoft.VCRedist.2015+.x64" "Visual C++ (composants necessaires a l'IA)"
Winget-Install "Gyan.FFmpeg" "FFmpeg (montage video : assemblage, voix, sous-titres)"

# 3. Environnement Python : PyTorch (avec CUDA) + diffusers
Say "Preparation de RYME AI (PyTorch, diffusers)"
if (Test-Path (Join-Path $PSScriptRoot "lite.flag")) { Remove-Item (Join-Path $PSScriptRoot "lite.flag") }
if ($Reparer -and (Test-Path ".venv")) { Remove-Item ".venv" -Recurse -Force }
if (-not (Test-Path ".venv\Scripts\python.exe")) { & $py -m venv .venv }
& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install torch --index-url $torchIndex
if ($LASTEXITCODE -ne 0) { Fail "L'installation de PyTorch a echoue (connexion internet ? 3 Go a telecharger). Relancez : elle reprendra." }
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { Fail "L'installation des composants Python a echoue (connexion internet ?)." }

# 4. Modele de texte
Say ("Demarrage d'Ollama et telechargement du modele de texte " + $llm)
& $ollama list *> $null
if ($LASTEXITCODE -ne 0) { Start-Process $ollama -ArgumentList "serve" -WindowStyle Hidden; Start-Sleep -Seconds 6 }
& $ollama pull $llm
if ($LASTEXITCODE -ne 0) { Fail "Le telechargement du modele de texte a echoue. Relancez le script : il reprendra." }
$flag = Join-Path $PSScriptRoot "compact.flag"
if ($Cpu) { Set-Content $flag $llm -Encoding ASCII } elseif (Test-Path $flag) { Remove-Item $flag }
$cflag = Join-Path $PSScriptRoot "cpu.flag"
if ($Cpu) { Set-Content $cflag "cpu" -Encoding ASCII } elseif (Test-Path $cflag) { Remove-Item $cflag }

# 5. Modeles d'images et de videos (telecharges depuis Hugging Face, reprise automatique)
Say "Telechargement des modeles d'images (SDXL), de videos (Wan 2.1) et d'agrandissement (Real-ESRGAN) : environ 40 Go (Wan 2.1 est lourd), reprise automatique"
$pf = @("-m", "ryme.media.prefetch"); if ($SansVideo -or $Cpu) { $pf += "--sans-video" }; if ($Cpu) { $pf += "--leger" }
& .\.venv\Scripts\python.exe @pf
$failed = ($LASTEXITCODE -ne 0)
New-Item -ItemType Directory -Force (Join-Path $PSScriptRoot "logs") | Out-Null

# 6. Raccourcis sur le bureau
Say "Creation des raccourcis sur le bureau"
$ws = New-Object -ComObject WScript.Shell
foreach ($it in @(@("RYME AI", "LANCER_RYME_AI.bat"), @("RYME AI - Diagnostic", "DIAGNOSTIC.bat"))) {
    $lnk = $ws.CreateShortcut((Join-Path ([Environment]::GetFolderPath("Desktop")) ($it[0] + ".lnk")))
    $lnk.TargetPath = Join-Path $PSScriptRoot $it[1]
    $lnk.WorkingDirectory = $PSScriptRoot
    $lnk.Save()
}

if ($failed) {
    Write-Host "`nINSTALLATION INCOMPLETE : certains modeles n'ont pas pu etre telecharges. Relancez INSTALLER_RYME_AI.bat : seuls les fichiers manquants seront recuperes." -ForegroundColor Yellow
} else {
    Write-Host "`nINSTALLATION TERMINEE." -ForegroundColor Green
}
Write-Host "Double-cliquez sur le raccourci RYME AI sur votre bureau (ou LANCER_RYME_AI.bat)."
$r = Read-Host "Lancer RYME AI maintenant ? (o/n)"
if ($r -eq "o") { Start-Process (Join-Path $PSScriptRoot "LANCER_RYME_AI.bat") }
