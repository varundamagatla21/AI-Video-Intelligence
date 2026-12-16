@echo off
setlocal
cd /d "%~dp0" || goto fail
set "PY=venv\Scripts\python.exe"
if exist "%PY%" goto check
py -3.12 -m venv venv
if exist "%PY%" goto check
python -m venv venv || goto fail
:check
"%PY%" -c "import sys; assert sys.version_info[:2]==(3,12) and sys.maxsize>2**32, 'Use 64-bit Python 3.12'" || goto fail
if exist "venv\vista-ready" goto launch
echo First run - downloading dependencies. Keep this window open.
"%PY%" -m pip install torch==2.15.0 torchvision==0.29.2 --index-url https://download.pytorch.org/whl/cpu || goto fail
"%PY%" -m pip install -r requirements.txt || goto fail
"%PY%" -c "import torch, torchvision, django, cv2, lap, ultralytics" || goto fail
echo OK>venv\vista-ready
:launch
"%PY%" launch.py
if errorlevel 1 goto fail
exit /b 0
:fail
echo Startup stopped. Check the messages above and README.md.
pause
exit /b 1
