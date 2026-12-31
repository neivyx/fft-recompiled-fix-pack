@echo off
rem Starts install_fixes.py with whichever Python 3 this PC has.
setlocal
cd /d "%~dp0"
set "PACK_PY=%LOCALAPPDATA%\retcomm\toolchains\cmake-clang-v1\latest\python\python.exe"
py -3 -c "" >nul 2>nul
if not errorlevel 1 (
  py -3 install_fixes.py %*
  goto done
)
python -c "" >nul 2>nul
if not errorlevel 1 (
  python install_fixes.py %*
  goto done
)
if exist "%PACK_PY%" (
  "%PACK_PY%" install_fixes.py %*
  goto done
)
echo Python 3 was not found. Install it from https://www.python.org and run this again.
:done
echo.
pause
