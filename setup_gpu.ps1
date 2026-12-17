# ============================================================
#  RYME AI - GPU / CUDA Setup (RTX 3080 Ti, Windows 10 64-bit)
# ============================================================
#  This script:
#   1. Detects the NVIDIA GPU and current driver (nvidia-smi)
#   2. If the driver is missing or too old, installs the latest
#      NVIDIA Game Ready Driver for the RTX 3080 Ti
#   3. Verifies CUDA is available
#
#  Note: For PyTorch on Windows, you do NOT need the CUDA Toolkit
#  installed separately. The NVIDIA driver provides the CUDA driver
#  component, and the PyTorch pip wheel bundles the CUDA runtime.
#  So torch.cuda.is_available() returns True once the driver is
#  installed and PyTorch is installed via pip.
# ============================================================

$ErrorActionPreference = "Continue"

Write-Host ""
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  RYME AI - GPU / CUDA Setup (RTX 3080 Ti)" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""

# ---------- 1. Check if nvidia-smi works (driver installed) ----------
$nvidiaSmi = Get-Command nvidia-smi -ErrorAction SilentlyContinue
if ($nvidiaSmi) {
    Write-Host "[STEP 1] NVIDIA driver detected. Checking details..." -ForegroundColor Green
    $smiOut = & nvidia-smi 2>&1
    $smiOut | ForEach-Object { Write-Host "  $_" }
    $driverVer = (& nvidia-smi --query-gpu=driver_version --format=csv,noheader 2>$null)
    Write-Host ""
    Write-Host "  Driver version: $driverVer" -ForegroundColor Yellow
    if ($driverVer -match "^(\d+)") {
        $major = [int]$Matches[1]
        if ($major -ge 528) {
            Write-Host "[OK] Driver is recent (CUDA 12 compatible)." -ForegroundColor Green
            $driverOk = $true
        } else {
            Write-Host "[WARN] Driver is old (need >= 528 for CUDA 12). Updating..." -ForegroundColor Yellow
            $driverOk = $false
        }
    } else {
        Write-Host "[OK] Driver detected." -ForegroundColor Green
        $driverOk = $true
    }
} else {
    Write-Host "[STEP 1] No NVIDIA driver found. Installing..." -ForegroundColor Yellow
    $driverOk = $false
}

