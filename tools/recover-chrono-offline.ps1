#Requires -Version 5.1
<#
.SYNOPSIS
Recover frozen Eigen 3.4.1 and rebuild an isolated Chrono 10.0.0 MSVC SDK (REQ-028 prerequisite).

.DESCRIPTION
1. Recovers the frozen Eigen 3.4.1 (official tag 3.4.1 == commit d71c30c47858effcbd39967097a2d99ee48db464)
   from the official git repo (gitlab.com/libeigen/eigen.git) and verifies commit + version macros.
   Canonical archive URL (SHA256 f1d28c2205d015490a685b1e5a171c434da87f757746724de3cb85e69621dec2,
   size 2719400) is recorded below; the archive web endpoint returns a Cloudflare challenge from some
   networks, so the official git smart-HTTP protocol (reachable) is used as the reliable recovery path.
2. Copies the fixed Chrono 10.0.0 source (unchanged) to an ASCII task root. No V: remap; the shared
   project source path contains non-ASCII characters that are unsafe for the MSVC/Ninja toolchain.
3. Configures + builds + installs Chrono core + vehicle + vehicle models with the existing MSVC
   toolchain (vcvars64), project cmake/ninja, and the recovered Eigen 3.4.1 headers.
Idempotent: skips steps whose outputs already exist. No toolchain install/upgrade, no commits.

Windows PowerShell 5.1 compatible: this file is ASCII with no BOM. Non-ASCII repository paths are
derived from $PSScriptRoot at runtime instead of being hard-coded in the source. No interactive prompts.

Usage (Windows PowerShell 5.1):  .\tools\recover-chrono-offline.ps1
                               .\tools\recover-chrono-offline.ps1 -SdkRoot <dir> -ChronoSrc <dir> -ProjectTools <dir>
#>
param(
    [string]$SdkRoot,
    [string]$ChronoSrc,
    [string]$ProjectTools
)
$ErrorActionPreference = 'Stop'

if (-not $PSScriptRoot) { throw 'recover-chrono-offline.ps1 must be run from a script file (PSScriptRoot unavailable).' }
$RepoRoot = Split-Path $PSScriptRoot -Parent
if (-not $SdkRoot)      { $SdkRoot      = Join-Path (Split-Path $RepoRoot -Parent) 'chrono-offline-sdk' }
if (-not $ChronoSrc)    { $ChronoSrc    = Join-Path $RepoRoot 'tools\thirdparty\src\chrono-10.0.0' }
if (-not $ProjectTools) { $ProjectTools = Join-Path $RepoRoot 'tools\.venv\Scripts' }

$EigenRepo   = 'https://gitlab.com/libeigen/eigen.git'
$EigenTag    = '3.4.1'
$EigenCommit = 'd71c30c47858effcbd39967097a2d99ee48db464'
$EigenTreeSha1 = '154248d5fb4b2b68cde0ce8d7252641ec590823c'
$EigenArchiveSha256 = 'f1d28c2205d015490a685b1e5a171c434da87f757746724de3cb85e69621dec2'
$EigenSize   = 2719400
$ChronoVersion = '10.0.0'

$EigenDir   = Join-Path $SdkRoot 'src\eigen-3.4.1'
$ChronoDir  = Join-Path $SdkRoot 'src\chrono-10.0.0'
$BuildDir   = Join-Path $SdkRoot 'build'
$InstallDir = Join-Path $SdkRoot 'install'
$LogDir     = Join-Path $SdkRoot 'logs'
foreach ($d in @($SdkRoot, (Join-Path $SdkRoot 'archive'), (Join-Path $SdkRoot 'src'), $BuildDir, $InstallDir, $LogDir)) {
    if (-not (Test-Path $d)) { New-Item -ItemType Directory -Path $d -Force | Out-Null }
}

$cmake  = Join-Path $ProjectTools 'cmake.exe'
$ninja  = Join-Path $ProjectTools 'ninja.exe'
if (-not (Test-Path $cmake)) { throw "cmake not found: $cmake" }
if (-not (Test-Path $ninja)) { throw "ninja not found: $ninja" }

$pf86 = [Environment]::GetFolderPath([System.Environment+SpecialFolder]::ProgramFilesX86)
$vswhere = Join-Path $pf86 'Microsoft Visual Studio\Installer\vswhere.exe'
if (-not (Test-Path $vswhere)) { throw "vswhere.exe not found: $vswhere" }
$vcvars = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -find 'VC\Auxiliary\Build\vcvars64.bat'
if (-not $vcvars) { throw 'vcvars64.bat not found' }

function ConvertTo-ForwardPath([string]$Path) { return ($Path -replace '\\', '/') }

function Remove-RecoveryStagingDirectory([string]$IntendedSdkRoot, [string]$Target) {
    $srcRoot = [IO.Path]::GetFullPath((Join-Path ([IO.Path]::GetFullPath($IntendedSdkRoot)) 'src'))
    $verifiedTarget = [IO.Path]::GetFullPath($Target)
    $srcBoundary = $srcRoot.TrimEnd([IO.Path]::DirectorySeparatorChar, [IO.Path]::AltDirectorySeparatorChar) + [IO.Path]::DirectorySeparatorChar
    if ($verifiedTarget.Length -le $srcBoundary.Length -or -not $verifiedTarget.StartsWith($srcBoundary, [StringComparison]::OrdinalIgnoreCase)) {
        throw "Staging target must be a strict descendant of SDK src: $verifiedTarget"
    }
    if (Test-Path -LiteralPath $verifiedTarget) {
        Remove-Item -LiteralPath $verifiedTarget -Recurse -Force
    }
}

