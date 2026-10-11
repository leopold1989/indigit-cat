param(
    [ValidateSet('chrono', 'vtk', 'all')][string]$Component = 'all',
    [string]$Configuration = 'Release',
    [switch]$ConfigureOnly,
    [switch]$SkipRun
)
# MSVC build entry for adapters/tools that require the MSVC toolchain.
# Keeps the MinGW prototype build untouched; output stays under V:/build-msvc.
# Always run from an ASCII path (V:) - PowerShell cannot pass non-ASCII args to
# some toolchain components reliably.
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent

$vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
if (-not (Test-Path $vswhere)) { throw 'Visual Studio Build Tools not found (vswhere.exe).' }
$vcvars = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -find 'VC\Auxiliary\Build\vcvars64.bat'
if (-not $vcvars) { throw 'vcvars64.bat not found; install the VCTools workload.' }

$drive = 'V:'
if (-not (Test-Path "$drive\")) {
    & "$env:SystemRoot\System32\subst.exe" $drive $root
    if ($LASTEXITCODE -ne 0) { throw 'Could not create ASCII project drive.' }
}

$chronoDir = "$drive\tools\thirdparty\chrono-msvc-install"
$vtkDir = "$drive\tools\thirdparty\vtk-msvc-install"
$qtMsvcDir = "$drive\tools\qt\6.8.3\msvc2022_64"
$eigenDir = "$drive\tools\thirdparty\src\eigen-3.4.1"

function Invoke-Bat([string]$Name, [string]$Body) {
    $path = "$drive\build-msvc\$Name.bat"
    New-Item -ItemType Directory -Path (Split-Path $path) -Force | Out-Null
    $lines = $Body -replace "`r?`n", "`r`n"
    [IO.File]::WriteAllText($path, $lines, (New-Object System.Text.ASCIIEncoding))
    & cmd /c $path
    if ($LASTEXITCODE -ne 0) { throw "Step failed: $Name (exit $LASTEXITCODE)." }
}

$skipRunFlag = if ($SkipRun) { 'ON' } else { 'OFF' }
$configOnlyFlag = if ($ConfigureOnly) { 'ON' } else { 'OFF' }

if ($Component -eq 'chrono' -or $Component -eq 'all') {
    Invoke-Bat 'build-chrono' @"
@echo off
call "$vcvars" >nul 2>&1
if errorlevel 1 exit /b 1
cmake -S "$drive\adapters\chrono" -B "$drive\build-msvc\chrono" -G Ninja -DCMAKE_BUILD_TYPE=$Configuration ^
 -DCMAKE_PREFIX_PATH="$chronoDir;$qtMsvcDir" -DEIGEN3_INCLUDE_DIR="$eigenDir" -DChrono_DIR="$chronoDir\cmake"
if errorlevel 1 exit /b 1
if "$configOnlyFlag"=="ON" exit /b 0
cmake --build "$drive\build-msvc\chrono"
if errorlevel 1 exit /b 1
if "$skipRunFlag"=="ON" exit /b 0
set "CHRONO_DATA_DIR=$chronoDir\data"
set "PATH=$chronoDir\bin;%PATH%"
cd /d "$drive\build-msvc\chrono"
vehicle_chrono_check.exe --duration 5 --output accel.csv
if errorlevel 1 exit /b 1
vehicle_chrono_check.exe --duration 6 --brake-at 4.0 --brake 0.8 --output brake.csv
exit /b %errorlevel%
"@
    "chrono component OK"
}

if ($Component -eq 'vtk' -or $Component -eq 'all') {
    Invoke-Bat 'build-vtk' @"
@echo off
call "$vcvars" >nul 2>&1
if errorlevel 1 exit /b 1
cmake -S "$drive\tools\verify\vtk" -B "$drive\build-msvc\vtk" -G Ninja -DCMAKE_BUILD_TYPE=$Configuration ^
 -DCMAKE_PREFIX_PATH="$vtkDir;$qtMsvcDir" -DVTK_DIR="$vtkDir\lib\cmake\vtk-9.7" -DQt6_DIR="$qtMsvcDir\lib\cmake\Qt6"
if errorlevel 1 exit /b 1
if "$configOnlyFlag"=="ON" exit /b 0
cmake --build "$drive\build-msvc\vtk"
if errorlevel 1 exit /b 1
"@
    if (-not $ConfigureOnly -and -not $SkipRun) {
        # Self-contained deployment: clean folder, VTK DLLs + windeployqt, then
        # launch there with a PATH that no longer contains the VTK/Qt folders.
        $deploy = "$drive\build-msvc\vtk-deploy"
        if (Test-Path $deploy) { Remove-Item $deploy -Recurse -Force }
        New-Item -ItemType Directory -Path $deploy | Out-Null
        Copy-Item "$drive\build-msvc\vtk\vtkqt_snapshot_bench.exe" $deploy
        Copy-Item "$vtkDir\bin\*.dll" $deploy
        Invoke-Bat 'deploy-vtk' @"
@echo off
call "$vcvars" >nul 2>&1
"$qtMsvcDir\bin\windeployqt.exe" --release --no-translations --no-opengl-sw "$deploy\vtkqt_snapshot_bench.exe"
exit /b %errorlevel%
"@
        Push-Location $deploy
        $bench = Start-Process -FilePath "$deploy\vtkqt_snapshot_bench.exe" `
            -ArgumentList '--frames','600','--csv','vtk_snapshot_bench.csv','--png','vtk_snapshot_bench.png' `
            -Wait -PassThru -NoNewWindow
        Pop-Location
        "bench exit=$($bench.ExitCode)"
        if ($bench.ExitCode -ne 0) { throw "VTK bench failed (exit $($bench.ExitCode))." }
        Get-ChildItem $deploy -Filter 'vtk_snapshot_bench.*' | ForEach-Object { "  artifact: $($_.Name)" }
    }
    "vtk component OK"
}

"MSVC components built: $Component"
