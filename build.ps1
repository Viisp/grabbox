# Fabrique l'exécutable (PyInstaller) puis l'installeur (Inno Setup) : installer\Output\GrabBox-Setup-*.exe
# L'installeur est autonome : ffmpeg.exe et deno.exe sont livrés dans bin\, rien à installer sur le PC cible.
# Deno résout le défi JavaScript de YouTube : sans lui, YouTube bride le débit.
# Chaque outil est pris sur ce PC s'il y est (paramètre, PATH, winget), sinon téléchargé une fois dans tools\.
param([string]$Ffmpeg = "", [string]$Deno = "")

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"   # Invoke-WebRequest est très lent avec la barre de progression
$root = $PSScriptRoot
Set-Location $root
# caches de build (pip, PyInstaller, fichiers temporaires) sur le disque du dépôt (D chez Tom), pas sur C
$cache = Join-Path (Split-Path $root -Qualifier) "\Cache"
$env:PIP_CACHE_DIR = "$cache\pip"; $env:PYINSTALLER_CONFIG_DIR = "$cache\pyinstaller"
$env:TEMP = $env:TMP = "$cache\temp"
New-Item -ItemType Directory -Force $env:TEMP | Out-Null
$py = "$root\.venv\Scripts\python.exe"
$tools = "$root\tools"

function Find-Tool([string]$exe, [string]$given) {
    if ($given) { return $given }
    $cmd = Get-Command $exe -ErrorAction SilentlyContinue
    # les « shims » de scoop/chocolatey ne sont que des lanceurs : inutilisables une fois copiés
    if ($cmd -and $cmd.Source -notmatch '\\(shims|chocolatey\\bin)\\') { return $cmd.Source }
    $found = Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Packages", $tools -Recurse -Filter $exe -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if ($found) { return $found.FullName }
    return $null
}

function Get-Tool([string]$exe, [string]$given, [string]$url) {
    $path = Find-Tool $exe $given
    if (-not $path) {
        Write-Host "$exe absent de ce PC : téléchargement..."
        $dir = Join-Path $tools ($exe -replace '\.exe$', '')
        New-Item -ItemType Directory -Force $dir | Out-Null
        $zip = Join-Path $dir "archive.zip"
        Invoke-WebRequest $url -OutFile $zip -UseBasicParsing
        Expand-Archive $zip -DestinationPath $dir -Force
        Remove-Item $zip
        $path = (Get-ChildItem $dir -Recurse -Filter $exe | Select-Object -First 1).FullName
    }
    if (-not $path -or -not (Test-Path $path)) { throw "$exe introuvable : passe son chemin en paramètre" }
    return $path
}

$Ffmpeg = Get-Tool "ffmpeg.exe" $Ffmpeg "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip"
$Deno = Get-Tool "deno.exe" $Deno "https://github.com/denoland/deno/releases/latest/download/deno-x86_64-pc-windows-msvc.zip"
$Ffprobe = Join-Path (Split-Path $Ffmpeg) "ffprobe.exe"   # facultatif : yt-dlp s'en passe, mais l'utilise s'il est là
$extra = @()
if (Test-Path $Ffprobe) { $extra = @("--add-data", "${Ffprobe};bin") }
$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
          "$env:ProgramFiles\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup 6 introuvable" }

& $py -m pip install -q -U -r requirements.txt   # yt-dlp à jour : YouTube casse régulièrement les anciennes versions
& $py -m pip install -q pyinstaller
& $py assets\build_icon.py

if (Test-Path build) { Remove-Item build -Recurse -Force }
& $py -m PyInstaller --noconfirm --clean --windowed --name GrabBox --icon "$root\assets\app.ico" `
    --add-data "$root\assets\app.ico;assets" --add-data "$root\assets\logo.png;assets" `
    --add-data "${Ffmpeg};bin" --add-data "${Deno};bin" @extra `
    --collect-submodules yt_dlp --collect-all yt_dlp_ejs --collect-all curl_cffi `
    --copy-metadata yt-dlp --copy-metadata yt-dlp-ejs `
    --distpath "$root\build\dist" --workpath "$root\build\work" --specpath "$root\build" main.py
if ($LASTEXITCODE) { throw "PyInstaller a échoué" }
# l'exe livré doit contenir ses outils : sinon un PC sans ffmpeg/Deno retomberait dans le bridage
foreach ($t in "ffmpeg.exe", "deno.exe") {
    if (-not (Get-ChildItem "$root\build\dist\GrabBox" -Recurse -Filter $t)) { throw "$t manque dans build\dist\GrabBox" }
}
if (-not (Get-ChildItem "$root\build\dist\GrabBox" -Recurse -Directory -Filter yt_dlp_ejs)) { throw "yt_dlp_ejs manque dans le build" }


& $iscc "$root\installer\GrabBox.iss"
if ($LASTEXITCODE) { throw "Inno Setup a échoué" }
Get-ChildItem "$root\installer\Output\*.exe" | Select-Object Name, @{n = "Mo"; e = { [math]::Round($_.Length / 1MB) } }
