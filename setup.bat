@echo off
REM One-time setup: Python environment, Ollama models, regulatory knowledge base.
cd /d "%~dp0"
where ollama >nul 2>nul || (echo Ollama is not installed. Get it from https://ollama.com/download & pause & exit /b 1)
if not exist .venv (
  python -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" || goto :python_error
  echo Creating virtual environment...
  python -m venv .venv || goto :failed
)
".venv\Scripts\python.exe" -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" || goto :python_error
".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto :failed
echo Pulling small local models (about 4.5 GB in total)...
ollama pull qwen3:1.7b || goto :failed
ollama pull gemma3:4b || goto :failed
ollama pull embeddinggemma || goto :failed
echo Building the regulatory knowledge base from local snapshots...
".venv\Scripts\python.exe" scripts\build_kb.py || goto :failed
echo.
echo Setup complete. Start the app with run.bat
pause
exit /b 0

:python_error
echo Python 3.11 or newer is required. If .venv was created with an older Python, recreate it with a supported interpreter.
pause
exit /b 1

:failed
echo Setup stopped after the error above. Resolve that error and rerun setup.bat.
pause
exit /b 1
