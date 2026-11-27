@echo off
REM Inicia el SGI en Windows: crea el entorno virtual la primera vez, instala y ejecuta.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Creando el entorno virtual...
  py -3 -m venv .venv 2>nul || python -m venv .venv
  if errorlevel 1 (
    echo No se encontro Python. Instalelo desde https://www.python.org/downloads/ y marque "Add Python to PATH".
    pause
    exit /b 1
  )
  echo Instalando dependencias...
  ".venv\Scripts\python.exe" -m pip install --upgrade pip
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)
".venv\Scripts\python.exe" run.py
pause
