@echo off
chcp 65001 >nul
setlocal DisableDelayedExpansion
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
call :show_notice || exit /b 1
cd /d "%~dp0..\" || goto :error
if not exist "app.py" goto :error
if not exist "requirements.txt" goto :error

set "VENV_PYTHON=%CD%\.venv\Scripts\python.exe"
set "PYTHON_MANAGER_AUTOMATIC_INSTALL=false"
set "PYLAUNCHER_ALLOW_INSTALL="
if exist "%VENV_PYTHON%" goto :verify_venv
if exist ".venv" (
  >&2 echo The existing .venv has no Python. Move it aside or repair it before building.
  goto :error
)
py -3 -c "import sys,venv; sys.exit(0 if sys.version_info[:2] >= (3, 11) else 1)" >nul 2>nul
if not errorlevel 1 goto :create_with_launcher
python -c "import sys,venv; sys.exit(0 if sys.version_info[:2] >= (3, 11) else 1)" >nul 2>nul
if errorlevel 1 (
  >&2 echo A working Python 3.11 or later is required to create .venv.
  goto :error
)
python -m venv ".venv" || goto :error
goto :verify_venv
:create_with_launcher
py -3 -m venv ".venv" || goto :error
:verify_venv
"%VENV_PYTHON%" -c "import sys; sys.exit(0 if sys.version_info[:2] >= (3, 11) else 1)" >nul 2>nul
if errorlevel 1 (
  >&2 echo The project's .venv does not have a working Python 3.11 or later.
  goto :error
)

"%VENV_PYTHON%" -c "import PySide6.QtWidgets, PySide6.QtWebEngineWidgets, PyInstaller" >nul 2>nul
if errorlevel 1 (
  call :confirm_required_install "Missing project dependencies" || goto :error
  "%VENV_PYTHON%" -I -B "%~dp0jobs_pip.py\jobs_pip.py" --confirmed -r requirements.txt || goto :error
  "%VENV_PYTHON%" -c "import PySide6.QtWidgets, PySide6.QtWebEngineWidgets, PyInstaller" || goto :error
)

call :confirm_cleanup || exit /b 1
"%VENV_PYTHON%" "%~dp0..\scripts\artifact_shortcuts.py\artifact_shortcuts.py" --root "%~dp0..\." --clear || goto :error
echo [JobsMockTool] Clean old build outputs...
if exist build rmdir /s /q build
if exist build goto :error
if exist dist rmdir /s /q dist
if exist dist goto :error

set "BUILD_STAMP="
for /f "delims=" %%T in ('powershell -NoProfile -Command "Get-Date -Format 'yyyy.MM.dd HH-mm-ss'"') do set "BUILD_STAMP=%%T"
if not defined BUILD_STAMP goto :error
set "DIST_DIR=%~dp0..\dist\%BUILD_STAMP%"
echo Build time (YYYY.MM.DD HH-mm-ss): %BUILD_STAMP%

echo [JobsMockTool] Build Windows executable folder...
echo QtWebEngine is large. The generated exe must stay with the "%DIST_DIR%\JobsMockTool" folder.
if not exist "build\pyinstaller-spec" mkdir "build\pyinstaller-spec"
if not exist "build\pyinstaller-spec" goto :error
"%VENV_PYTHON%" -m PyInstaller --noconfirm --clean --specpath "build\pyinstaller-spec" --distpath "%DIST_DIR%" --windowed --onedir --name "JobsMockTool" --collect-all PySide6 app.py
if errorlevel 1 goto :error

echo.
echo ============================================================
echo   Windows executable is here:
echo   %DIST_DIR%\JobsMockTool\JobsMockTool.exe
echo ============================================================
echo.
if not exist "%DIST_DIR%\JobsMockTool\JobsMockTool.exe" goto :error
"%VENV_PYTHON%" "%~dp0..\scripts\artifact_shortcuts.py\artifact_shortcuts.py" --root "%~dp0..\." "%DIST_DIR%\JobsMockTool\JobsMockTool.exe" || goto :error
start "" explorer.exe "%DIST_DIR%"
start "" /D "%DIST_DIR%\JobsMockTool" "%DIST_DIR%\JobsMockTool\JobsMockTool.exe"
exit /b 0

