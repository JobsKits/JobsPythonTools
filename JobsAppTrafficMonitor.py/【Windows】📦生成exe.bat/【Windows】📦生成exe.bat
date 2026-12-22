@echo off
rem 脚本自述：双击检查 Windows Python 构建环境，按需安装依赖，并使用 PyInstaller 生成自包含 JobsAppTrafficMonitor.exe。
setlocal EnableExtensions DisableDelayedExpansion
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
chcp 65001 >nul

rem 定位脚本目录与项目根目录。
set "SCRIPT_DIR=%~dp0..\"
for %%I in ("%SCRIPT_DIR%JobsAppTrafficMonitor") do set "PROJECT_ROOT=%%~fI"
set "BUILD_VENV=%PROJECT_ROOT%\build\windows-venv"
set "DIST_DIR=%SCRIPT_DIR%dist"

rem 打印写死在脚本内部的自述，避免依赖外部 README。
echo ============================== Script Intro ==============================
echo Script: %~f0
echo Purpose: Build a self-contained JobsAppTrafficMonitor.exe for Windows.
echo Impact: May install Python with winget and download PySide6/PyInstaller into JobsAppTrafficMonitor\build\windows-venv.
echo Output: %DIST_DIR%\JobsAppTrafficMonitor.exe
echo Cancel: Type any character and press Enter, or press Ctrl+C.
echo ========================================================================
echo.
echo Output: dist\YYYY.MM.DD HH-mm-ss\ using local build time, shared by all artifacts.
echo Build clears old dist. On success, reveal output and launch the packaged app.
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -Command "if ([Console]::IsInputRedirected) { [Console]::Error.WriteLine('Run this build from an interactive terminal.'); exit 1 }; $s=@{}; if ($Host.Name -eq 'ConsoleHost' -and -not [Console]::IsInputRedirected -and -not [Console]::IsOutputRedirected -and -not (Test-Path Env:NO_COLOR) -and ($env:OS -eq 'Windows_NT' -or $env:TERM) -and $env:TERM -ne 'dumb' -and $env:PLAIN_OUTPUT -ne '1' -and $env:IS_SOURCETREE_RUNTIME -ne '1' -and -not ([Environment]::GetEnvironmentVariables().Keys -match '^SOURCE_?TREE')) { $s.ForegroundColor='Green' }; $q='Press Enter to continue; any text or Ctrl+C cancels: '; if (-not $s.Count) { [Console]::Write($q) } elseif ($Host.UI.PSObject.Properties['SupportsVirtualTerminal'] -and $Host.UI.SupportsVirtualTerminal) { [Console]::Write([string][char]27+'[1;31m'+$q+[char]27+'[0m') } else { Write-Host $q -ForegroundColor Red -NoNewline }; $answer = [Console]::ReadLine(); if ($null -eq $answer -or $answer.Length -ne 0) { exit 1 }; exit 0"
if errorlevel 1 exit /b 1

rem 优先使用 Python Launcher，其次使用 PATH 内的 python。
where py >nul 2>nul
if not errorlevel 1 (
  set "PYTHON_LAUNCHER=py -3"
)
if not defined PYTHON_LAUNCHER (
  where python >nul 2>nul
  if not errorlevel 1 set "PYTHON_LAUNCHER=python"
)

rem 缺少 Python 时通过 winget 安装官方 Python 3.13。
if not defined PYTHON_LAUNCHER (
  echo [INFO] Python missing. Installing with winget...
  where winget >nul 2>nul
  if errorlevel 1 (
    echo [ERROR] winget is unavailable. Install Python 3.11+ and run this script again.
    pause
    exit /b 1
  )
  call :confirm_required_install "Missing Python; network installation required" || exit /b 1
  winget install --id Python.Python.3.13 --exact --accept-package-agreements --accept-source-agreements
  if errorlevel 1 (
    echo [ERROR] Python installation failed.
    pause
    exit /b 1
  )
  set "PYTHON_LAUNCHER=py -3"
)

rem 自动创建内部构建环境，用户无需手动执行 Python 安装命令。
if not exist "%BUILD_VENV%\Scripts\python.exe" (
  call %PYTHON_LAUNCHER% -m venv "%BUILD_VENV%"
  if errorlevel 1 goto :build_failed
)

rem 安装或更新构建环境中的 PySide6 与 PyInstaller。
"%BUILD_VENV%\Scripts\python.exe" -c "import PySide6.QtWidgets, PyInstaller" >nul 2>nul
if errorlevel 1 (
  call :confirm_required_install "Missing build dependencies" || exit /b 1
  "%BUILD_VENV%\Scripts\python.exe" -I -B "%~dp0jobs_pip.py\jobs_pip.py" --confirmed PySide6 pyinstaller || goto :build_failed
  "%BUILD_VENV%\Scripts\python.exe" -c "import PySide6.QtWidgets, PyInstaller" || goto :build_failed
)

