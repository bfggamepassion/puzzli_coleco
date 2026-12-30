@echo off
rem Lance Puzzli CPC dans Caprice32 (CPC 6128).
rem Autre emplacement de l'emulateur : definir CAP32 (chemin complet de cap32.exe).
setlocal
set "DSK=%~dp0build\puzzli_cpc.dsk"
if not defined CAP32 set "CAP32=%~dp0..\kit-amstrad-cpc\tools\caprice32\cap32-win64\cap32.exe"

if not exist "%DSK%" python "%~dp0cpc\tools\build.py"
if not exist "%DSK%" goto :erreur_dsk
if not exist "%CAP32%" goto :erreur_emu

for %%F in ("%CAP32%") do cd /d "%%~dpF"
start "" "%CAP32%" -O system.model=2 -O system.ram_size=128 -a "RUN\"DISC" "%DSK%"
exit /b 0

:erreur_dsk
echo Disquette absente et compilation impossible : voir cpc\README.md
pause
exit /b 1

:erreur_emu
echo Emulateur introuvable : %CAP32%
pause
exit /b 1
