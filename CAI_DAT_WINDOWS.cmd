@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo === Cai dat moi truong HanaFlow Studio ===
if not exist ".venv" (
    python -m venv .venv
)
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
echo.
echo Hoan tat! Chay CHAY_APP.cmd de mo giao dien hoac CHAY_CLI.cmd de dung dong lenh.
pause
