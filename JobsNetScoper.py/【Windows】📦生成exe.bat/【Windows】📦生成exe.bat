@echo off
setlocal DisableDelayedExpansion
rem Keep this launcher ASCII; native PowerShell owns localized messages.
set "JOBSNETSCOPE_ORIGINAL_CP="
for /f "tokens=2 delims=:" %%C in ('chcp') do for /f %%D in ("%%C") do set "JOBSNETSCOPE_ORIGINAL_CP=%%D"
for /f "delims=0123456789" %%D in ("%JOBSNETSCOPE_ORIGINAL_CP%") do set "JOBSNETSCOPE_ORIGINAL_CP="
if defined JOBSNETSCOPE_ORIGINAL_CP chcp 65001 >nul
rem Capture paths from this launcher; never depend on the user's working directory.
pushd "%~dp0.."
if errorlevel 1 goto path_error
set "JOBSNETSCOPE_ROOT=%CD%"
set "JOBSNETSCOPE_EXIT=1"
set "JOBSNETSCOPE_RECEIPT="
set "JOBSNETSCOPE_NATIVE_HELPER=%JOBSNETSCOPE_ROOT%\bootstrap\native-windows.ps1\native-windows.ps1"
if not exist "%JOBSNETSCOPE_ROOT%\JobsNetScoper\src\netscope\bootstrap.py" goto source_error
if not exist "%JOBSNETSCOPE_NATIVE_HELPER%" goto helper_error
rem Probe installed interpreters before touching PowerShell execution policy.
set "PYTHON_BIN="
set "PYTHON_MANAGER_AUTOMATIC_INSTALL=false"
set "PYLAUNCHER_ALLOW_INSTALL="
for /f "delims=" %%P in ('where python.exe 2^>nul') do (
  set "JOBSNETSCOPE_CANDIDATE=%%P"
  call :try_python
  if defined PYTHON_BIN goto python_ready
)
for /f "delims=" %%P in ('where python3.exe 2^>nul') do (
  set "JOBSNETSCOPE_CANDIDATE=%%P"
  call :try_python
  if defined PYTHON_BIN goto python_ready
)
rem -0p only lists already installed runtimes in both old and new Python launchers.
where py.exe >nul 2>&1
if errorlevel 1 goto native_repair
for /f "tokens=1,*" %%A in ('py -0p 2^>nul') do (
  set "JOBSNETSCOPE_LISTED_PATH=%%B"
  call :try_listed_python
  if defined PYTHON_BIN goto python_ready
)
:native_repair
if not defined JOBSNETSCOPE_ORIGINAL_CP goto codepage_error
chcp 65001 >nul
if errorlevel 1 goto codepage_error
set "JOBSNETSCOPE_POWERSHELL=%SystemRoot%\Sysnative\WindowsPowerShell\v1.0\powershell.exe"
if exist "%JOBSNETSCOPE_POWERSHELL%" goto choose_receipt
set "JOBSNETSCOPE_POWERSHELL=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"
if not exist "%JOBSNETSCOPE_POWERSHELL%" goto powershell_error
:choose_receipt
set "JOBSNETSCOPE_RECEIPT=%TEMP%\JobsNetScoper-bootstrap-%RANDOM%-%RANDOM%.txt"
if exist "%JOBSNETSCOPE_RECEIPT%" goto choose_receipt
if exist "%JOBSNETSCOPE_RECEIPT%.uv" goto choose_receipt
if exist "%JOBSNETSCOPE_RECEIPT%.approved" goto choose_receipt
"%JOBSNETSCOPE_POWERSHELL%" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%JOBSNETSCOPE_NATIVE_HELPER%" -OutputFile "%JOBSNETSCOPE_RECEIPT%"
set "JOBSNETSCOPE_EXIT=%ERRORLEVEL%"
if not "%JOBSNETSCOPE_EXIT%"=="0" goto native_failed
rem Re-establish the encoding used by the helper's UTF-8 path receipts.
chcp 65001 >nul
if errorlevel 1 goto receipt_error
if not exist "%JOBSNETSCOPE_RECEIPT%" goto receipt_error
set "PYTHON_BIN="
set /p "PYTHON_BIN="<"%JOBSNETSCOPE_RECEIPT%"
if not defined PYTHON_BIN goto receipt_error
if not exist "%PYTHON_BIN%" goto receipt_error
if exist "%JOBSNETSCOPE_RECEIPT%.approved" set "JOBSNETSCOPE_INSTALL_APPROVED=1"
if exist "%JOBSNETSCOPE_RECEIPT%.uv" set /p "JOBSNETSCOPE_UV="<"%JOBSNETSCOPE_RECEIPT%.uv"
:python_ready
set "PYTHONPATH=%JOBSNETSCOPE_ROOT%\JobsNetScoper\src;%PYTHONPATH%"
rem Arguments stay on the original BAT-to-Python path, not through PowerShell parsing.
"%PYTHON_BIN%" -m netscope.build windows %*
set "JOBSNETSCOPE_EXIT=%ERRORLEVEL%"
goto cleanup
:native_failed
>&2 echo Native bootstrap stopped ^(exit %JOBSNETSCOPE_EXIT%^). See the message above.
>&2 echo If Group Policy blocked the bundled helper, contact its administrator.
goto cleanup
:receipt_error
>&2 echo Native bootstrap did not return a usable Python path.
set "JOBSNETSCOPE_EXIT=1"
goto cleanup
:source_error
>&2 echo Missing startup module: "%JOBSNETSCOPE_ROOT%\JobsNetScoper\src\netscope\bootstrap.py"
>&2 echo Extract the complete JobsNetScoper.py folder before running this entry point.
goto finish
:helper_error
>&2 echo Missing native bootstrap helper: "%JOBSNETSCOPE_NATIVE_HELPER%"
>&2 echo Extract the complete JobsNetScoper.py folder before running this entry point.
goto finish
:powershell_error
>&2 echo Windows PowerShell 5.1 was not found.
goto finish
:codepage_error
>&2 echo Could not use UTF-8 and preserve the current console code page. Run this entry in Command Prompt.
goto finish
:cleanup
if not defined JOBSNETSCOPE_RECEIPT goto finish
if exist "%JOBSNETSCOPE_RECEIPT%" del /q "%JOBSNETSCOPE_RECEIPT%" >nul 2>&1
if exist "%JOBSNETSCOPE_RECEIPT%.uv" del /q "%JOBSNETSCOPE_RECEIPT%.uv" >nul 2>&1
if exist "%JOBSNETSCOPE_RECEIPT%.approved" del /q "%JOBSNETSCOPE_RECEIPT%.approved" >nul 2>&1
:finish
call :restore_codepage
if not "%JOBSNETSCOPE_EXIT%"=="0" if not "%JOBSNETSCOPE_NO_PAUSE%"=="1" pause
popd
exit /b %JOBSNETSCOPE_EXIT%
:path_error
call :restore_codepage
>&2 echo Could not open the project folder. Extract the complete ZIP first.
if not "%JOBSNETSCOPE_NO_PAUSE%"=="1" pause
exit /b 1

