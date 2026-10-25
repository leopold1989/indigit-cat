$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
function Test-QtSdk([string]$Prefix) {
    $modules = @('Core', 'Gui', 'Widgets', 'OpenGL', 'OpenGLWidgets', 'Qml', 'QmlMeta',
        'QmlModels', 'QmlWorkerScript', 'Quick', 'QuickWidgets', 'QuickControls2',
        'QuickTemplates2', 'QuickLayouts')
    foreach ($module in $modules) {
        foreach ($file in @("bin/Qt6$module.dll", "lib/cmake/Qt6$module/Qt6${module}Config.cmake",
                "lib/cmake/Qt6$module/Qt6${module}ConfigVersionImpl.cmake")) {
            if (-not (Test-Path -LiteralPath (Join-Path $Prefix $file) -PathType Leaf)) {
                Write-Host "Qt 6.8.3 SDK incomplete: missing $file"
                return $false
            }
        }
        $version = Get-Content -Raw -LiteralPath "$Prefix/lib/cmake/Qt6$module/Qt6${module}ConfigVersionImpl.cmake"
        if (-not $version.Contains('set(PACKAGE_VERSION "6.8.3")')) {
            Write-Host "Qt SDK version mismatch: $module must be 6.8.3"
            return $false
        }
    }
    foreach ($import in @('QtQml', 'QtQml/Models', 'QtQml/WorkerScript', 'QtQuick',
            'QtQuick/Window', 'QtQuick/Layouts', 'QtQuick/Controls', 'QtQuick/Controls/Basic',
            'QtQuick/Templates')) {
        $directory = Join-Path $Prefix "qml/$import"
        if (-not (Test-Path -LiteralPath "$directory/qmldir" -PathType Leaf)) {
            Write-Host "Qt SDK incomplete: missing QML import $import"
            return $false
        }
        $lines = @(Get-Content -LiteralPath "$directory/qmldir")
        if ($lines -notcontains "module $($import.Replace('/', '.'))") {
            Write-Host "Qt SDK incomplete: invalid qmldir for $import"
            return $false
        }
        foreach ($line in $lines) {
            if ($line -match '^(?:optional\s+)?plugin\s+(\S+)') {
                if (-not (Test-Path -LiteralPath "$directory/$($Matches[1]).dll" -PathType Leaf)) {
                    Write-Host "Qt SDK incomplete: missing QML plugin $import/$($Matches[1]).dll"
                    return $false
                }
            }
        }
    }
    foreach ($tool in @('qmake', 'windeployqt', 'qmlimportscanner')) {
        if (-not (Test-Path -LiteralPath "$Prefix/bin/$tool.exe" -PathType Leaf)) {
            Write-Host "Qt SDK incomplete: missing $tool.exe"
            return $false
        }
    }
    return $true
}

if (-not (Test-Path 'tools\.venv\Scripts\python.exe')) {
    python -m venv tools\.venv
    if ($LASTEXITCODE -ne 0) { throw 'Python virtual environment creation failed.' }
}
& .\tools\.venv\Scripts\python.exe -m pip install --disable-pip-version-check -r tools\requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Build-tool installation failed.' }
$python = '.\tools\.venv\Scripts\python.exe'
$qtRoot = 'tools\qt'
if (-not (Test-QtSdk "$qtRoot/6.8.3/mingw_64")) {
    & $python -m aqt install-qt windows desktop 6.8.3 win64_mingw -O $qtRoot --archives qtbase qtdeclarative
    if ($LASTEXITCODE -ne 0) { throw 'Qt SDK installation failed.' }
    if (-not (Test-QtSdk "$qtRoot/6.8.3/mingw_64")) {
        throw 'Qt 6.8.3 SDK remains incomplete after installation; do not build with this prefix.'
    }
}
if (-not (Test-Path 'tools\qt\Tools\mingw1310_64\bin\g++.exe')) {
    & .\tools\.venv\Scripts\python.exe -m aqt install-tool windows desktop tools_mingw1310 qt.tools.win64_mingw1310 -O tools\qt
    if ($LASTEXITCODE -ne 0) { throw 'MinGW installation failed.' }
}
