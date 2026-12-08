@echo off
rem Abre o app do Agente de Vagas sem deixar janela de console aberta.
cd /d "%~dp0"
where pythonw >nul 2>&1
if %errorlevel%==0 (
    start "" pythonw "app_vagas.py"
) else (
    start "" python "app_vagas.py"
)
