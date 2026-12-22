@echo off
setlocal
rem Compara a versao anterior do Studio com esta: gera o MESMO material (Shorts, previa do episodio ou serie) com as duas,
rem mede e abre uma pagina de antes e depois com teste cego. Nada muda nos seus projetos. Fechou no meio? Abra de novo e
rem escolha o mesmo projeto: ele continua de onde parou.
rem   "Medir qualidade.bat"             -> mostra os seus projetos e pergunta qual
rem   "Medir qualidade.bat" --amostra   -> usa videos de mentira (so para ver a ferramenta funcionando)
title FamosoZora Studio - medir qualidade
chcp 65001 >nul
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0build\preparar_dev.ps1" preparar
if errorlevel 2 exit /b 2
if errorlevel 1 (
  echo.
  echo [ERRO] A preparacao falhou. Tire um print desta janela e mande pro Claude.
  pause
  exit /b 1
)
set PYTHONIOENCODING=utf-8
cd /d "%~dp0app"
"%~dp0.venv\Scripts\python.exe" -m qualidade.comparar %*
echo.
pause
