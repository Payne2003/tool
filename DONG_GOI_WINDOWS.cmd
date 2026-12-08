@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Chua cai moi truong. Hay chay CAI_DAT_WINDOWS.cmd truoc.
    pause
    exit /b 1
)
call .venv\Scripts\activate.bat
pip install -r requirements-build.txt
python packaging\make_icons.py
pyinstaller --clean --noconfirm packaging\HanaFlow.spec
if errorlevel 1 (
    echo Loi dong goi PyInstaller!
    pause
    exit /b 1
)
dist\HanaFlow\HanaFlow.exe --self-check dist\self-check.txt
type dist\self-check.txt
del /q dist\self-check.txt 2>nul

set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ISCC%" (
    for /f "delims=" %%v in ('python -c "from core.version import APP_VERSION; print(APP_VERSION)"') do set "APPVER=%%v"
    "%ISCC%" "/DAppVersion=%APPVER%" packaging\HanaFlow.iss
    echo.
    echo Da tao bo cai: dist\HanaFlow-Setup-%APPVER%.exe
) else (
    echo.
    echo Da dong goi app tai: dist\HanaFlow\HanaFlow.exe (+ hanaflow-cli.exe)
    echo (Cai Inno Setup 6 neu muon tao them file HanaFlow-Setup.exe)
)
pause