:show_notice
cls
echo.
echo ============================================================
echo              JobsMockTool - Windows 打包脚本说明
echo ============================================================
echo.
echo 当前文件：【Windows】build_windows.bat
echo 用途：把 JobsMockTool 源码打包成 Windows 可执行程序文件夹。
echo Output: dist\YYYY.MM.DD HH-mm-ss\ using local build time, shared by all artifacts.
echo.
echo 【JobsMockTool 是什么】
echo   一个本地 Mock API 桌面工具，用来在没有真实后端、接口不稳定、
echo   或需要模拟异常数据时，快速启动本机假接口服务。
echo.
echo 【它主要能做什么】
echo   - 配置 GET / POST / PUT / PATCH / DELETE 等接口。
echo   - 配置接口路径、端口、响应头、状态码和返回 JSON。
echo   - 支持多接口、条件响应、配置保存 / 加载和内置请求测试。
echo   - 让前端、iOS、Android、脚本或浏览器直接请求本机 Mock 服务。
echo.
echo 【本脚本接下来会做什么】
echo   1. 创建或复用当前目录的 .venv 虚拟环境。
echo   2. 安装 requirements.txt 里的依赖。
echo   3. 清理旧的 build / dist 构建产物。
echo   4. 使用 PyInstaller 打包 Windows 版 JobsMockTool。
echo   5. 输出到：dist\YYYY.MM.DD HH-mm-ss\JobsMockTool\JobsMockTool.exe
echo.
echo 【注意】
echo   - 清理旧的 build / dist 前需再输入大写 YES，其他输入取消。
echo   - QtWebEngine 体积较大，构建可能较慢，请不要关闭窗口。
echo   - 生成的 exe 需要和 dist\YYYY.MM.DD HH-mm-ss\JobsMockTool 文件夹内其他文件一起使用。
echo.
echo 准备好后按回车开始；按 Ctrl+C 取消。
echo.
powershell -NoLogo -NoProfile -NonInteractive -Command "function Test-JobsEnterChoiceColor { if ((Test-Path Env:NO_COLOR) -or $env:TERM -ieq 'dumb' -or $env:PLAIN_OUTPUT -eq '1') { return $false }; $consoleType = [Console]; if ($null -eq $consoleType.GetProperty('IsInputRedirected') -or $null -eq $consoleType.GetProperty('IsOutputRedirected')) { return $false }; return ($Host.Name -ceq 'ConsoleHost' -and -not [Console]::IsInputRedirected -and -not [Console]::IsOutputRedirected); }; function Test-JobsEnterChoiceBold { $property = $Host.UI.PSObject.Properties['SupportsVirtualTerminal']; return ($null -ne $property -and [bool]$property.Value); }; function Get-JobsEnterChoiceParts { param([string]$Text); $red = '(?:(?:\u8f93\u5165)?(?:\u4efb\u610f(?:\u975e\u7a7a)?(?:\u5b57\u7b26|\u5185\u5bb9|\u6587\u5b57|\u8f93\u5165)?|\u975e\u7a7a(?:\u8f93\u5165|\u5b57\u7b26|\u5185\u5bb9)?|(?:\u5176\u5b83|\u5176\u4ed6)(?:\u975e\u7a7a)?(?:\u8f93\u5165|\u5185\u5bb9|\u5b57\u7b26)?))|(?:any\s+(?:(?:other|non[- ]empty)\s+)?(?:input|text|characters?)|non[- ]empty\s+input)'; $green = '(?:(?:\u76f4\u63a5|\u53ea\u9700|\u4ec5(?:\u9700)?|\u6309(?:\u4e0b)?|\u7a7a)?\s*\u56de\u8f66|(?:press\s+)?\bEnter\b(?!\s+(?:YES|REPAIR|CLEAN|CONTINUE)\b))'; $pattern = '(?is)(?<red>(?:' + $red + ')[^;\uFF1B\r\n]*?(?=[;\uFF1B\r\n]|\z))|(?<green>(?:' + $green + ')[^;\uFF1B\r\n]*?(?=(?:' + $red + ')|[;\uFF1B\r\n]|\z))'; $offset = 0; foreach ($match in [regex]::Matches($Text, $pattern)) { if ($match.Index -gt $offset) { [pscustomobject]@{ Text = $Text.Substring($offset, $match.Index - $offset); Color = '' } }; $prefix = [regex]::Split($Text.Substring(0, $match.Index), '[;\uFF1B\r\n]')[-1]; $typed = $prefix -match '(?i)(?:\u8f93\u5165|\u952e\u5165|type|enter)\s*(?:\u5927\u5199\s*)?(?:YES|REPAIR|CLEAN|CONTINUE)\b|\u7cbe\u786e\u8f93\u5165|\u8f93\u5165[^;\uFF1B\r\n]*[\u540e\u518d]\s*$'; $color = if ($match.Groups['red'].Success) { 'Red' } elseif ($typed) { '' } else { 'Green' }; [pscustomobject]@{ Text = $match.Value; Color = $color }; $offset = $match.Index + $match.Length; }; if ($offset -lt $Text.Length) { [pscustomobject]@{ Text = $Text.Substring($offset); Color = '' } }; }; function Write-JobsEnterChoiceText { [CmdletBinding()] param([Parameter(Position=0)][AllowNull()][object]$Object, [switch]$NoNewline, [ConsoleColor]$ForegroundColor, [ConsoleColor]$BackgroundColor, [object]$Separator = ' '); $text = if ($Object -is [array]) { $Object -join [string]$Separator } else { [string]$Object }; if (-not (Test-JobsEnterChoiceColor)) { Write-Host $Object -NoNewline:$NoNewline -Separator $Separator; return; }; $normal = @{}; if ($PSBoundParameters.ContainsKey('ForegroundColor')) { $normal.ForegroundColor = $ForegroundColor }; if ($PSBoundParameters.ContainsKey('BackgroundColor')) { $normal.BackgroundColor = $BackgroundColor }; foreach ($part in @(Get-JobsEnterChoiceParts $text)) { if (-not $part.Color) { Write-Host $part.Text -NoNewline @normal; continue }; $bold = Test-JobsEnterChoiceBold; if ($bold) { [Console]::Write(([string][char]27) + '[1m') }; try { Write-Host $part.Text -ForegroundColor $part.Color -NoNewline } finally { if ($bold) { [Console]::Write(([string][char]27) + '[0m') } }; }; if (-not $NoNewline) { Write-Host }; }; Write-JobsEnterChoiceText 'Press Enter to begin JobsMockTool build (EOF cancels): ' -NoNewline; $answer = [Console]::In.ReadLine(); if ($null -eq $answer) { exit 1 }; exit 0"
if errorlevel 1 exit /b 1
echo.
exit /b 0

