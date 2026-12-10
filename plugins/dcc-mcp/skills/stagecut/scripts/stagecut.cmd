@echo off
setlocal
rem Keep execution and exit-status propagation outside parenthesized blocks:
rem cmd.exe expands %ERRORLEVEL% when it parses a block, before the command
rem inside that block runs, which would report a stale status.
if defined STAGECUT_BIN if exist "%STAGECUT_BIN%" goto :run_bin
where stagecut.exe >nul 2>nul
if not errorlevel 1 goto :run_path

set "SCRIPT_DIR=%~dp0"
for %%I in ("%SCRIPT_DIR%..\..\..\..\..") do set "REPO_ROOT=%%~fI"

if exist "%REPO_ROOT%\runtime\stagecut-windows-x64\stagecut.exe" (
  set "STAGECUT_BIN=%REPO_ROOT%\runtime\stagecut-windows-x64\stagecut.exe"
  goto :run_bin
)
if exist "%REPO_ROOT%\target\release\stagecut.exe" (
  set "STAGECUT_BIN=%REPO_ROOT%\target\release\stagecut.exe"
  goto :run_bin
)
if exist "%USERPROFILE%\.local\bin\stagecut.exe" (
  set "STAGECUT_BIN=%USERPROFILE%\.local\bin\stagecut.exe"
  goto :run_bin
)

echo stagecut.exe not found. Install from https://github.com/dcc-mcp/stagecut/releases or set STAGECUT_BIN. 1>&2
exit /b 127

:run_path
stagecut.exe %*
exit /b %ERRORLEVEL%

:run_bin
"%STAGECUT_BIN%" %*
exit /b %ERRORLEVEL%
