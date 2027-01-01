@echo off
setlocal
if not defined PLATFORMIO_CORE_DIR set "PLATFORMIO_CORE_DIR=%USERPROFILE%\.platformio"
set "PYTHON_EXE=%PLATFORMIO_CORE_DIR%\penv\Scripts\python.exe"
if not exist "%PYTHON_EXE%" (
  echo Cannot find PlatformIO's Python, which this needs.
  pause
  exit /b 1
)
"%PYTHON_EXE%" "%~dp0pump_test.py"
pause
