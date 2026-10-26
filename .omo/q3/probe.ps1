param([string]$Stage='probe-1',[string]$QmlDir='',[string[]]$Cases=@())
$env:PATH='V:/tools/qt/Tools/mingw1310_64/bin;V:/tools/qt/6.8.3/mingw_64/bin;'+$env:PATH
$env:QT_QPA_PLATFORM='windows'
$env:QML2_IMPORT_PATH='V:/tools/qt/6.8.3/mingw_64/qml'
if ($QmlDir) { $env:Q3_QML_DIR=$QmlDir }
New-Item -ItemType Directory -Force -Path "$PSScriptRoot/$Stage" | Out-Null
& rtk Y:/.omo/q3/build/q3_component_tests.exe @Cases -o "Y:/.omo/q3/$Stage/qttest.txt,txt" *> "$PSScriptRoot/$Stage/console.txt"
$code=$LASTEXITCODE
@{exitCode=$code; qmlDir=$QmlDir; cases=$Cases} | ConvertTo-Json | Set-Content "$PSScriptRoot/$Stage/result.json"
Get-Content "$PSScriptRoot/$Stage/qttest.txt" -ErrorAction SilentlyContinue
Write-Output "Native exit: $code"
exit $code
