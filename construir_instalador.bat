@echo off
chcp 65001 >nul
title Crear instalador de Mi Organizador
cd /d "%~dp0"
if not exist mi_organizador.py echo No encuentro mi_organizador.py en esta carpeta. & goto fin
if not exist icono.ico echo AVISO: no hay icono.ico en esta carpeta, se usara el icono por defecto.
echo.
echo [1/3] Instalando dependencias...
py -m pip install --upgrade pywebview pystray pillow cryptography pyinstaller || goto error
set ICONO=
if exist icono.ico set ICONO=--icon icono.ico --add-data "icono.ico;."
echo.
echo [2/3] Creando el programa (MiOrganizador.exe)...
py -m PyInstaller --noconfirm --clean --onedir --windowed --name MiOrganizador --hidden-import pystray._win32 %ICONO% mi_organizador.py || goto error
echo.
echo [3/3] Creando el instalador...
set ISCC=
for %%P in ("%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" "%ProgramFiles%\Inno Setup 6\ISCC.exe" "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe") do if exist %%P set ISCC=%%~P
if "%ISCC%"=="" goto sininno
"%ISCC%" instalador.iss || goto error
echo.
echo LISTO. Tu instalador esta en: %~dp0Output\Instalar_MiOrganizador.exe
echo Huella SHA-256 (para el actualizador):
certutil -hashfile "%~dp0Output\Instalar_MiOrganizador.exe" SHA256
goto fin
:sininno
echo.
echo El programa ya esta en dist\MiOrganizador\MiOrganizador.exe
echo Para crear el instalador instala Inno Setup 6 (gratis, jrsoftware.org) y ejecuta este archivo otra vez.
goto fin
:error
echo.
echo Ocurrio un error. Revisa que Python este instalado (con "Add Python to PATH").
:fin
pause
