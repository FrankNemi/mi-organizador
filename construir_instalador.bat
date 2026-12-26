@echo off
chcp 65001 >nul
cd /d "%~dp0"
py -m pip install --upgrade -r requirements.txt pyinstaller || goto fin
py herramientas\compilar.py
:fin
pause
