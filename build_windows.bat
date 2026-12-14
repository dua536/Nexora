@echo off
REM Builds dist\AutoPilotPro\AutoPilotPro.exe  (run from the project folder)
python -m venv .venv || goto :error
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt || goto :error
python tools\generate_assets.py
pyinstaller AutoPilotPro.spec --noconfirm --clean || goto :error
echo.
echo Build finished: dist\AutoPilotPro\AutoPilotPro.exe
dist\AutoPilotPro\AutoPilotPro.exe --selftest
goto :eof
:error
echo Build failed.
exit /b 1
