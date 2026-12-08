# WoW Chat Translator installer (Python 3.12 + Tesseract OCR + packages)
# Run via install.bat (auto admin). ASCII only on purpose (PowerShell 5.1 encoding).
#
# Changes vs. the old installer:
#  - Prefers Python 3.10-3.13 (3.12 is installed if none is found). Python 3.14 is ignored
#    because Qt (PySide6) can fail there with "DLL load failed while importing QtWidgets".
#  - Installs the Visual C++ runtime that Qt needs.
#  - Removes any old/mismatched PySide6 + shiboken6 and installs them fresh.
#  - Verifies every module one by one (including PySide6.QtWidgets) and retries PySide6 once.
#  - Creates a desktop shortcut that always starts the program with the same Python the
#    packages were installed into (no more wrong .pyw file association).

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

# ---- 1. Python (3.10 - 3.13 only, 3.12 preferred) ----
# Returns the full path of a usable python.exe, or $null.
function Test-Py([string]$exe, [string[]]$pre = @()) {
    try {
        $code = 'import sys;print(sys.executable);print(sys.version_info[0]*100+sys.version_info[1])'
        $out = & $exe @pre -c $code 2>$null
        if ($LASTEXITCODE -ne 0 -or -not $out) { return $null }
        $lines = @($out)
        if ($lines.Count -lt 2) { return $null }
        $path = ([string]$lines[$lines.Count - 2]).Trim()
        $ver = [int](([string]$lines[$lines.Count - 1]).Trim())
        if ($path -match 'WindowsApps') { return $null }
        if ($ver -ge 310 -and $ver -le 313) { return $path }
    } catch {}
    return $null
}

function Find-Python {
    Refresh-Path
    $env:PYTHON_MANAGER_AUTOMATIC_INSTALL = '0'   # do not let the py launcher pop up its own installer
    $dirs = @('Python312', 'Python313', 'Python311', 'Python310')
    foreach ($d in $dirs) {
        foreach ($base in @('C:\Program Files', (Join-Path $env:LOCALAPPDATA 'Programs\Python'))) {
            $p = Join-Path $base "$d\python.exe"
            if (Test-Path $p) {
                $r = Test-Py $p
                if ($r) { return $r }
            }
        }
    }
    foreach ($v in @('3.12', '3.13', '3.11', '3.10')) {
        $r = Test-Py 'py' @("-$v")
        if ($r) { return $r }
    }
    $r = Test-Py 'python'
    if ($r) { return $r }
    return $null
}

$py = Find-Python
if (-not $py) {
    if (-not $hasWinget) {
        Say 'winget not found. Install Python 3.12 manually: https://www.python.org/downloads/ (check "Add to PATH"), then run again.' 'Red'
        Read-Host 'Press Enter to exit'; exit 1
    }
    Say 'No compatible Python (3.10-3.13) found. Installing Python 3.12 (your other Python stays untouched) ...'
    winget install -e --id Python.Python.3.12 --scope machine --silent --accept-package-agreements --accept-source-agreements
    $py = Find-Python
}
if (-not $py) { Say 'Python install failed.' 'Red'; Read-Host 'Press Enter to exit'; exit 1 }
Say "Python: $py" 'Green'

# ---- 1b. Visual C++ runtime (needed by Qt) ----
if ($hasWinget) {
    Say 'Making sure the Visual C++ runtime is installed ...'
    winget install -e --id Microsoft.VCRedist.2015+.x64 --silent --accept-package-agreements --accept-source-agreements | Out-Null
} else {
    Say 'winget not found: skipping Visual C++ runtime check.' 'Yellow'
}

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

# Qt: remove any old / mismatched pieces first, then install fresh
Say 'Clean reinstall of PySide6 (removes old/mismatched Qt pieces) ...'
& $py -m pip uninstall -y PySide6 PySide6-Essentials PySide6-Addons shiboken6 2>$null | Out-Null
& $py -m pip install --upgrade PySide6
if ($LASTEXITCODE -ne 0) { Say 'FAILED: PySide6' 'Yellow' }

$pkgs = @(
    'pytesseract', 'pillow', 'numpy', 'mss',
    'pynput', 'pywin32', 'requests', 'opencv-python', 'deep-translator', 'langdetect'
)
foreach ($p in $pkgs) {
    Say "pip install $p"
    & $py -m pip install --upgrade $p
    if ($LASTEXITCODE -ne 0) { Say "FAILED: $p" 'Yellow' }
}

# ---- 5. verify (module by module) ----
Write-Host ''
Say 'Verifying ...'
& $tessExe --list-langs

function Test-Modules {
    $mods = @('PySide6.QtWidgets', 'pytesseract', 'PIL', 'numpy', 'mss', 'pynput', 'win32gui', 'requests', 'cv2', 'deep_translator', 'langdetect')
    $bad = @()
    foreach ($m in $mods) {
        & $py -c "import $m" 2>$null
        if ($LASTEXITCODE -ne 0) { $bad += $m }
    }
    return $bad
}

$bad = @(Test-Modules)
if ($bad -contains 'PySide6.QtWidgets') {
    Say 'PySide6 failed to load. Retrying a clean reinstall without cache ...' 'Yellow'
    & $py -m pip uninstall -y PySide6 PySide6-Essentials PySide6-Addons shiboken6 2>$null | Out-Null
    & $py -m pip install --no-cache-dir --force-reinstall PySide6
    $bad = @(Test-Modules)
}
if ($bad.Count -eq 0) {
    Say 'ALL IMPORTS OK' 'Green'
} else {
    Say ("Still failing: " + ($bad -join ', ')) 'Red'
    Say 'Send this line (and the red text above) to the developer.' 'Yellow'
}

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

# ---- 7. desktop shortcut that uses the SAME Python the packages were installed into ----
$pyw = Join-Path (Split-Path $py -Parent) 'pythonw.exe'
if ((Test-Path $pyw) -and (Test-Path $appFile)) {
    try {
        $ws = New-Object -ComObject WScript.Shell
        $lnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'WoW Chat Translator.lnk'
        $s = $ws.CreateShortcut($lnk)
        $s.TargetPath = $pyw
        $s.Arguments = '"' + $appFile + '"'
        $s.WorkingDirectory = $appDir
        $s.Save()
        Say 'Desktop shortcut created: WoW Chat Translator' 'Green'
    } catch {
        Say "Could not create shortcut: $($_.Exception.Message)" 'Yellow'
    }
}

Write-Host ''
Say 'Done. Start the program with the desktop shortcut "WoW Chat Translator".' 'Green'
Say 'Gemini API key is required: right-click menu > translation settings.' 'Green'
Read-Host 'Press Enter to close'
