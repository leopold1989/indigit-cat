$env:PATH='V:/tools/qt/Tools/mingw1310_64/bin;V:/tools/qt/6.8.3/mingw_64/bin;'+$env:PATH
$dir="$PSScriptRoot/checks"
New-Item -ItemType Directory -Force -Path $dir | Out-Null
$files=Get-ChildItem -LiteralPath "$PSScriptRoot/../../qml" -Filter '*.qml' | ForEach-Object { $_.FullName }
$output=& rtk V:/tools/qt/6.8.3/mingw_64/bin/qmllint.exe -I V:/tools/qt/6.8.3/mingw_64/qml @files 2>&1
$code=$LASTEXITCODE
$output | Out-File -Encoding utf8 "$dir/qmllint.log"
@{command='rtk V:/tools/qt/6.8.3/mingw_64/bin/qmllint.exe -I V:/tools/qt/6.8.3/mingw_64/qml qml/*.qml';exitCode=$code} | ConvertTo-Json | Set-Content "$dir/qmllint.json"
$output
& rtk V:/tools/llvm/bin/clang-format.exe --dry-run --Werror src/card_panel_bridge.hpp src/card_panel_bridge.cpp tests/card_panel_bridge_tests.cpp *> "$dir/format.log"
$format=$LASTEXITCODE
@{command='rtk V:/tools/llvm/bin/clang-format.exe --dry-run --Werror src/card_panel_bridge.hpp src/card_panel_bridge.cpp tests/card_panel_bridge_tests.cpp';exitCode=$format} | ConvertTo-Json | Set-Content "$dir/format.json"
Write-Output "qmllint=$code format=$format"
exit ([Math]::Max($code,$format))
