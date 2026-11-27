#!/usr/bin/env bash
# Inicia el SGI en macOS o Linux: crea el entorno virtual la primera vez, instala y ejecuta.
set -e
cd "$(dirname "$0")"
if [ ! -x ".venv/bin/python" ]; then
  echo "Creando el entorno virtual..."
  python3 -m venv .venv
  echo "Instalando dependencias..."
  .venv/bin/python -m pip install --upgrade pip
  .venv/bin/python -m pip install -r requirements.txt
fi
.venv/bin/python run.py
