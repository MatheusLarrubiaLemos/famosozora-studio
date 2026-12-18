@echo off
setlocal
rem Abre o PROTOTIPO da interface nova na moldura ELECTRON (traz o proprio navegador Chromium dentro).
rem Na primeira vez baixa o Electron do GitHub oficial dele (uns 160 MB) para prototipos\electron\_electron.
rem Nao precisa instalar o Node.js.
title Prototipo Electron
set "ELECTRON_VERSAO=45.8.2"
cd /d "%~dp0.."
call "Studio (modo desenvolvedor).bat" preparar
if errorlevel 1 exit /b 1
set "PASTA=%~dp0electron\_electron"
if exist "%PASTA%\electron.exe" goto abrir
echo Baixando o Electron %ELECTRON_VERSAO%, so na primeira vez. Uns 160 MB, pode demorar...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; $z=Join-Path $env:TEMP 'electron-prototipo.zip'; Invoke-WebRequest 'https://github.com/electron/electron/releases/download/v%ELECTRON_VERSAO%/electron-v%ELECTRON_VERSAO%-win32-x64.zip' -OutFile $z; Expand-Archive $z -DestinationPath '%PASTA%' -Force; Remove-Item $z"
if errorlevel 1 goto erro
if not exist "%PASTA%\electron.exe" goto erro
:abrir
start "" "%PASTA%\electron.exe" "%~dp0electron"
exit /b 0
:erro
echo.
echo [ERRO] Nao consegui baixar o Electron. Tire um print desta janela e mande pro Claude.
pause
exit /b 1
