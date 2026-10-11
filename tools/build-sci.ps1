param([switch]$ConfigureOnly)
# Science toolchain build (separate entry): Eigen / GoogleTest etc. verification.
# Does not touch build/ (prototype build dir) or existing setup/build/run scripts.
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$drive = 'V:'
if (-not (Test-Path "$drive\")) {
    & "$env:SystemRoot\System32\subst.exe" $drive $root
    if ($LASTEXITCODE -ne 0) { throw 'Could not create ASCII project drive.' }
}
Set-Location "$drive\"
$cmake = Join-Path $PSScriptRoot '.venv\Scripts\cmake.exe'
if (-not (Test-Path $cmake)) { throw 'Install build tools via tools\setup.ps1 first.' }
& $cmake --fresh --preset windows-mingw-debug-sci
if ($LASTEXITCODE -ne 0) { throw 'CMake configure failed.' }
if ($ConfigureOnly) { return }
& $cmake --build --preset windows-mingw-debug-sci
if ($LASTEXITCODE -ne 0) { throw 'Build failed.' }
& "$PSScriptRoot\.venv\Scripts\ctest.exe" --preset windows-mingw-debug-sci
if ($LASTEXITCODE -ne 0) { throw 'Tests failed.' }
