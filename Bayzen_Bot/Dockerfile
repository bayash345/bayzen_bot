# Используем официальный Python образ
FROM python:3.11-slim

# Устанавливаем рабочую директорию
WORKDIR /app

# Обновляем pip
RUN pip install --upgrade pip

# Копируем файл зависимостей
COPY requirements.txt .

# Устанавливаем зависимости
RUN pip install --no-cache-dir -r requirements.txt

# Копируем весь код приложения
COPY . .

# Создаем директорию для данных (если нужно)
RUN mkdir -p /app/data

# Устанавливаем переменные окружения по умолчанию
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

# Проверяем, что bot.py существует (может быть в корне или в подпапке)
RUN if [ -f bot.py ]; then \
        echo "✅ bot.py найден в корне"; \
    elif [ -f Bayzen_Bot/bot.py ]; then \
        echo "✅ bot.py найден в Bayzen_Bot/"; \
    else \
        echo "❌ ERROR: bot.py не найден!"; \
        exit 1; \
    fi

# Запускаем бота
# Используем python с флагом -u для unbuffered output (логи в реальном времени)
# Пробуем запустить из корня, если не найден - из подпапки
CMD sh -c "if [ -f bot.py ]; then python -u bot.py; elif [ -f Bayzen_Bot/bot.py ]; then cd Bayzen_Bot && python -u bot.py; else echo 'ERROR: bot.py not found!'; exit 1; fi"

