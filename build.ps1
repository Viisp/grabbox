# Fabrique l'exécutable (PyInstaller) puis l'installeur (Inno Setup) : installer\Output\GrabBox-Setup-*.exe
# ffmpeg.exe et deno.exe sont copiés depuis ce PC (rien n'est téléchargé) et livrés avec l'app.
# Deno résout le défi JavaScript de YouTube : sans lui, YouTube bride le débit (winget install DenoLand.Deno).
param([string]$Ffmpeg = "", [string]$Deno = "")

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
Set-Location $root
$py = "$root\.venv\Scripts\python.exe"

if (-not $Ffmpeg) {
    $Ffmpeg = (Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages" -Recurse -Filter ffmpeg.exe -ErrorAction SilentlyContinue |
        Select-Object -First 1).FullName
}
if (-not $Ffmpeg -or -not (Test-Path $Ffmpeg)) { throw "ffmpeg.exe introuvable : passe son chemin avec -Ffmpeg" }
if (-not $Deno) {
    $Deno = (Get-Command deno.exe -ErrorAction SilentlyContinue).Source
    if (-not $Deno) {
        $Deno = (Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages" -Recurse -Filter deno.exe -ErrorAction SilentlyContinue |
            Select-Object -First 1).FullName
    }
}
if (-not $Deno -or -not (Test-Path $Deno)) { throw "deno.exe introuvable (winget install DenoLand.Deno) ou passe son chemin avec -Deno" }
$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
          "$env:ProgramFiles\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup 6 introuvable" }

& $py -m pip install -q -U -r requirements.txt   # yt-dlp à jour : YouTube casse régulièrement les anciennes versions
& $py -m pip install -q pyinstaller
& $py assets\build_icon.py

if (Test-Path build) { Remove-Item build -Recurse -Force }
& $py -m PyInstaller --noconfirm --clean --windowed --name GrabBox --icon "$root\assets\app.ico" `
    --add-data "$root\assets\app.ico;assets" --add-data "$root\assets\logo.png;assets" `
    --add-data "${Ffmpeg};bin" --add-data "${Deno};bin" `
    --collect-submodules yt_dlp --collect-all yt_dlp_ejs --collect-all curl_cffi `
    --distpath "$root\build\dist" --workpath "$root\build\work" --specpath "$root\build" main.py
if ($LASTEXITCODE) { throw "PyInstaller a échoué" }

& $iscc "$root\installer\GrabBox.iss"
if ($LASTEXITCODE) { throw "Inno Setup a échoué" }
Get-ChildItem "$root\installer\Output\*.exe" | Select-Object Name, @{n = "Mo"; e = { [math]::Round($_.Length / 1MB) } }
