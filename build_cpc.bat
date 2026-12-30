@echo off
rem Compile Puzzli CPC : build\puzzli_cpc.dsk (voir cpc\README.md)
python "%~dp0cpc\tools\build.py" %*
pause
