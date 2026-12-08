@echo off
rem Instala o Agente de Vagas sem precisar de administrador.
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "instalar.ps1" %*
echo.
pause
