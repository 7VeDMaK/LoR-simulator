@echo off
title LoR Combat Engine Launcher
echo Запускаю боевую систему...
echo.

:: Переходим в папку, где лежит этот скрипт (чтобы пути не ломались)
cd /d "%~dp0"

:: Берём Python из .venv, если он есть
set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"

:: Проверка, установлен ли streamlit
"%PY%" -m streamlit --version >nul 2>&1
if %errorlevel% neq 0 (
    echo ОШИБКА: Streamlit не найден!
    echo Пожалуйста, установите его командой: "%PY%" -m pip install -r requirements.txt
    echo.
    pause
    exit /b
)

:: Запуск приложения
"%PY%" -m streamlit run app.py

:: Если приложение закрылось с ошибкой, не закрывать окно сразу
if %errorlevel% neq 0 (
    echo.
    echo Произошла ошибка при выполнении.
    pause
)