@echo off
setlocal
cd /d "%~dp0"
if exist "python\pythonw.exe" (
  start "" /D "%~dp0" "python\pythonw.exe" -s shortcuts.py
  exit /b 0
)
if exist ".venv\Scripts\python.exe" goto check
if exist "%LOCALAPPDATA%\Python\pythoncore-3.11-64\python.exe" (
  "%LOCALAPPDATA%\Python\pythoncore-3.11-64\python.exe" -m venv .venv
) else (
  py -3.11 -m venv .venv
)
if errorlevel 1 goto failed
:check
".venv\Scripts\python.exe" -c "import cv2, mediapipe, onnxruntime, PIL, comtypes.client, cryptography, segno; from mss import MSS; assert hasattr(mediapipe, 'solutions')" >nul 2>&1
if not errorlevel 1 goto launch
echo Installing local hand-tracking dependencies. Internet is needed only for setup.
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto failed
:launch
if exist ".venv\Scripts\pythonw.exe" (
  start "" /D "%~dp0" ".venv\Scripts\pythonw.exe" shortcuts.py
  exit /b 0
)
".venv\Scripts\python.exe" shortcuts.py
if errorlevel 1 goto failed
exit /b 0
:failed
echo.
echo Setup/start failed. Use Windows x64 and Python 3.11, and make sure pip can access PyPI.
pause
exit /b 1

