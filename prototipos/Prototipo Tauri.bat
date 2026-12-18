@echo off
setlocal
rem Abre o PROTOTIPO da interface nova na moldura TAURI (escrita em Rust, usa o Edge WebView2 do Windows).
rem O programa do Tauri precisa ser MONTADO (compilado). Dois jeitos:
rem   1. baixar pronto do GitHub: aba Actions, "Prototipos da interface", ultima execucao, arquivo
rem      "prototipo-tauri"; extrair o .exe dentro de prototipos\tauri\pronto\  (veja o LEIA-ME.md);
rem   2. com o Rust instalado neste PC, este .bat monta sozinho (demora uns minutos na primeira vez).
title Prototipo Tauri
cd /d "%~dp0.."
call "Studio (modo desenvolvedor).bat" preparar
if errorlevel 1 exit /b 1
set "EXE=%~dp0tauri\pronto\famosozora-prototipo-tauri.exe"
if exist "%EXE%" goto abrir
set "EXE=%~dp0tauri\src-tauri\target\release\famosozora-prototipo-tauri.exe"
if exist "%EXE%" goto abrir
where cargo >nul 2>nul
if errorlevel 1 goto sem_rust
echo Montando o Tauri com o Rust deste PC, so na primeira vez. Pode demorar alguns minutos...
pushd "%~dp0tauri\src-tauri"
cargo build --release
popd
if exist "%EXE%" goto abrir
:sem_rust
echo.
echo O programa do Tauri ainda nao esta neste PC.
echo Baixe pronto do GitHub: na pagina que vai abrir, clique na execucao mais nova,
echo baixe o arquivo "prototipo-tauri" e extraia o .exe dentro da pasta:
echo   %~dp0tauri\pronto\
echo Depois abra este .bat de novo.
start "" "https://github.com/MatheusLarrubiaLemos/famosozora-studio/actions/workflows/prototipos.yml"
pause
exit /b 1
:abrir
start "" "%EXE%"
exit /b 0
