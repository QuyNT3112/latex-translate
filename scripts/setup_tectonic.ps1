# Download the latest Tectonic LaTeX engine into ./bin (Windows x64)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$binDir = Join-Path $root "bin"
New-Item -ItemType Directory -Force -Path $binDir | Out-Null

$loc = (curl.exe -sI https://github.com/tectonic-typesetting/tectonic/releases/latest | Select-String -Pattern "^location:").ToString().Split(" ")[1].Trim()
$tag = $loc.Split("/")[-1]
$ver = $tag -replace "^tectonic@", ""
$url = "https://github.com/tectonic-typesetting/tectonic/releases/download/$tag/tectonic-$ver-x86_64-pc-windows-msvc.zip"

Write-Host "Downloading $url"
$zipPath = Join-Path $binDir "tectonic.zip"
curl.exe -L -o $zipPath $url
Expand-Archive -Path $zipPath -DestinationPath $binDir -Force
Remove-Item $zipPath
& (Join-Path $binDir "tectonic.exe") --version