function Import-Vcvars {
    $cmdLine = '"' + $vcvars + '" >nul 2>&1 && set'
    $lines = cmd /c $cmdLine
    foreach ($line in $lines) {
        if ($line -match '^([^=]+)=(.*)$') {
            [Environment]::SetEnvironmentVariable($matches[1], $matches[2], 'Process')
        }
    }
    $env:PATH = $ProjectTools + ';' + $env:PATH
}

# ---- 1) recover frozen Eigen 3.4.1 ----
$macros = Join-Path $EigenDir 'Eigen\src\Core\util\Macros.h'
if (-not (Test-Path $macros)) {
    Write-Host "[recover] Eigen $EigenTag (commit $EigenCommit, tree $EigenTreeSha1)"
    $tmp = [IO.Path]::GetFullPath((Join-Path $SdkRoot 'src\eigen-git-fetch'))
    Remove-RecoveryStagingDirectory -IntendedSdkRoot $SdkRoot -Target $tmp
    New-Item -ItemType Directory -Path $tmp | Out-Null
    Push-Location $tmp
    try {
        git init -q
        git remote add origin $EigenRepo
        git fetch --depth=1 origin 'refs/tags/3.4.1:refs/tags/3.4.1'
        if ($LASTEXITCODE -ne 0) { throw 'git fetch failed' }
        $got = (git rev-parse 'refs/tags/3.4.1^{commit}').Trim()
        if ($got -ne $EigenCommit) { throw "commit mismatch: $got != $EigenCommit" }
        $gotTree = (git rev-parse 'refs/tags/3.4.1^{tree}').Trim()
        if ($gotTree -ne $EigenTreeSha1) { throw "tree mismatch: $gotTree != $EigenTreeSha1" }
        $zip = Join-Path $tmp 'eigen-3.4.1.zip'
        git archive --format=zip -o $zip 'refs/tags/3.4.1'
        if ($LASTEXITCODE -ne 0) { throw 'git archive failed' }
        New-Item -ItemType Directory -Path $EigenDir -Force | Out-Null
        Expand-Archive -LiteralPath $zip -DestinationPath $EigenDir -Force
    }
    finally { Pop-Location }
    Write-Host "[recover] Eigen extracted to $EigenDir"
}
$m = Get-Content $macros -Raw
if ($m -notmatch 'EIGEN_WORLD_VERSION 3' -or $m -notmatch 'EIGEN_MAJOR_VERSION 4' -or $m -notmatch 'EIGEN_MINOR_VERSION 1') {
    throw 'Eigen version macros are not 3.4.1'
}
if (Test-Path (Join-Path $EigenDir 'Eigen\Version')) { throw 'Eigen/Version present: not the frozen 3.4.1 tree' }
Write-Host "[recover] Eigen verified 3.4.1 (canonical archive SHA256 $EigenArchiveSha256, size $EigenSize)"

# ---- 2) copy Chrono source to ASCII root ----
if (-not (Test-Path (Join-Path $ChronoDir 'CMakeLists.txt'))) {
    Write-Host "[copy] Chrono $ChronoVersion source -> $ChronoDir"
    robocopy $ChronoSrc $ChronoDir /E /NFL /NDL /NJH /NJS /R:1 /W:1 /MT:32
    if ($LASTEXITCODE -ge 8) { throw "robocopy failed: exit $LASTEXITCODE" }
}

# ---- 3) configure (all CMake paths normalized to forward slashes so the
#         installed ChronoConfig.cmake contains parseable paths) ----
Import-Vcvars
Write-Host "[configure] Chrono core + vehicle + vehicle_models"
$configureArgs = @(
    '-S', (ConvertTo-ForwardPath $ChronoDir),
    '-B', (ConvertTo-ForwardPath $BuildDir),
    '-G', 'Ninja',
    '-DCMAKE_BUILD_TYPE=Release',
    ('-DCMAKE_INSTALL_PREFIX=' + (ConvertTo-ForwardPath $InstallDir)),
    '-DBUILD_SHARED_LIBS=ON',
    '-DBUILD_DEMOS=OFF',
    '-DBUILD_TESTING=OFF',
    '-DCH_ENABLE_MODULE_VEHICLE=ON',
    '-DCH_ENABLE_MODULE_VEHICLE_MODELS=ON',
    '-DCH_USE_MSVC_STATIC_RUNTIME=OFF',
    ('-DEIGEN3_INCLUDE_DIR=' + (ConvertTo-ForwardPath $EigenDir))
)
& $cmake @configureArgs
if ($LASTEXITCODE -ne 0) { throw "configure failed: $LASTEXITCODE" }

# ---- 4) build + install ----
Write-Host "[build] cmake --build $BuildDir"
& $cmake --build (ConvertTo-ForwardPath $BuildDir)
if ($LASTEXITCODE -ne 0) { throw "build failed: $LASTEXITCODE" }
Write-Host "[install] cmake --install $BuildDir"
& $cmake --install (ConvertTo-ForwardPath $BuildDir)
if ($LASTEXITCODE -ne 0) { throw "install failed: $LASTEXITCODE" }

Write-Host "[done] isolated Chrono SDK installed to $InstallDir"
Write-Host "  DLLs: $InstallDir\bin"
Write-Host "  libs: $InstallDir\lib"
Write-Host "  cmake config: $InstallDir\cmake"
Write-Host "  Eigen (header-only): $EigenDir"
