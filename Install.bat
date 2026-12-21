@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  python setup_windows.py %*
) else (
  py -3 setup_windows.py %*
)
if errorlevel 1 echo Setup did not complete. Please check the messages above.
pause