rem 使用 PyInstaller 生成单文件 Windows EXE。
"%BUILD_VENV%\Scripts\python.exe" "%PROJECT_ROOT%\scripts\artifact_shortcuts.py\artifact_shortcuts.py" --root "%SCRIPT_DIR%." --clear || goto :build_failed
fsutil reparsepoint query "%SCRIPT_DIR%dist" >nul 2>nul
if not errorlevel 1 goto :build_failed
if exist "%SCRIPT_DIR%dist" rmdir /s /q "%SCRIPT_DIR%dist"
if exist "%SCRIPT_DIR%dist" goto :build_failed
set "BUILD_STAMP="
for /f "delims=" %%T in ('powershell -NoProfile -Command "Get-Date -Format 'yyyy.MM.dd HH-mm-ss'"') do set "BUILD_STAMP=%%T"
if not defined BUILD_STAMP goto :build_failed
set "DIST_DIR=%SCRIPT_DIR%dist\%BUILD_STAMP%"
echo Build time (YYYY.MM.DD HH-mm-ss): %BUILD_STAMP%
if not exist "%DIST_DIR%" mkdir "%DIST_DIR%"
if not exist "%PROJECT_ROOT%\build\pyinstaller-windows" mkdir "%PROJECT_ROOT%\build\pyinstaller-windows"
if not exist "%PROJECT_ROOT%\build\pyinstaller-spec-windows" mkdir "%PROJECT_ROOT%\build\pyinstaller-spec-windows"
call "%BUILD_VENV%\Scripts\python.exe" -m PyInstaller ^
  --noconfirm ^
  --clean ^
  --onefile ^
  --windowed ^
  --name JobsAppTrafficMonitor ^
  --paths "%PROJECT_ROOT%\src" ^
  --workpath "%PROJECT_ROOT%\build\pyinstaller-windows" ^
  --specpath "%PROJECT_ROOT%\build\pyinstaller-spec-windows" ^
  --distpath "%DIST_DIR%" ^
  "%PROJECT_ROOT%\src\jobs_app_traffic_monitor\__main__.py"
if not %errorlevel%==0 goto :build_failed

if not exist "%DIST_DIR%\JobsAppTrafficMonitor.exe" goto :build_failed
echo [OK] EXE generated: %DIST_DIR%\JobsAppTrafficMonitor.exe
"%BUILD_VENV%\Scripts\python.exe" "%PROJECT_ROOT%\scripts\artifact_shortcuts.py\artifact_shortcuts.py" --root "%SCRIPT_DIR%." "%DIST_DIR%\JobsAppTrafficMonitor.exe" || goto :build_failed
start "" explorer.exe "%DIST_DIR%"
if not exist "%DIST_DIR%\JobsAppTrafficMonitor.exe" goto :build_failed
start "" /D "%DIST_DIR%" "%DIST_DIR%\JobsAppTrafficMonitor.exe"
exit /b 0

:build_failed
echo [ERROR] Build failed. Review the terminal output above.
pause
exit /b 1

:confirm_required_install
rem ReadLine 保留空格，并把 EOF 当成取消。
powershell -NoProfile -Command "$s=@{}; if ($Host.Name -eq 'ConsoleHost' -and -not [Console]::IsInputRedirected -and -not [Console]::IsOutputRedirected -and -not (Test-Path Env:NO_COLOR) -and ($env:OS -eq 'Windows_NT' -or $env:TERM) -and $env:TERM -ne 'dumb' -and $env:PLAIN_OUTPUT -ne '1' -and $env:IS_SOURCETREE_RUNTIME -ne '1' -and -not ([Environment]::GetEnvironmentVariables().Keys -match '^SOURCE_?TREE')) { $s.ForegroundColor='Green' }; $q='%~1 (Enter to install; any character to cancel): '; if (-not $s.Count) { [Console]::Write($q) } elseif ($Host.UI.PSObject.Properties['SupportsVirtualTerminal'] -and $Host.UI.SupportsVirtualTerminal) { [Console]::Write([string][char]27+'[1;31m'+$q+[char]27+'[0m') } else { Write-Host $q -ForegroundColor Red -NoNewline }; $answer = [Console]::ReadLine(); if ($null -eq $answer -or $answer.Length -gt 0) { exit 1 }; exit 0"
if errorlevel 1 (
  echo Dependency installation cancelled. Stopping current task.
  exit /b 1
)
exit /b 0
