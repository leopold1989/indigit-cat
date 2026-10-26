param([string]$Stage = 'baseline')
$ErrorActionPreference = 'Stop'
$repo = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$env:PATH = 'V:/tools/qt/Tools/mingw1310_64/bin;V:/tools/qt/6.8.3/mingw_64/bin;' + $env:PATH
$env:GCC_EXEC_PREFIX = 'V:/tools/qt/Tools/mingw1310_64/lib/gcc/'
$env:QT_QPA_PLATFORM = 'windows'
$env:QML2_IMPORT_PATH = 'V:/tools/qt/6.8.3/mingw_64/qml'
$env:TEMP = "$repo/.omo/q3/tmp"
$env:TMP = $env:TEMP
New-Item -ItemType Directory -Force -Path $env:TEMP, "$PSScriptRoot/$Stage" | Out-Null
if ($Stage -eq 'baseline') {
    if (Test-Path 'Y:/') { throw 'Y: is already occupied; will not reuse it' }
    & rtk subst Y: $repo
    if ($LASTEXITCODE -ne 0) { throw 'Cannot create owned Y: alias' }
}
function Invoke-Recorded([string]$Name, [string]$Tool, [string[]]$Arguments) {
    $ErrorActionPreference = 'Continue'
    $output = & rtk $Tool @Arguments 2>&1
    $code = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
    $output | Out-File -Encoding utf8 "$PSScriptRoot/$Stage/$Name.log"
    @{ command = @('rtk', $Tool) + $Arguments; exitCode = $code } | ConvertTo-Json -Depth 4 | Set-Content "$PSScriptRoot/$Stage/$Name.json"
    Get-Content "$PSScriptRoot/$Stage/$Name.log" -Tail 12
    if ($code -ne 0) { throw "$Name exited $code" }
}
Invoke-Recorded 'configure' 'V:/tools/.venv/Scripts/cmake.exe' @('-S','Y:/.omo/q3','-B','Y:/.omo/q3/build','-G','Ninja','-DCMAKE_BUILD_TYPE=Release','-DCMAKE_CXX_COMPILER=V:/tools/qt/Tools/mingw1310_64/bin/g++.exe','-DCMAKE_MAKE_PROGRAM=V:/tools/.venv/Scripts/ninja.exe','-DCMAKE_PREFIX_PATH=V:/tools/qt/6.8.3/mingw_64','-DCMAKE_EXPORT_COMPILE_COMMANDS=ON')
Invoke-Recorded 'build' 'V:/tools/.venv/Scripts/cmake.exe' @('--build','Y:/.omo/q3/build','--parallel','3')
$env:CARD_BRIDGE_READBACK = "$PSScriptRoot/$Stage/bridge-readback.json"
Invoke-Recorded 'bridge' 'V:/tools/.venv/Scripts/ctest.exe' @('--test-dir','Y:/.omo/q3/build','-R','desktop.card_bridge','--no-tests=error','--output-on-failure')
Invoke-Recorded 'components' 'V:/tools/.venv/Scripts/ctest.exe' @('--test-dir','Y:/.omo/q3/build','-R','q3.native_components','--no-tests=error','--output-on-failure')