:error
echo.
echo Build failed. Please check the output above.
echo Build clears old dist. On success, reveal output and launch the packaged app.
pause
exit /b 1

:confirm_required_install
rem ReadLine 保留空格，并把 EOF 当成取消。
powershell -NoProfile -Command "function Test-JobsEnterChoiceColor { if ((Test-Path Env:NO_COLOR) -or $env:TERM -ieq 'dumb' -or $env:PLAIN_OUTPUT -eq '1') { return $false }; $consoleType = [Console]; if ($null -eq $consoleType.GetProperty('IsInputRedirected') -or $null -eq $consoleType.GetProperty('IsOutputRedirected')) { return $false }; return ($Host.Name -ceq 'ConsoleHost' -and -not [Console]::IsInputRedirected -and -not [Console]::IsOutputRedirected); }; function Test-JobsEnterChoiceBold { $property = $Host.UI.PSObject.Properties['SupportsVirtualTerminal']; return ($null -ne $property -and [bool]$property.Value); }; function Get-JobsEnterChoiceParts { param([string]$Text); $red = '(?:(?:\u8f93\u5165)?(?:\u4efb\u610f(?:\u975e\u7a7a)?(?:\u5b57\u7b26|\u5185\u5bb9|\u6587\u5b57|\u8f93\u5165)?|\u975e\u7a7a(?:\u8f93\u5165|\u5b57\u7b26|\u5185\u5bb9)?|(?:\u5176\u5b83|\u5176\u4ed6)(?:\u975e\u7a7a)?(?:\u8f93\u5165|\u5185\u5bb9|\u5b57\u7b26)?))|(?:any\s+(?:(?:other|non[- ]empty)\s+)?(?:input|text|characters?)|non[- ]empty\s+input)'; $green = '(?:(?:\u76f4\u63a5|\u53ea\u9700|\u4ec5(?:\u9700)?|\u6309(?:\u4e0b)?|\u7a7a)?\s*\u56de\u8f66|(?:press\s+)?\bEnter\b(?!\s+(?:YES|REPAIR|CLEAN|CONTINUE)\b))'; $pattern = '(?is)(?<red>(?:' + $red + ')[^;\uFF1B\r\n]*?(?=[;\uFF1B\r\n]|\z))|(?<green>(?:' + $green + ')[^;\uFF1B\r\n]*?(?=(?:' + $red + ')|[;\uFF1B\r\n]|\z))'; $offset = 0; foreach ($match in [regex]::Matches($Text, $pattern)) { if ($match.Index -gt $offset) { [pscustomobject]@{ Text = $Text.Substring($offset, $match.Index - $offset); Color = '' } }; $prefix = [regex]::Split($Text.Substring(0, $match.Index), '[;\uFF1B\r\n]')[-1]; $typed = $prefix -match '(?i)(?:\u8f93\u5165|\u952e\u5165|type|enter)\s*(?:\u5927\u5199\s*)?(?:YES|REPAIR|CLEAN|CONTINUE)\b|\u7cbe\u786e\u8f93\u5165|\u8f93\u5165[^;\uFF1B\r\n]*[\u540e\u518d]\s*$'; $color = if ($match.Groups['red'].Success) { 'Red' } elseif ($typed) { '' } else { 'Green' }; [pscustomobject]@{ Text = $match.Value; Color = $color }; $offset = $match.Index + $match.Length; }; if ($offset -lt $Text.Length) { [pscustomobject]@{ Text = $Text.Substring($offset); Color = '' } }; }; function Write-JobsEnterChoiceText { [CmdletBinding()] param([Parameter(Position=0)][AllowNull()][object]$Object, [switch]$NoNewline, [ConsoleColor]$ForegroundColor, [ConsoleColor]$BackgroundColor, [object]$Separator = ' '); $text = if ($Object -is [array]) { $Object -join [string]$Separator } else { [string]$Object }; if (-not (Test-JobsEnterChoiceColor)) { Write-Host $Object -NoNewline:$NoNewline -Separator $Separator; return; }; $normal = @{}; if ($PSBoundParameters.ContainsKey('ForegroundColor')) { $normal.ForegroundColor = $ForegroundColor }; if ($PSBoundParameters.ContainsKey('BackgroundColor')) { $normal.BackgroundColor = $BackgroundColor }; foreach ($part in @(Get-JobsEnterChoiceParts $text)) { if (-not $part.Color) { Write-Host $part.Text -NoNewline @normal; continue }; $bold = Test-JobsEnterChoiceBold; if ($bold) { [Console]::Write(([string][char]27) + '[1m') }; try { Write-Host $part.Text -ForegroundColor $part.Color -NoNewline } finally { if ($bold) { [Console]::Write(([string][char]27) + '[0m') } }; }; if (-not $NoNewline) { Write-Host }; }; Write-JobsEnterChoiceText '%~1 (Enter to install; any character to cancel): ' -NoNewline; $answer = [Console]::ReadLine(); if ($null -eq $answer -or $answer.Length -gt 0) { exit 1 }; exit 0"
if errorlevel 1 (
  echo Dependency installation cancelled. Stopping current task.
  exit /b 1
)
exit /b 0

