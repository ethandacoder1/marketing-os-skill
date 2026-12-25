@echo off
rem Runs the core from any folder. Skips the Microsoft Store "python" shortcut, which only prints an advert.
setlocal
set "MOS_PY="
for /f "delims=" %%P in ('where python 2^>nul ^| findstr /v /i "\\WindowsApps\\"') do if not defined MOS_PY set "MOS_PY=%%P"
if not defined MOS_PY for /d %%D in ("%LOCALAPPDATA%\Python\pythoncore-3*") do set "MOS_PY=%%D\python.exe"
if not defined MOS_PY (echo Python 3.11 or newer was not found. Install it from python.org. & exit /b 9)
pushd "%~dp0" || exit /b 1
"%MOS_PY%" -m mos %*
set "MOS_EXIT=%ERRORLEVEL%"
popd
exit /b %MOS_EXIT%
