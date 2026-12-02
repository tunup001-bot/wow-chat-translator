# WoW Chat Translator - one-shot installer
# Run in an ADMINISTRATOR PowerShell:
#   irm https://raw.githubusercontent.com/tunup001-bot/wow-chat-translator/main/install.ps1 | iex
# or, if this file sits next to wow_chat_translator_ocr.pyw:
#   powershell -ExecutionPolicy Bypass -File .\install.ps1

$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

# ---- EDIT THIS: where the .pyw is hosted (used only if the .pyw is not next to this script) ----
$AppUrl     = "https://raw.githubusercontent.com/tunup001-bot/wow-chat-translator/main/wow_chat_translator_ocr.pyw"
$AppName    = "wow_chat_translator_ocr.pyw"
$InstallDir = Join-Path $env:LOCALAPPDATA "WoWChatTranslator"
$OcrLangs   = @("kor", "eng", "rus", "spa", "por")
$Packages   = @("PySide6", "langdetect", "mss", "pillow", "pytesseract", "requests", "pynput", "deep-translator")

function Step($m) { Write-Host "`n==> $m" -ForegroundColor Cyan }
function Refresh-Path {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" +
                [Environment]::GetEnvironmentVariable("Path", "User")
}

# ---- 0. checks ----
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
           ).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) {
    Write-Host "Please run this in an ADMINISTRATOR PowerShell (right-click PowerShell > Run as administrator)." -ForegroundColor Red
    return
}
if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
    Write-Host "winget not found. Install 'App Installer' from the Microsoft Store, then run this again." -ForegroundColor Red
    return
}
$wingetArgs = @("--silent", "--accept-package-agreements", "--accept-source-agreements")

# ---- 1. Python ----
Step "Python"
function Find-Python {
    Refresh-Path
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd -and $cmd.Source -notlike "*WindowsApps*") { return $cmd.Source }
    $c = Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe",
                       "C:\Program Files\Python3*\python.exe" -ErrorAction SilentlyContinue |
         Sort-Object FullName -Descending | Select-Object -First 1
    if ($c) { return $c.FullName }
    return $null
}
$py = Find-Python
if (-not $py) {
    winget install -e --id Python.Python.3.12 @wingetArgs
    $py = Find-Python
}
if (-not $py) { Write-Host "Python install failed." -ForegroundColor Red; return }
Write-Host "Using $py"
$pyw = Join-Path (Split-Path $py) "pythonw.exe"

# ---- 2. Tesseract + language data ----
Step "Tesseract-OCR"
$tess = "C:\Program Files\Tesseract-OCR"
if (-not (Test-Path "$tess\tesseract.exe")) {
    winget install -e --id UB-Mannheim.TesseractOCR @wingetArgs
}
if (-not (Test-Path "$tess\tesseract.exe")) { Write-Host "Tesseract install failed." -ForegroundColor Red; return }

foreach ($l in $OcrLangs) {
    $dst = Join-Path $tess "tessdata\$l.traineddata"
    if (-not (Test-Path $dst)) {
        Write-Host "Downloading language data: $l"
        Invoke-WebRequest -UseBasicParsing "https://github.com/tesseract-ocr/tessdata/raw/main/$l.traineddata" -OutFile $dst
    }
}

# add Tesseract to the user PATH so the app finds it automatically
$userPath = [Environment]::GetEnvironmentVariable("Path", "User")
if (($userPath -split ";") -notcontains $tess) {
    [Environment]::SetEnvironmentVariable("Path", ($userPath.TrimEnd(";") + ";" + $tess), "User")
}

# ---- 3. Python packages ----
Step "Python packages"
& $py -m pip install --upgrade pip
& $py -m pip install @Packages
if ($LASTEXITCODE -ne 0) { Write-Host "pip install failed." -ForegroundColor Red; return }

# ---- 4. App file ----
Step "App"
New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
$app = Join-Path $InstallDir $AppName
$local = if ($PSScriptRoot) { Join-Path $PSScriptRoot $AppName } else { $null }
if ($local -and (Test-Path $local)) {
    Copy-Item $local $app -Force
} else {
    Invoke-WebRequest -UseBasicParsing $AppUrl -OutFile $app
}

# ---- 5. Desktop shortcut (no console window) ----
Step "Shortcut"
$lnk = Join-Path ([Environment]::GetFolderPath("Desktop")) "WoW Chat Translator.lnk"
$ws = New-Object -ComObject WScript.Shell
$sc = $ws.CreateShortcut($lnk)
$sc.TargetPath = $pyw
$sc.Arguments = "`"$app`""
$sc.WorkingDirectory = $InstallDir
$sc.Save()

Write-Host "`nDone. Launch 'WoW Chat Translator' from the desktop." -ForegroundColor Green
Write-Host "Then: right-click the widget > Translate settings > set Gemini API key."