:restore_codepage
if not defined JOBSNETSCOPE_ORIGINAL_CP exit /b 0
chcp %JOBSNETSCOPE_ORIGINAL_CP% >nul
if errorlevel 1 >&2 echo Could not restore the original console code page.
exit /b 0

rem Try one existing executable without changing global aliases or user configuration.
:try_python
if not exist "%JOBSNETSCOPE_CANDIDATE%" exit /b 1
set "JOBSNETSCOPE_ALIAS_CHECK=%JOBSNETSCOPE_CANDIDATE:\Microsoft\WindowsApps\=%"
if /i not "%JOBSNETSCOPE_ALIAS_CHECK%"=="%JOBSNETSCOPE_CANDIDATE%" exit /b 1
"%JOBSNETSCOPE_CANDIDATE%" -c "import sys;sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>&1
if errorlevel 1 exit /b 1
set "PYTHON_BIN=%JOBSNETSCOPE_CANDIDATE%"
exit /b 0
rem Legacy py -0p may prefix its default interpreter with an asterisk.
:try_listed_python
for /f "tokens=* delims= " %%P in ("%JOBSNETSCOPE_LISTED_PATH%") do set "JOBSNETSCOPE_LISTED_PATH=%%P"
if "%JOBSNETSCOPE_LISTED_PATH:~0,1%"=="*" set "JOBSNETSCOPE_LISTED_PATH=%JOBSNETSCOPE_LISTED_PATH:~1%"
for /f "tokens=* delims= " %%P in ("%JOBSNETSCOPE_LISTED_PATH%") do set "JOBSNETSCOPE_CANDIDATE=%%P"
call :try_python
exit /b %ERRORLEVEL%
