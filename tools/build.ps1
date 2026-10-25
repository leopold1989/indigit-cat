param([switch]$HeadlessOnly)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
# MinGW's linker cannot reliably resolve non-ASCII SDK paths on Windows.
$drive = 'V:'
if (Test-Path "$drive\") {
    if (-not ('VehicleBuild.Native' -as [type])) {
        Add-Type -TypeDefinition @'
using System.Runtime.InteropServices;
namespace VehicleBuild {
    public static class Native {
        [DllImport("kernel32.dll")] public static extern uint GetACP();
    }
}
'@
    }
    $info = [Diagnostics.ProcessStartInfo]::new("$env:SystemRoot\System32\subst.exe")
    $info.UseShellExecute = $false
    $info.RedirectStandardOutput = $true
    $info.StandardOutputEncoding = [Text.Encoding]::GetEncoding([int][VehicleBuild.Native]::GetACP())
    $process = [Diagnostics.Process]::Start($info)
    $mapping = $process.StandardOutput.ReadToEnd()
    $process.WaitForExit()
    $process.Dispose()
    if (-not ($mapping -split "\r?\n" | Where-Object { $_ -eq "$drive\: => $root" })) {
        throw "$drive is in use. Reserve an unused drive letter for the project before building."
    }
} else {
    & "$env:SystemRoot\System32\subst.exe" $drive $root
    if ($LASTEXITCODE -ne 0) { throw 'Could not create ASCII project drive.' }
}
Set-Location "$drive\"
$cmake = Join-Path $PSScriptRoot '.venv\Scripts\cmake.exe'
if (-not (Test-Path $cmake)) { throw 'Install tools using tools\requirements.txt first.' }
$env:PATH = "$drive\tools\qt\Tools\mingw1310_64\bin;$drive\tools\qt\6.8.3\mingw_64\bin;$env:PATH"
$desktop = if ($HeadlessOnly) { 'OFF' } else { 'ON' }
& $cmake --fresh --preset windows-mingw-debug "-DVEHICLE_DESKTOP=$desktop"
if ($LASTEXITCODE -ne 0) { throw 'CMake configure failed.' }
& $cmake --build --preset windows-mingw-debug
if ($LASTEXITCODE -ne 0) { throw 'Build failed.' }
& "$PSScriptRoot\.venv\Scripts\ctest.exe" --preset windows-mingw-debug
if ($LASTEXITCODE -ne 0) { throw 'Tests failed.' }
if (-not $HeadlessOnly) {
    $deployArgs = @('--no-translations', '--no-opengl-sw', '--no-system-d3d-compiler')
    if (Test-Path -LiteralPath "$drive\qml" -PathType Container) {
        $deployArgs += @('--qmldir', "$drive\qml")
    }
    & "$drive\tools\qt\6.8.3\mingw_64\bin\windeployqt.exe" @deployArgs "$drive\build\vehicle_desktop.exe"
    if ($LASTEXITCODE -ne 0) { throw 'Qt deployment failed.' }
}
