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
) else if exist "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" (
  "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" -m venv .venv
) else (
  py -3.11 -m venv .venv
)
if errorlevel 1 goto failed
:check
".venv\Scripts\python.exe" -c "import cv2, mediapipe, onnxruntime, PIL, comtypes.client, cryptography, segno; from mss import MSS; assert hasattr(mediapipe, 'solutions')" >nul 2>&1
if not errorlevel 1 goto models
echo Installing local hand-tracking dependencies. Internet is needed only for setup.
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto failed
:models
if exist "models\aether-v6-nano.onnx" if exist "models\unigaze_b16_joint_fp16.onnx" goto launch
echo Downloading the gaze and button models, about 185 MB. This happens only once.
".venv\Scripts\python.exe" get_models.py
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
echo Setup/start failed. Check your internet connection, and that 64-bit Python 3.11 is installed:
echo   winget install Python.Python.3.11
pause
exit /b 1

