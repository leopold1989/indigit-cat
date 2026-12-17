$env:PATH='V:/tools/qt/Tools/mingw1310_64/bin;V:/tools/qt/6.8.3/mingw_64/bin;'+$env:PATH
$env:GCC_EXEC_PREFIX='V:/tools/qt/Tools/mingw1310_64/lib/gcc/'
$env:QT_QPA_PLATFORM='windows'
New-Item -ItemType Directory -Force -Path "$PSScriptRoot/red-thread" | Out-Null
& rtk V:/tools/.venv/Scripts/cmake.exe -S Y:/.omo/q3 -B Y:/.omo/q3/build-red -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_COMPILER=V:/tools/qt/Tools/mingw1310_64/bin/g++.exe -DCMAKE_MAKE_PROGRAM=V:/tools/.venv/Scripts/ninja.exe -DCMAKE_PREFIX_PATH=V:/tools/qt/6.8.3/mingw_64 -DQ3_BRIDGE_CPP=Y:/.omo/q3/red-baseline/src/card_panel_bridge.cpp *> "$PSScriptRoot/red-thread/configure.txt"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& rtk V:/tools/.venv/Scripts/cmake.exe --build Y:/.omo/q3/build-red --target q3_bridge_tests --parallel 3 *> "$PSScriptRoot/red-thread/build.txt"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& rtk Y:/.omo/q3/build-red/q3_bridge_tests.exe workerThreadCannotConstructBridge -o Y:/.omo/q3/red-thread/qttest.txt,txt
$code=$LASTEXITCODE
@{exitCode=$code; expectedFailure=$true; source='b81846a:src/card_panel_bridge.cpp'; build='Release / QT_NO_DEBUG'; test='workerThreadCannotConstructBridge'} | ConvertTo-Json | Set-Content "$PSScriptRoot/red-thread/result.json"
Get-Content "$PSScriptRoot/red-thread/qttest.txt"
exit $code
