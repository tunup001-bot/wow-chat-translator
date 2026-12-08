# WoW Chat Translator installer (Python + Tesseract OCR + packages)
# Run via install.bat (auto admin). ASCII only on purpose (PowerShell 5.1 encoding).

$ErrorActionPreference = 'Continue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

function Say($m, $c = 'Cyan') { Write-Host "[*] $m" -ForegroundColor $c }
function Refresh-Path {
    $m = [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $u = [Environment]::GetEnvironmentVariable('Path', 'User')
    $env:Path = "$m;$u"
}

# ---- admin check ----
$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) {
    Say 'Restarting as administrator...' 'Yellow'
    if ($PSCommandPath) {
        Start-Process powershell -Verb RunAs -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`""
    } else {
        # started via: irm <url> | iex  -> relaunch the same way, elevated
        $url = 'https://raw.githubusercontent.com/tunup001-bot/wow-chat-translator/main/install.ps1'
        Start-Process powershell -Verb RunAs -ArgumentList "-NoProfile -ExecutionPolicy Bypass -Command `"irm $url | iex`""
    }
    return
}

$hasWinget = [bool](Get-Command winget -ErrorAction SilentlyContinue)

# ---- 1. Python ----
function Find-Python {
    Refresh-Path
    foreach ($c in @('py -3', 'python')) {
        try {
            $parts = $c.Split(' ')
            $exe = $parts[0]
            $args2 = @($parts | Select-Object -Skip 1) + @('-c', 'import sys;print(sys.executable)')
            $out = & $exe @args2 2>$null
            if ($LASTEXITCODE -eq 0 -and $out -and ($out -notmatch 'WindowsApps')) { return ($out | Select-Object -Last 1).Trim() }
        } catch {}
    }
    return $null
}

$py = Find-Python
if (-not $py) {
    if (-not $hasWinget) {
        Say 'winget not found. Install Python 3.12 manually: https://www.python.org/downloads/ (check "Add to PATH"), then run again.' 'Red'
        Read-Host 'Press Enter to exit'; exit 1
    }
    Say 'Installing Python 3.12 ...'
    winget install -e --id Python.Python.3.12 --scope machine --silent --accept-package-agreements --accept-source-agreements
    $py = Find-Python
    if (-not $py) {
        $cand = Get-ChildItem 'C:\Program Files\Python312\python.exe' -ErrorAction SilentlyContinue
        if ($cand) { $py = $cand.FullName }
    }
}
if (-not $py) { Say 'Python install failed.' 'Red'; Read-Host 'Press Enter to exit'; exit 1 }
Say "Python: $py" 'Green'

# ---- 2. Tesseract OCR ----
$tessDir = 'C:\Program Files\Tesseract-OCR'
$tessExe = Join-Path $tessDir 'tesseract.exe'
if (-not (Test-Path $tessExe)) {
    if (-not $hasWinget) {
        Say 'winget not found. Install Tesseract manually: https://github.com/UB-Mannheim/tesseract/wiki then run again.' 'Red'
        Read-Host 'Press Enter to exit'; exit 1
    }
    Say 'Installing Tesseract OCR ...'
    winget install -e --id UB-Mannheim.TesseractOCR --silent --accept-package-agreements --accept-source-agreements
}
if (-not (Test-Path $tessExe)) { Say 'Tesseract install failed.' 'Red'; Read-Host 'Press Enter to exit'; exit 1 }
Say "Tesseract: $tessExe" 'Green'

# add to machine PATH
$mp = [Environment]::GetEnvironmentVariable('Path', 'Machine')
if ($mp -notlike "*$tessDir*") {
    [Environment]::SetEnvironmentVariable('Path', "$mp;$tessDir", 'Machine')
    Say 'Added Tesseract to PATH.'
}
Refresh-Path

# ---- 3. OCR language data ----
$tessdata = Join-Path $tessDir 'tessdata'
$langs = @('eng', 'kor', 'rus', 'spa', 'por', 'chi_sim')
foreach ($l in $langs) {
    $dst = Join-Path $tessdata "$l.traineddata"
    if ((Test-Path $dst) -and ((Get-Item $dst).Length -gt 100000)) { Say "lang $l : already present"; continue }
    Say "Downloading language data: $l"
    try {
        Invoke-WebRequest -UseBasicParsing -Uri "https://github.com/tesseract-ocr/tessdata_fast/raw/main/$l.traineddata" -OutFile $dst
    } catch {
        Say "Failed to download $l : $($_.Exception.Message)" 'Yellow'
    }
}

# ---- 4. pip packages ----
Say 'Installing Python packages (takes a few minutes) ...'
& $py -m pip install --upgrade pip
$pkgs = @(
    'PySide6', 'pytesseract', 'pillow', 'numpy', 'mss',
    'pynput', 'pywin32', 'requests', 'opencv-python', 'deep-translator', 'langdetect'
)
foreach ($p in $pkgs) {
    Say "pip install $p"
    & $py -m pip install --upgrade $p
    if ($LASTEXITCODE -ne 0) { Say "FAILED: $p" 'Yellow' }
}

# ---- 5. verify ----
Write-Host ''
Say 'Verifying ...'
& $tessExe --list-langs
$test = 'import PySide6, pytesseract, PIL, numpy, mss, pynput, win32gui, requests, cv2, deep_translator, langdetect; print("ALL IMPORTS OK")'
& $py -c $test

# ---- 6. download the program itself ----
$appDir = Join-Path ([Environment]::GetFolderPath('Desktop')) 'WoWChatTranslator'
$ans = Read-Host "Program folder (Enter = $appDir)"
if ($ans -and $ans.Trim()) { $appDir = $ans.Trim().Trim('"') }
$appFile = Join-Path $appDir 'wow_chat_translator_ocr.pyw'
New-Item -ItemType Directory -Force -Path $appDir | Out-Null
if (Test-Path $appFile) {
    Copy-Item $appFile "$appFile.bak" -Force
    Say 'Existing file backed up as .pyw.bak'
}
Say 'Downloading wow_chat_translator_ocr.pyw ...'
try {
    Invoke-WebRequest -UseBasicParsing -Uri 'https://raw.githubusercontent.com/tunup001-bot/wow-chat-translator/main/wow_chat_translator_ocr.pyw' -OutFile $appFile
    Say "Program: $appFile" 'Green'
} catch {
    Say "Failed to download program: $($_.Exception.Message)" 'Red'
}

Write-Host ''
Say "Done. Double-click: $appFile" 'Green'
Say 'Gemini API key is required: right-click menu > translation settings.' 'Green'
Read-Host 'Press Enter to close'
