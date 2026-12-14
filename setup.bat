@echo off
REM One-time setup: Python environment, Ollama models, regulatory knowledge base.
cd /d "%~dp0"
where ollama >nul 2>nul || (echo Ollama is not installed. Get it from https://ollama.com/download & pause & exit /b 1)
if not exist .venv (
  echo Creating virtual environment...
  python -m venv .venv || (echo Python 3.11+ is required. & pause & exit /b 1)
)
call .venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
echo Pulling small local models (about 4.5 GB in total)...
ollama pull qwen3:1.7b
ollama pull gemma3:4b
ollama pull embeddinggemma
echo Building the regulatory knowledge base from the live sources...
python scripts\build_kb.py
echo.
echo Setup complete. Start the app with run.bat
pause