# ---------- 2. Install / update NVIDIA driver if needed ----------
if (-not $driverOk) {
    Write-Host ""
    Write-Host "[STEP 2] Installing the latest NVIDIA Game Ready Driver..." -ForegroundColor Cyan
    Write-Host "  Method: winget (automatic)" -ForegroundColor Gray

    $installed = $false

    # Methode 1 : telechargement direct du pilote Studio Windows 10 64 bits (RTX 30) depuis NVIDIA
    $url = $null
    foreach ($pf in @(929, 933, 995, 934, 936)) {
        try {
            $api = "https://gfwsl.geforce.com/services_toolkit/services/com/nvidia/services/AjaxDriverService.php?func=DriverManualLookup&psid=120&pfid=$pf&osID=57&languageCode=1033&beta=0&isWHQL=0&dltype=-1&dch=1&upCRD=1&qnf=0&sort1=1&numberOfResults=1"
            $r = Invoke-RestMethod -Uri $api -TimeoutSec 30
            $u = $r.IDS[0].downloadInfo.DownloadURL
            if ($u) { $url = $u; break }
        } catch { }
    }
    if ($url) {
        $exe = Join-Path $env:TEMP "nvidia-driver-ryme.exe"
        Write-Host "  Downloading the NVIDIA driver (about 800 MB)..." -ForegroundColor Gray
        & curl.exe -L -C - --retry 5 --fail -o $exe $url
        if ($LASTEXITCODE -eq 0 -and (Test-Path $exe)) {
            Write-Host "  Running the NVIDIA installer (accept the Windows prompt)..." -ForegroundColor Gray
            Start-Process -FilePath $exe -ArgumentList "-s", "-noreboot", "-noeula" -Wait
            Remove-Item $exe -ErrorAction SilentlyContinue
            $installed = $true
            Write-Host "[OK] NVIDIA driver installed. RESTART THE PC, then run install.bat again." -ForegroundColor Green
        }
    }

    # Try winget to install NVIDIA driver
    $winget = Get-Command winget -ErrorAction SilentlyContinue
    if ($winget -and -not $installed) {
        Write-Host "  Searching for NVIDIA driver package via winget..." -ForegroundColor Gray
        $pkgs = winget search nvidia --accept-source-agreements 2>$null
        $driverPkg = $pkgs | Select-String -Pattern "NVIDIA.*(GeForce|DisplayDriver|Driver)" | Select-Object -First 1
        if ($driverPkg) {
            $pkgId = ($driverPkg -split ' ')[0]
            Write-Host "  Installing package: $pkgId" -ForegroundColor Gray
            winget install --id $pkgId -e --accept-source-agreements --accept-package-agreements
            if ($LASTEXITCODE -eq 0) {
                Write-Host "[OK] NVIDIA driver installed via winget." -ForegroundColor Green
                $installed = $true
            }
        }
    }

    if (-not $installed) {
        Write-Host ""
        Write-Host "[STEP 2] winget did not install the driver automatically." -ForegroundColor Yellow
        Write-Host "  You need to install the NVIDIA driver manually:" -ForegroundColor Yellow
        Write-Host ""
        Write-Host "  1. Open this URL in your browser:" -ForegroundColor White
        Write-Host "     https://www.nvidia.com/en-us/geforce/drivers/" -ForegroundColor White
        Write-Host ""
        Write-Host "  2. Select: Product Type = GeForce" -ForegroundColor White
        Write-Host "     Product Series = GeForce RTX 30 Series" -ForegroundColor White
        Write-Host "     Product = RTX 3080 Ti" -ForegroundColor White
        Write-Host "     OS = Microsoft Windows" -ForegroundColor White
        Write-Host "     Download Type = Game Ready Driver" -ForegroundColor White
        Write-Host "     Language = English (or your language)" -ForegroundColor White
        Write-Host ""
        Write-Host "  3. Download the .exe and run it (choose 'Custom' -> check" -ForegroundColor White
        Write-Host "     'Perform a clean installation' if updating)." -ForegroundColor White
        Write-Host ""
        Write-Host "  After installing, re-run this script (setup_gpu.bat)." -ForegroundColor Cyan
        Write-Host ""
        Write-Host "  Direct driver download (auto-detect):" -ForegroundColor White
        Write-Host "     https://www.nvidia.com/Download/index.aspx" -ForegroundColor White
        exit 1
    }

    # Reload PATH and re-check
    $env:PATH = [System.Environment]::GetEnvironmentVariable("PATH", "Machine") + ";" + [System.Environment]::GetEnvironmentVariable("PATH", "User")
    Start-Sleep -Seconds 3
    $nvidiaSmi = Get-Command nvidia-smi -ErrorAction SilentlyContinue
    if (-not $nvidiaSmi) {
        Write-Host ""
        Write-Host "[INFO] The driver was just installed: RESTART THE PC, then run install.bat again." -ForegroundColor Yellow
        exit 1
    }
}

# ---------- 3. Verify GPU + CUDA ----------
Write-Host ""
Write-Host "[STEP 3] Verifying GPU and CUDA..." -ForegroundColor Cyan

if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
    Write-Host "[OK] nvidia-smi available." -ForegroundColor Green
    $gpuName = (& nvidia-smi --query-gpu=name --format=csv,noheader 2>$null)
    Write-Host "  GPU: $gpuName" -ForegroundColor Green
    $vram = (& nvidia-smi --query-gpu=memory.total --format=csv,noheader 2>$null)
    Write-Host "  VRAM: $vram" -ForegroundColor Green
    $drv = (& nvidia-smi --query-gpu=driver_version --format=csv,noheader 2>$null)
    Write-Host "  Driver: $drv" -ForegroundColor Green
    Write-Host ""
    Write-Host "[OK] NVIDIA driver ready. CUDA will be available to PyTorch." -ForegroundColor Green
    Write-Host "  (The CUDA runtime is bundled with the PyTorch pip package -" -ForegroundColor Gray
    Write-Host "   no separate CUDA Toolkit installation is required.)" -ForegroundColor Gray
} else {
    Write-Host "[ERROR] nvidia-smi still not available. Driver not installed." -ForegroundColor Red
    Write-Host "  Install the NVIDIA driver manually (see Step 2 above)." -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  GPU Setup complete! Proceed with install.bat for RYME AI." -ForegroundColor Green
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host ""
