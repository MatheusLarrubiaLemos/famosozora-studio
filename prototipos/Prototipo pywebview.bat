@echo off
setlocal
rem Abre o PROTOTIPO da interface nova na moldura PYWEBVIEW: tudo em Python, num programa so,
rem usando o Edge WebView2 que ja vem no Windows. Na primeira vez instala a biblioteca pywebview no .venv.
title Prototipo pywebview
cd /d "%~dp0.."
call "Studio (modo desenvolvedor).bat" preparar
if errorlevel 1 exit /b 1
cd /d "%~dp0.."
".venv\Scripts\python.exe" -c "import webview" 2>nul
if not errorlevel 1 goto abrir
echo Instalando o pywebview, so na primeira vez...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q pywebview==6.2.1
if errorlevel 1 goto erro
:abrir
start "" ".venv\Scripts\pythonw.exe" "prototipos\pywebview\abrir.py"
exit /b 0
:erro
echo.
echo [ERRO] Nao consegui instalar o pywebview. Tire um print desta janela e mande pro Claude.
pause
exit /b 1
