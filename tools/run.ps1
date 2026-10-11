$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$exe = Join-Path $root 'build\vehicle_desktop.exe'
if (-not (Test-Path $exe)) { throw 'Run tools\build.ps1 first.' }
Start-Process -FilePath $exe -WorkingDirectory $root
