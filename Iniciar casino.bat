@echo off
title Casino de Oficiales
cd /d "%~dp0"
echo Preparando el Casino de Oficiales...
python -m pip install -r requirements.txt --quiet --disable-pip-version-check
if errorlevel 1 (
  echo.
  echo No se encontro Python. Instalalo desde python.org marcando "Add python.exe to PATH".
  pause
  exit /b
)
python app.py --abrir
pause
