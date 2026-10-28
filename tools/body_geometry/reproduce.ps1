param(
    [Parameter(Mandatory = $true)][string]$ProjectRoot,
    [Parameter(Mandatory = $true)][string]$OutputRoot,
    [ValidateSet('coupe', 'fastback', 'track', 'all')][string]$Profile = 'all'
)
$ErrorActionPreference = 'Stop'
# Existing verified project environment only. No installation, mapping or deletion.
$project = [IO.Path]::GetFullPath($ProjectRoot)
$output = [IO.Path]::GetFullPath($OutputRoot)
if (Test-Path -LiteralPath $output) { throw 'OutputRoot must be new.' }
$python = Join-Path $project 'tools/.venv/Scripts/python.exe'
$cmake = Join-Path $project 'tools/.venv/Scripts/cmake.exe'
if (-not (Test-Path -LiteralPath $python) -or -not (Test-Path -LiteralPath $cmake)) { throw 'Verified project toolchain is required.' }
$env:PATH = "$(Join-Path $project 'tools/qt/Tools/mingw1310_64/bin');$(Join-Path $project 'tools/qt/6.8.3/mingw_64/bin');$env:PATH"
$env:GCC_EXEC_PREFIX = (Join-Path $project 'tools/qt/Tools/mingw1310_64/lib/gcc/').Replace('\', '/')
Push-Location -LiteralPath $project
try {
    $build = Join-Path $project 'build/body-refinement-req042'
    & $cmake --preset windows-mingw-debug -B $build
    if ($LASTEXITCODE -ne 0) { throw 'Configure failed; use the approved ASCII project mapping described in ENVIRONMENT.' }
    & $cmake --build $build --target vehicle_geometry_export vehicle_body_preview -j 4
    if ($LASTEXITCODE -ne 0) { throw 'Build failed.' }
    New-Item -ItemType Directory -Path $output | Out-Null
    $profiles = if ($Profile -eq 'all') { @('coupe', 'fastback', 'track') } else { @($Profile) }
    foreach ($name in $profiles) {
        $baseline = Join-Path $project ('experiments/body-refinement-req042/delivery/' + $name)
        if (-not (Test-Path -LiteralPath (Join-Path $baseline 'manifest.json'))) { throw 'Frozen stage-one baseline package is required; do not silently regenerate it.' }
        & $python -B -m tools.body_geometry.engineering_package --executable (Join-Path $build 'vehicle_geometry_export.exe') --baseline $baseline --profile $name --output (Join-Path $output $name)
        if ($LASTEXITCODE -ne 0) { throw "Geometry failed: $name" }
    }
    & (Join-Path $build 'vehicle_body_preview.exe') (Join-Path $output 'qt-clean')
    if ($LASTEXITCODE -ne 0) { throw 'Qt preview failed.' }
} finally { Pop-Location }
