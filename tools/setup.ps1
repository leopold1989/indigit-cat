$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
if (-not (Test-Path 'tools\.venv\Scripts\python.exe')) {
    python -m venv tools\.venv
    if ($LASTEXITCODE -ne 0) { throw 'Python virtual environment creation failed.' }
}
& .\tools\.venv\Scripts\python.exe -m pip install --disable-pip-version-check -r tools\requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Build-tool installation failed.' }
if (-not (Test-Path 'tools\qt\6.8.3\mingw_64\bin\qmake.exe')) {
    & .\tools\.venv\Scripts\python.exe -m aqt install-qt windows desktop 6.8.3 win64_mingw -O tools\qt --archives qtbase
    if ($LASTEXITCODE -ne 0) { throw 'Qt SDK installation failed.' }
}
if (-not (Test-Path 'tools\qt\Tools\mingw1310_64\bin\g++.exe')) {
    & .\tools\.venv\Scripts\python.exe -m aqt install-tool windows desktop tools_mingw1310 qt.tools.win64_mingw1310 -O tools\qt
    if ($LASTEXITCODE -ne 0) { throw 'MinGW installation failed.' }
}
