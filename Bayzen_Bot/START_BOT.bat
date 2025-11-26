@echo off
chcp 65001 >nul
echo.
echo ========================================
echo    🤖 Bayzen Bot Запуск
echo ========================================
echo.
echo Проверка конфигурации...
if not exist config.json (
    echo ❌ Файл config.json не найден!
    pause
    exit /b 1
)
echo ✅ Конфигурация найдена
echo.
echo Запуск бота...
echo.
py bot.py
pause