:confirm_cleanup
rem Check both fixed output directories after exact confirmation and before cleanup.
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -Command "$ErrorActionPreference='Stop'; if ([Console]::IsInputRedirected) { exit 1 }; $s=@{}; if ($Host.Name -eq 'ConsoleHost' -and -not [Console]::IsInputRedirected -and -not [Console]::IsOutputRedirected -and -not (Test-Path Env:NO_COLOR) -and ($env:OS -eq 'Windows_NT' -or $env:TERM) -and $env:TERM -ne 'dumb' -and $env:PLAIN_OUTPUT -ne '1' -and $env:IS_SOURCETREE_RUNTIME -ne '1' -and -not ([Environment]::GetEnvironmentVariables().Keys -match '^SOURCE_?TREE')) { $s.ForegroundColor='Green' }; $q='Delete old build and dist? Enter uppercase YES to continue: '; if (-not $s.Count) { [Console]::Write($q) } elseif ($Host.UI.PSObject.Properties['SupportsVirtualTerminal'] -and $Host.UI.SupportsVirtualTerminal) { [Console]::Write([string][char]27+'[1;31m'+$q+[char]27+'[0m') } else { Write-Host $q -ForegroundColor Red -NoNewline }; if ([Console]::ReadLine() -cne 'YES') { exit 1 }; foreach ($path in @('build','dist')) { try { $attributes=[IO.File]::GetAttributes([IO.Path]::GetFullPath($path)) } catch [IO.FileNotFoundException],[IO.DirectoryNotFoundException] { continue }; if (($attributes -band [IO.FileAttributes]::ReparsePoint) -or -not ($attributes -band [IO.FileAttributes]::Directory)) { throw ('Cannot clean linked or non-directory output: '+$path) } }; exit 0"
exit /b %ERRORLEVEL%
