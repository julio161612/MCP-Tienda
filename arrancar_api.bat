@echo off
chcp 65001 >nul
rem Arranca la API de la tienda. Debe estar en una carpeta hermana: "API REST Tienda".
cd /d "%~dp0..\API REST Tienda" || (echo No encuentro la carpeta de la API. & pause & exit /b 1)
set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
echo API de la tienda. Deja esta ventana abierta; cierrala para apagar la API.
"%PY%" -m uvicorn app.main:app
pause
