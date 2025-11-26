import asyncio    
import json
import os
from datetime import datetime, timedelta
from html import escape
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
import random
import string

# Состояния FSM для регистрации
class RegistrationStates(StatesGroup):
    waiting_for_code = State()
    waiting_for_sum = State()
    waiting_for_date = State()
    code_request_message_id = State()  # Для хранения ID сообщения с запросом кода

# Состояния FSM для калькулятора суммы
class CalculatorStates(StatesGroup):
    waiting_for_amount_som = State()      # Ожидание суммы в сомах
    waiting_for_date = State()             # Ожидание даты
    waiting_for_dollar_rate = State()      # Ожидание курса доллара
    waiting_for_withdrawals_count = State()  # Ожидание количества выводов
    waiting_for_previous_remainder_choice = State()  # Ожидание выбора (Да/Нет) по остатку
    waiting_for_previous_remainder_amount = State()  # Ожидание суммы остатка прошлого дня
    waiting_for_edit_confirmation = State()  # Ожидание подтверждения редактирования
    waiting_for_edit_text = State()  # Ожидание редактированного текста
    waiting_for_edit_withdrawals = State()  # Ожидание редактирования выводов в объявлении
    waiting_for_edit_item_withdrawals = State()  # Ожидание редактирования отдельного вывода

# Состояния FSM для админского раздела "Выводы пользователей"
class AdminWithdrawalsStates(StatesGroup):
    waiting_for_username_details = State()  # Ожидание ника для детального просмотра
    waiting_for_username_delete = State()  # Ожидание ника для удаления выводов
    waiting_for_delete_count = State()  # Ожидание количества записей для удаления
    waiting_for_delete_text = State()  # Ожидание текста для удаления выбранной части

# Глобальные переменные
ADMIN_ID = None  # Будет установлен из конфига
ADMIN_USERNAME = None  # Альтернативный способ проверки администратора (как в Bayzen Learn)
USERS_FILE = "users.json"
CODES_FILE = "codes.json"
CALCULATIONS_FILE = "calculations.json"  # Файл для хранения истории расчетов
WITHDRAWALS_ANNOUNCEMENTS_FILE = "withdrawals_announcements.json"  # Файл для хранения объявлений о выплатах
PAYMENT_NOTIFICATIONS_FILE = "payment_notifications.json"  # Файл для хранения уведомлений о платежах
ADMIN_CALCULATIONS_FILE = "admin_calculations.json"  # Файл для хранения расчетов для админа (не удаляются когда пользователь удаляет)
ACCESS_CODES = {}  # Словарь активных (неиспользованных) кодов
REGISTERED_USERS = {}  # Зарегистрированные пользователи (код привязан к пользователю)
CALCULATIONS = {}  # История расчетов {user_id: [list of calculations]}
ADMIN_CALCULATIONS = {}  # Расчеты для админа {user_id: [list of calculations]} - копия, которая не удаляется
WITHDRAWALS_ANNOUNCEMENTS = {}  # Объявления о выплатах {user_id: [list of announcements]}
PAYMENT_NOTIFICATIONS = []  # Уведомления о подтверждениях оплаты [{user_id, user_name, username, confirmed_at, read, notification_id}]

# Загрузка конфигурации
def load_config():
    global ADMIN_ID, ADMIN_USERNAME
    try:
        # Сначала проверяем переменные окружения (приоритет для bothost.ru)
        # Проверяем ADMIN_ID
        admin_id_env = os.getenv("ADMIN_ID")
        print(f"🔍 Проверка переменной окружения ADMIN_ID: {admin_id_env}")
        
        if admin_id_env:
            try:
                # Убираем пробелы и кавычки, если есть
                admin_id_env = admin_id_env.strip().strip('"').strip("'")
                ADMIN_ID = int(admin_id_env)
                print(f"✅ ADMIN_ID загружен из переменной окружения: {ADMIN_ID}")
            except ValueError as e:
                print(f"⚠️ Неверный формат ADMIN_ID в переменной окружения: {admin_id_env}")
                print(f"   Ошибка: {e}")
        
        # Проверяем ADMIN_USERNAME (как в Bayzen Learn)
        admin_username_env = os.getenv("ADMIN_USERNAME")
        print(f"🔍 Проверка переменной окружения ADMIN_USERNAME: {admin_username_env}")
        
        if admin_username_env:
            ADMIN_USERNAME = admin_username_env.strip().strip('"').strip("'")
            print(f"✅ ADMIN_USERNAME загружен из переменной окружения: {ADMIN_USERNAME}")
        
        # Если переменных окружения нет, используем config.json
        if os.path.exists("config.json"):
            with open("config.json", "r") as f:
                config = json.load(f)
                admin_id = config.get("admin_id")
                if admin_id:
                    ADMIN_ID = int(admin_id) if isinstance(admin_id, (int, str)) else None
                    print(f"✅ ADMIN_ID загружен из config.json: {ADMIN_ID}")
                else:
                    print("⚠️ ADMIN_ID не найден в config.json")
                
                admin_username = config.get("admin_username")
                if admin_username:
                    ADMIN_USERNAME = admin_username
                    print(f"✅ ADMIN_USERNAME загружен из config.json: {ADMIN_USERNAME}")
        else:
            # Создаем конфиг с placeholder
            config = {"admin_id": None, "admin_username": None, "bot_token": ""}
            with open("config.json", "w") as f:
                json.dump(config, f, indent=2)
            print("⚠️ config.json не найден, создан новый файл")
    except Exception as e:
        print(f"❌ Ошибка загрузки конфига: {e}")
        import traceback
        traceback.print_exc()

# Загрузка сохраненных данных
def load_data():
    global ACCESS_CODES, REGISTERED_USERS, CALCULATIONS, ADMIN_CALCULATIONS, WITHDRAWALS_ANNOUNCEMENTS, PAYMENT_NOTIFICATIONS
    try:
        if os.path.exists(CODES_FILE):
            with open(CODES_FILE, "r", encoding="utf-8") as f:
                content = f.read().strip()
                ACCESS_CODES = json.loads(content) if content else {}
        else:
            ACCESS_CODES = {}
            
        if os.path.exists(USERS_FILE):
            with open(USERS_FILE, "r", encoding="utf-8") as f:
                content = f.read().strip()
                REGISTERED_USERS = json.loads(content) if content else {}
        else:
            REGISTERED_USERS = {}
            
        if os.path.exists(CALCULATIONS_FILE):
            with open(CALCULATIONS_FILE, "r", encoding="utf-8") as f:
                content = f.read().strip()
                CALCULATIONS = json.loads(content) if content else {}
        else:
            CALCULATIONS = {}
        
        if os.path.exists(ADMIN_CALCULATIONS_FILE):
            with open(ADMIN_CALCULATIONS_FILE, "r", encoding="utf-8") as f:
                content = f.read().strip()
                ADMIN_CALCULATIONS = json.loads(content) if content else {}
        else:
            ADMIN_CALCULATIONS = {}
            
        if os.path.exists(WITHDRAWALS_ANNOUNCEMENTS_FILE):
            with open(WITHDRAWALS_ANNOUNCEMENTS_FILE, "r", encoding="utf-8") as f:
                content = f.read().strip()
                WITHDRAWALS_ANNOUNCEMENTS = json.loads(content) if content else {}
        else:
            WITHDRAWALS_ANNOUNCEMENTS = {}
        
        if os.path.exists(PAYMENT_NOTIFICATIONS_FILE):
            with open(PAYMENT_NOTIFICATIONS_FILE, "r", encoding="utf-8") as f:
                content = f.read().strip()
                PAYMENT_NOTIFICATIONS = json.loads(content) if content else []
        else:
            PAYMENT_NOTIFICATIONS = []
    except Exception as e:
        print(f"Ошибка загрузки данных: {e}")
        ACCESS_CODES = {}
        REGISTERED_USERS = {}
        CALCULATIONS = {}
        ADMIN_CALCULATIONS = {}
        WITHDRAWALS_ANNOUNCEMENTS = {}
        PAYMENT_NOTIFICATIONS = []

# Сохранение данных
def save_data():
    try:
        with open(CODES_FILE, "w", encoding="utf-8") as f:
            json.dump(ACCESS_CODES, f, indent=2, ensure_ascii=False)
        with open(USERS_FILE, "w", encoding="utf-8") as f:
            json.dump(REGISTERED_USERS, f, indent=2, ensure_ascii=False)
        with open(CALCULATIONS_FILE, "w", encoding="utf-8") as f:
            json.dump(CALCULATIONS, f, indent=2, ensure_ascii=False)
        with open(ADMIN_CALCULATIONS_FILE, "w", encoding="utf-8") as f:
            json.dump(ADMIN_CALCULATIONS, f, indent=2, ensure_ascii=False)
        with open(WITHDRAWALS_ANNOUNCEMENTS_FILE, "w", encoding="utf-8") as f:
            json.dump(WITHDRAWALS_ANNOUNCEMENTS, f, indent=2, ensure_ascii=False)
        with open(PAYMENT_NOTIFICATIONS_FILE, "w", encoding="utf-8") as f:
            json.dump(PAYMENT_NOTIFICATIONS, f, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"Ошибка сохранения данных: {e}")

# Генерация уникального кода доступа
def generate_code(length=8):
    characters = string.ascii_uppercase + string.digits
    max_attempts = 1000
    for _ in range(max_attempts):
        code = ''.join(random.choice(characters) for _ in range(length))
        # Проверяем уникальность: код не должен быть в активных и у пользователей
        if code not in ACCESS_CODES:
            # Проверяем что код не используется каким-либо пользователем
            is_unique = True
            for user_data in REGISTERED_USERS.values():
                if user_data.get("access_code") == code:
                    is_unique = False
                    break
            if is_unique:
                return code
    # Если не получилось сгенерировать уникальный, пробуем еще раз с большей длиной
    return ''.join(random.choice(characters) for _ in range(length + 1))

# Проверка является ли пользователь админом (как в Bayzen Learn)
async def is_admin(user_id, username=None):
    """
    Проверяет, является ли пользователь администратором.
    Проверяет по ID (ADMIN_ID) или по username (ADMIN_USERNAME), как в Bayzen Learn.
    """
    # Перезагружаем конфиг перед проверкой (на случай если настройки были обновлены)
    load_config()
    
    user_id_str = str(user_id)
    admin_id_str = str(ADMIN_ID) if ADMIN_ID is not None else "None"
    admin_username_str = ADMIN_USERNAME if ADMIN_USERNAME else "None"
    user_username_str = username if username else "None"
    
    print(f"🔍 Проверка администратора: User ID={user_id_str}, Username={user_username_str}")
    print(f"   ADMIN_ID={admin_id_str}, ADMIN_USERNAME={admin_username_str}")
    
    # Проверка по ID (приоритет)
    if ADMIN_ID is not None:
        is_admin_by_id = user_id_str == admin_id_str
        if is_admin_by_id:
            print(f"✅ Пользователь {user_id_str} определен как администратор по ID (ADMIN_ID: {admin_id_str})")
            return True
    
    # Проверка по username (альтернатива, как в Bayzen Learn)
    if ADMIN_USERNAME and username:
        is_admin_by_username = username.lower() == ADMIN_USERNAME.lower()
        if is_admin_by_username:
            print(f"✅ Пользователь {user_username_str} определен как администратор по username (ADMIN_USERNAME: {admin_username_str})")
            return True
    
    # Если ни одна проверка не прошла
    if ADMIN_ID is None and ADMIN_USERNAME is None:
        print(f"⚠️ ADMIN_ID и ADMIN_USERNAME не установлены. User ID: {user_id_str}, Username: {user_username_str}")
    else:
        print(f"❌ Пользователь {user_id_str} ({user_username_str}) НЕ является администратором")
    
    return False

# Проверка зарегистрирован ли пользователь
async def is_registered(user_id):
    load_data()  # Обновляем данные перед проверкой
    return str(user_id) in REGISTERED_USERS

# Проверка заблокирован ли пользователь
async def is_blocked(user_id):
    """Проверяет, заблокирован ли пользователь"""
    load_data()
    user_id_str = str(user_id)
    if user_id_str in REGISTERED_USERS:
        return REGISTERED_USERS[user_id_str].get("blocked", False)
    return False

# Блокировка пользователя
def block_user(user_id, last_message_id=None, last_message_text=None, last_message_keyboard=None):
    """Блокирует пользователя и сохраняет его последнее состояние"""
    global REGISTERED_USERS
    load_data()
    user_id_str = str(user_id)
    if user_id_str in REGISTERED_USERS:
        REGISTERED_USERS[user_id_str]["blocked"] = True
        REGISTERED_USERS[user_id_str]["blocked_at"] = datetime.now().isoformat()
        # Сохраняем последнее состояние пользователя перед блокировкой
        if last_message_id:
            REGISTERED_USERS[user_id_str]["last_state_before_block"] = {
                "message_id": last_message_id,
                "text": last_message_text,
                "keyboard": last_message_keyboard  # Сохраняем как dict для восстановления
            }
        save_data()
        return True
    return False

# Разблокировка пользователя
def unblock_user(user_id):
    """Разблокирует пользователя"""
    global REGISTERED_USERS
    load_data()
    user_id_str = str(user_id)
    if user_id_str in REGISTERED_USERS:
        REGISTERED_USERS[user_id_str]["blocked"] = False
        if "blocked_at" in REGISTERED_USERS[user_id_str]:
            del REGISTERED_USERS[user_id_str]["blocked_at"]
        REGISTERED_USERS[user_id_str]["unblocked_at"] = datetime.now().isoformat()
        save_data()
        return True
    return False

# Форматирование курса доллара (убирает .0 если целое число)
def format_dollar_rate(rate):
    """Форматирует курс доллара, убирая .0 для целых чисел"""
    if rate % 1 == 0:
        return str(int(rate))
    return str(rate).rstrip('0').rstrip('.')

# Получение заголовка и кнопки "Назад" в зависимости от режима редактирования
def get_calc_ui_elements(state_data):
    """Возвращает заголовок и кнопку для режима редактирования или создания"""
    is_editing = state_data.get("is_editing", False)
    if is_editing:
        return "✏️ Редактирование расчета\n\n", "🔙 Отмена", "calc_edit_cancel"
    return "💼 Посчитать сумму\n\n", "🔙 Назад", None

# Сохранение результата расчета
def save_calculation(user_id, result_text, date_str=None, total_withdrawals=0):
    """Сохраняет результат расчета в историю пользователя и дублирует в админские выводы"""
    global CALCULATIONS, ADMIN_CALCULATIONS
    load_data()  # Обновляем данные
    
    user_id_str = str(user_id)
    if user_id_str not in CALCULATIONS:
        CALCULATIONS[user_id_str] = []
    
    calculation = {
        "text": result_text,
        "created_at": datetime.now().isoformat(),
        "date": date_str,
        "total_withdrawals": total_withdrawals  # Общее количество выводов за день
    }
    
    CALCULATIONS[user_id_str].append(calculation)
    
    # Дублируем в админские выводы
    if user_id_str not in ADMIN_CALCULATIONS:
        ADMIN_CALCULATIONS[user_id_str] = []
    
    # Создаем копию для админа (чтобы изменения пользователя не влияли напрямую)
    admin_calculation = {
        "text": result_text,
        "created_at": datetime.now().isoformat(),
        "date": date_str,
        "total_withdrawals": total_withdrawals,
        "original_index": len(CALCULATIONS[user_id_str]) - 1  # Индекс в оригинальном массиве
    }
    
    ADMIN_CALCULATIONS[user_id_str].append(admin_calculation)
    save_data()
    return len(CALCULATIONS[user_id_str]) - 1  # Возвращаем индекс сохраненного расчета

# Получение истории расчетов пользователя
def get_user_calculations(user_id, include_hidden=False):
    """Возвращает список расчетов пользователя
    
    Args:
        user_id: ID пользователя
        include_hidden: Если True, включает скрытые (удаленные) расчеты
    """
    load_data()
    user_id_str = str(user_id)
    calculations = CALCULATIONS.get(user_id_str, [])
    
    # Если не нужно включать скрытые, фильтруем их
    if not include_hidden:
        calculations = [calc for calc in calculations if not calc.get("hidden", False)]
    
    return calculations

# Получение всех расчетов пользователя (включая скрытые) для объявлений о выплатах
def get_all_user_calculations(user_id):
    """Возвращает все расчеты пользователя, включая скрытые (для объявлений)"""
    return get_user_calculations(user_id, include_hidden=True)

# Обновление расчета в истории
def update_calculation(user_id, index, new_text):
    """Обновляет текст расчета по индексу и синхронизирует с админскими выводами"""
    global CALCULATIONS, ADMIN_CALCULATIONS
    load_data()
    
    user_id_str = str(user_id)
    if user_id_str in CALCULATIONS and 0 <= index < len(CALCULATIONS[user_id_str]):
        CALCULATIONS[user_id_str][index]["text"] = new_text
        CALCULATIONS[user_id_str][index]["updated_at"] = datetime.now().isoformat()
        
        # Обновляем соответствующий расчет в админских выводах
        if user_id_str in ADMIN_CALCULATIONS:
            # Ищем расчет с таким же original_index
            found_by_index = False
            for admin_calc in ADMIN_CALCULATIONS[user_id_str]:
                if admin_calc.get("original_index") == index:
                    admin_calc["text"] = new_text
                    admin_calc["updated_at"] = datetime.now().isoformat()
                    found_by_index = True
                    break
            # Если не нашли по original_index, пробуем обновить по порядку
            if not found_by_index and index < len(ADMIN_CALCULATIONS[user_id_str]):
                admin_calc = ADMIN_CALCULATIONS[user_id_str][index]
                admin_calc["text"] = new_text
                admin_calc["updated_at"] = datetime.now().isoformat()
        
        save_data()
        return True
    return False

# Полное обновление расчета (текст, дата, выводы)
def update_calculation_full(user_id, index, new_text, date_str=None, total_withdrawals=0):
    """Полностью обновляет расчет: текст, дату и количество выводов, и синхронизирует с админскими выводами"""
    global CALCULATIONS, ADMIN_CALCULATIONS
    load_data()
    
    user_id_str = str(user_id)
    if user_id_str in CALCULATIONS and 0 <= index < len(CALCULATIONS[user_id_str]):
        CALCULATIONS[user_id_str][index]["text"] = new_text
        CALCULATIONS[user_id_str][index]["updated_at"] = datetime.now().isoformat()
        if date_str:
            CALCULATIONS[user_id_str][index]["date"] = date_str
        if total_withdrawals is not None:
            CALCULATIONS[user_id_str][index]["total_withdrawals"] = total_withdrawals
        
        # Обновляем соответствующий расчет в админских выводах
        if user_id_str in ADMIN_CALCULATIONS:
            # Ищем расчет с таким же original_index
            found_by_index = False
            for admin_calc in ADMIN_CALCULATIONS[user_id_str]:
                if admin_calc.get("original_index") == index:
                    admin_calc["text"] = new_text
                    admin_calc["updated_at"] = datetime.now().isoformat()
                    if date_str:
                        admin_calc["date"] = date_str
                    if total_withdrawals is not None:
                        admin_calc["total_withdrawals"] = total_withdrawals
                    found_by_index = True
                    break
            # Если не нашли по original_index, пробуем обновить по порядку (для совместимости)
            if not found_by_index and index < len(ADMIN_CALCULATIONS[user_id_str]):
                admin_calc = ADMIN_CALCULATIONS[user_id_str][index]
                admin_calc["text"] = new_text
                admin_calc["updated_at"] = datetime.now().isoformat()
                if date_str:
                    admin_calc["date"] = date_str
                if total_withdrawals is not None:
                    admin_calc["total_withdrawals"] = total_withdrawals
        
        save_data()
        return True
    return False

# Создание клавиатуры для расчета с пагинацией
def create_calculation_keyboard(calc_index, total_calculations, page_num=None):
    """Создает клавиатуру с кнопками для расчета и навигацией"""
    if page_num is None:
        # Если страница не указана, вычисляем из индекса (последний = страница 1)
        page_num = total_calculations - calc_index
    
    keyboard_buttons = []
    
    # Кнопки действий - две строки по две кнопки
    keyboard_buttons.append([
        InlineKeyboardButton(text="📋 Скопировать текст", callback_data=f"calc_copy_{calc_index}"),
        InlineKeyboardButton(text="✏️ Редактировать", callback_data=f"calc_edit_{calc_index}")
    ])
    keyboard_buttons.append([
        InlineKeyboardButton(text="🗑️ Удалить", callback_data=f"calc_delete_{calc_index}"),
        InlineKeyboardButton(text="🔙 На главный меню", callback_data="back_to_main")
    ])
    
    # Кнопка "Создать новый расчет"
    keyboard_buttons.append([InlineKeyboardButton(text="➕ Создать новый расчет", callback_data="calc_new")])
    
    # Кнопки навигации (пагинация) - в самом низу
    if total_calculations > 1:
        nav_buttons = []
        # Показываем максимум 5 кнопок страниц
        max_buttons = 5
        start_page = max(1, page_num - 2)
        end_page = min(total_calculations, start_page + max_buttons - 1)
        
        # Кнопка "Назад" если не на первой странице
        if page_num > 1:
            prev_calc_index = calc_index + 1
            nav_buttons.append(InlineKeyboardButton(text="◀️", callback_data=f"calc_page_{prev_calc_index}"))
        
        # Кнопки номеров страниц
        for p in range(start_page, end_page + 1):
            p_calc_index = total_calculations - p  # Инвертируем (последний = страница 1)
            if p == page_num:
                nav_buttons.append(InlineKeyboardButton(text=f"•{p}•", callback_data=f"calc_page_current_{p_calc_index}"))
            else:
                nav_buttons.append(InlineKeyboardButton(text=str(p), callback_data=f"calc_page_{p_calc_index}"))
        
        # Кнопка "Вперед" если не на последней странице
        if page_num < total_calculations:
            next_calc_index = calc_index - 1
            nav_buttons.append(InlineKeyboardButton(text="▶️", callback_data=f"calc_page_{next_calc_index}"))
        
        if nav_buttons:
            keyboard_buttons.append(nav_buttons)
    
    return InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)

# Получение расчета по странице (последний = страница 1)
def get_calculation_by_page(user_id, page=1):
    """Возвращает расчет по номеру страницы (1 = последний расчет)"""
    calculations = get_user_calculations(user_id)
    
    if not calculations:
        return None, None, 0
    
    total = len(calculations)
    # Инвертируем: страница 1 = последний расчет (индекс total - 1)
    calc_index = total - page
    
    if 0 <= calc_index < total:
        return calculations[calc_index], calc_index, total
    
    return None, None, total

# Формирование текста для отображения одного расчета на странице
def format_calculation_page(user_id, page=1):
    """Формирует текст для отображения одного расчета на странице"""
    calculation, calc_index, total = get_calculation_by_page(user_id, page)
    
    if not calculation:
        return None, None, 0
    
    calc_text = calculation["text"]
    
    # Добавляем информацию о странице, если расчетов больше одного
    if total > 1:
        page_info = f"📄 Страница {page} из {total}\n\n"
        calc_text = page_info + calc_text
    
    keyboard = create_calculation_keyboard(calc_index, total, page)
    
    return calc_text, keyboard, total

# Удаление HTML тегов для чистого текста (для копирования)
def strip_html(text):
    """Удаляет HTML теги из текста"""
    import re
    # Удаляем HTML теги
    text = re.sub(r'<[^>]+>', '', text)
    # Заменяем HTML сущности
    text = text.replace('&lt;', '<').replace('&gt;', '>').replace('&amp;', '&')
    return text

# Парсинг даты из строки (формат: DD.MM.YYYY)
def parse_date(date_str):
    """Парсит дату из строки формата DD.MM.YYYY"""
    try:
        return datetime.strptime(date_str, "%d.%m.%Y")
    except Exception:
        return None

# Определение дня недели по номеру (0=понедельник, 6=воскресенье)
def get_weekday_number(date_obj):
    """Возвращает номер дня недели (0=понедельник, 6=воскресенье)"""
    return date_obj.weekday()

# Расчет выводов по дням для выплаты
def calculate_withdrawals_by_days(user_id):
    """
    Рассчитывает выводы по дням согласно правилам выплаты:
    - Вторник выплачивается за: суббота, воскресенье, понедельник
    - Суббота выплачивается за: вторник, среда, четверг, пятница
    
    Использует все расчеты, включая скрытые (удаленные из раздела "Посчитать сумму")
    """
    calculations = get_all_user_calculations(user_id)  # Включаем скрытые расчеты
    
    if not calculations:
        return None
    
    # Группировка по периодам выплаты
    tuesday_period = []  # За субботу, воскресенье, понедельник
    saturday_period = []  # За вторник, среду, четверг, пятницу
    
    for calc in calculations:
        date_str = calc.get("date")
        if not date_str:
            continue
        
        date_obj = parse_date(date_str)
        if not date_obj:
            continue
        
        weekday = get_weekday_number(date_obj)
        total_withdrawals = calc.get("total_withdrawals", 0)
        
        # Суббота=5, Воскресенье=6, Понедельник=0 → выплата во вторник
        # Вторник=1, Среда=2, Четверг=3, Пятница=4 → выплата в субботу
        if weekday in [5, 6, 0]:  # Суббота, Воскресенье, Понедельник
            tuesday_period.append({
                "date": date_str,
                "weekday": weekday,
                "withdrawals": total_withdrawals
            })
        elif weekday in [1, 2, 3, 4]:  # Вторник, Среда, Четверг, Пятница
            saturday_period.append({
                "date": date_str,
                "weekday": weekday,
                "withdrawals": total_withdrawals
            })
    
    # Сортируем элементы в каждом периоде по дате (от новых к старым)
    # Функция для сортировки по дате
    def sort_by_date(item):
        date_obj = parse_date(item.get("date", ""))
        if date_obj:
            return date_obj
        return datetime.min
    
    # Сортируем в обратном порядке (последние записи первыми)
    tuesday_period.sort(key=sort_by_date, reverse=True)
    saturday_period.sort(key=sort_by_date, reverse=True)
    
    # Названия дней недели
    weekday_names = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"]
    
    # Подсчет общих выводов для каждого периода
    tuesday_total = sum(item["withdrawals"] for item in tuesday_period)
    saturday_total = sum(item["withdrawals"] for item in saturday_period)
    
    return {
        "tuesday": {
            "total": tuesday_total,
            "items": tuesday_period,
            "weekdays": [5, 6, 0]  # Суббота, Воскресенье, Понедельник
        },
        "saturday": {
            "total": saturday_total,
            "items": saturday_period,
            "weekdays": [1, 2, 3, 4]  # Вторник, Среда, Четверг, Пятница
        },
        "weekday_names": weekday_names
    }

# Вычисление следующей субботы
def get_next_saturday():
    """Возвращает дату следующей субботы в формате DD.MM.YYYY"""
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    # Суббота = 5 (0=понедельник, 6=воскресенье)
    current_weekday = today.weekday()
    
    # Вычисляем количество дней до следующей субботы
    if current_weekday == 5:
        # Если сегодня суббота, берем следующую (через 7 дней)
        days_until_saturday = 7
    elif current_weekday < 5:
        # Если сегодня понедельник-пятница (0-4), суббота через (5 - current_weekday) дней
        # Например: если сегодня понедельник (0), то (5-0)=5 дней до субботы
        days_until_saturday = (5 - current_weekday)
    else:
        # Если сегодня воскресенье (6), следующая суббота через 6 дней
        days_until_saturday = 6
    
    next_saturday = today + timedelta(days=days_until_saturday)
    return next_saturday.strftime("%d.%m.%Y")

# Вычисление следующего вторника
def get_next_tuesday():
    """Возвращает дату следующего вторника в формате DD.MM.YYYY"""
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    # Вторник = 1 (0=понедельник, 6=воскресенье)
    current_weekday = today.weekday()
    
    # Вычисляем количество дней до следующего вторника
    if current_weekday == 1:
        # Если сегодня вторник, берем следующий (через 7 дней)
        days_until_tuesday = 7
    elif current_weekday == 0:
        # Если сегодня понедельник, вторник завтра
        days_until_tuesday = 1
    elif current_weekday > 1:
        # Если сегодня среда-воскресенье (2-6), второй через (8 - current_weekday) дней
        # Например: если сегодня среда (2), то (8-2)=6 дней до следующего вторника
        days_until_tuesday = (8 - current_weekday)
    
    next_tuesday = today + timedelta(days=days_until_tuesday)
    return next_tuesday.strftime("%d.%m.%Y")

# Создание или обновление объявлений о выплатах
def create_or_update_withdrawals_announcements(user_id):
    """
    Создает или обновляет объявления о выплатах на основе расчетов.
    Возвращает список объявлений.
    """
    global WITHDRAWALS_ANNOUNCEMENTS
    load_data()
    
    withdrawals_data = calculate_withdrawals_by_days(user_id)
    if not withdrawals_data:
        return []
    
    user_id_str = str(user_id)
    if user_id_str not in WITHDRAWALS_ANNOUNCEMENTS:
        WITHDRAWALS_ANNOUNCEMENTS[user_id_str] = []
    
    weekday_names = withdrawals_data["weekday_names"]
    tuesday_data = withdrawals_data["tuesday"]
    saturday_data = withdrawals_data["saturday"]
    
    announcements = []
    
    # Объявление для выплаты во вторник
    if tuesday_data["items"] or tuesday_data["total"] > 0:
        tuesday_date = get_next_tuesday()
        announcement = {
            "type": "tuesday",
            "payment_date": tuesday_date,
            "period_days": "Суббота, Воскресенье, Понедельник",
            "items": tuesday_data["items"],
            "total_withdrawals": tuesday_data["total"],
            "created_at": datetime.now().isoformat()
        }
        announcements.append(announcement)
    
    # Объявление для выплаты в субботу
    if saturday_data["items"] or saturday_data["total"] > 0:
        saturday_date = get_next_saturday()
        announcement = {
            "type": "saturday",
            "payment_date": saturday_date,
            "period_days": "Вторник, Среда, Четверг, Пятница",
            "items": saturday_data["items"],
            "total_withdrawals": saturday_data["total"],
            "created_at": datetime.now().isoformat()
        }
        announcements.append(announcement)
    
    # Сортируем объявления по дате выплаты (ближайшее первым)
    # Парсим даты для сортировки
    def parse_payment_date(date_str):
        """Парсит дату в формате DD.MM.YYYY в datetime для сортировки"""
        try:
            return datetime.strptime(date_str, "%d.%m.%Y")
        except:
            return datetime.max
    
    # Сортируем: сначала ближайшая дата
    announcements.sort(key=lambda x: parse_payment_date(x.get("payment_date", "")))
    
    # Обновляем объявления пользователя
    WITHDRAWALS_ANNOUNCEMENTS[user_id_str] = announcements
    save_data()
    
    return announcements

# Получение объявлений пользователя
def get_user_withdrawals_announcements(user_id):
    """Возвращает список объявлений о выплатах пользователя"""
    load_data()
    user_id_str = str(user_id)
    return WITHDRAWALS_ANNOUNCEMENTS.get(user_id_str, [])

# Получение объявления по странице (последнее = страница 1)
def get_withdrawal_announcement_by_page(user_id, page=1):
    """Возвращает объявление по номеру страницы (1 = последнее объявление)"""
    announcements = get_user_withdrawals_announcements(user_id)
    
    if not announcements:
        return None, None, 0
    
    total = len(announcements)
    # Инвертируем: страница 1 = последнее объявление (индекс total - 1)
    announcement_index = total - page
    
    if 0 <= announcement_index < total:
        return announcements[announcement_index], announcement_index, total
    
    return None, None, total

# Форматирование правил выплаты
def format_payout_rules():
    """Возвращает текст с правилами выплаты"""
    text = "📌 <b>Правила выплаты:</b>\n\n"
    text += "• <b>Во вторник</b> выплачивается зарплата за:\n"
    text += "  Суббота, Воскресенье, Понедельник\n\n"
    text += "• <b>В субботу</b> выплачивается зарплата за:\n"
    text += "  Вторник, Среда, Четверг, Пятница\n\n"
    text += "────────────────────────\n"
    return text

# Форматирование объявления для отображения
def format_withdrawal_announcement(announcement, weekday_names):
    """Форматирует объявление о выплате для отображения"""
    if not announcement:
        return None
    
    announcement_type = announcement.get("type")
    payment_date = announcement.get("payment_date", "")
    period_days = announcement.get("period_days", "")
    items = announcement.get("items", [])
    total_withdrawals = announcement.get("total_withdrawals", 0)
    
    # Определяем название дня выплаты
    payment_day = "вторник" if announcement_type == "tuesday" else "субботу"
    payment_day_preposition = "во" if announcement_type == "tuesday" else "в"
    
    # Парсим дату для определения дня недели
    try:
        date_obj = datetime.strptime(payment_date, "%d.%m.%Y")
        weekday_num = date_obj.weekday()
        weekday_names_list = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"]
        weekday_name = weekday_names_list[weekday_num]
    except:
        weekday_name = payment_day
    
    text = f"💰 <b>Ваша выплата состоится {payment_day_preposition} {payment_day}</b>\n"
    text += f"📅 {weekday_name}, {payment_date}\n\n"
    text += f"За: {period_days}\n\n"
    
    if items:
        for item in items:
            weekday_name = weekday_names[item["weekday"]]
            withdrawals = item.get("withdrawals", 0)
            text += f"• {item['date']} ({weekday_name}): <b>{withdrawals} выводов</b>\n"
        text += f"\n<b>Итого: {total_withdrawals} выводов</b>"
    else:
        text += "Нет расчетов за этот период"
    
    return text

# Формирование текста и клавиатуры для отображения одного объявления на странице
def format_withdrawal_announcement_page(user_id, page=1, include_rules=False):
    """Формирует текст и клавиатуру для отображения одного объявления на странице"""
    weekday_names = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"]
    announcement, announcement_index, total = get_withdrawal_announcement_by_page(user_id, page)
    
    if not announcement:
        return None, None, 0
    
    # Формируем текст объявления
    announcement_text = format_withdrawal_announcement(announcement, weekday_names)
    
    # Добавляем правила выплаты в начало, если указано
    if include_rules:
        rules_text = format_payout_rules()
        announcement_text = rules_text + "\n" + announcement_text
    
    # Добавляем информацию о странице, если объявлений больше одного
    if total > 1:
        page_info = f"📄 Страница {page} из {total}\n\n"
        # Если есть правила, вставляем информацию о странице после правил, но перед объявлением
        if include_rules:
            # Разделяем правила и объявление
            parts = announcement_text.split("\n💰", 1)
            if len(parts) == 2:
                announcement_text = parts[0] + "\n" + page_info + "💰" + parts[1]
            else:
                announcement_text = page_info + announcement_text
        else:
            announcement_text = page_info + announcement_text
    
    keyboard = create_withdrawal_announcement_keyboard(announcement_index, total, page_num=page)
    
    return announcement_text, keyboard, total

# Создание клавиатуры для объявления о выплате
def create_withdrawal_announcement_keyboard(announcement_index, total_announcements, page_num=None):
    """Создает клавиатуру с кнопками для объявления и навигацией"""
    if page_num is None:
        page_num = total_announcements - announcement_index
    
    keyboard_buttons = []
    
    # Кнопка редактирования/удаления выводов (открывает страницы отдельных выводов)
    keyboard_buttons.append([
        InlineKeyboardButton(text="Изменить (удалить) выводы", callback_data="wd_edit_items")
    ])
    
    # Кнопка "На главный меню"
    keyboard_buttons.append([InlineKeyboardButton(text="🔙 На главный меню", callback_data="back_to_main")])
    
    # Кнопки навигации (пагинация) - в самом низу
    if total_announcements > 1:
        nav_buttons = []
        max_buttons = 5
        start_page = max(1, page_num - 2)
        end_page = min(total_announcements, start_page + max_buttons - 1)
        
        # Кнопка "Назад" если не на первой странице
        if page_num > 1:
            prev_ann_index = announcement_index + 1
            nav_buttons.append(InlineKeyboardButton(text="◀️", callback_data=f"wd_page_{prev_ann_index}"))
        
        # Кнопки номеров страниц
        for p in range(start_page, end_page + 1):
            p_ann_index = total_announcements - p
            if p == page_num:
                nav_buttons.append(InlineKeyboardButton(text=f"•{p}•", callback_data=f"wd_page_current_{p_ann_index}"))
            else:
                nav_buttons.append(InlineKeyboardButton(text=str(p), callback_data=f"wd_page_{p_ann_index}"))
        
        # Кнопка "Вперед" если не на последней странице
        if page_num < total_announcements:
            next_ann_index = announcement_index - 1
            nav_buttons.append(InlineKeyboardButton(text="▶️", callback_data=f"wd_page_{next_ann_index}"))
        
        if nav_buttons:
            keyboard_buttons.append(nav_buttons)
    
    return InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)

# Получение всех выводов из всех объявлений пользователя
def get_all_withdrawal_items(user_id):
    """Возвращает список всех выводов из всех объявлений с метаданными"""
    announcements = get_user_withdrawals_announcements(user_id)
    all_items = []
    
    for ann_index, announcement in enumerate(announcements):
        items = announcement.get("items", [])
        for item_index, item in enumerate(items):
            all_items.append({
                "announcement_index": ann_index,
                "item_index": item_index,
                "date": item.get("date", ""),
                "weekday": item.get("weekday", 0),
                "withdrawals": item.get("withdrawals", 0),
                "announcement_type": announcement.get("type", ""),
                "payment_date": announcement.get("payment_date", "")
            })
    
    # Сортируем по дате (последний вывод = первый в списке после реверса)
    # Но сохраняем порядок обратный для пагинации (последний = страница 1)
    all_items.sort(key=lambda x: (parse_date(x["date"]) or datetime.min, x["announcement_index"], x["item_index"]))
    all_items.reverse()  # Последний вывод теперь первый
    
    return all_items

# Получение вывода по странице (последний = страница 1)
def get_withdrawal_item_by_page(user_id, page=1):
    """Возвращает вывод по номеру страницы (1 = последний вывод)"""
    all_items = get_all_withdrawal_items(user_id)
    
    if not all_items:
        return None, None, 0
    
    total = len(all_items)
    # Инвертируем: страница 1 = последний вывод (индекс total - 1)
    item_index_global = total - page
    
    if 0 <= item_index_global < total:
        return all_items[item_index_global], item_index_global, total
    
    return None, None, total

# Форматирование одного вывода для отображения
def format_withdrawal_item_page(user_id, page=1):
    """Формирует текст и клавиатуру для отображения одного вывода на странице"""
    weekday_names = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"]
    item, item_index_global, total = get_withdrawal_item_by_page(user_id, page)
    
    if not item:
        return None, None, 0
    
    # Формируем текст вывода
    weekday_name = weekday_names[item["weekday"]]
    withdrawals = item.get("withdrawals", 0)
    
    text = "📅 <b>Вывод за день</b>\n\n"
    text += f"• {item['date']} ({weekday_name}): <b>{withdrawals} выводов</b>"
    
    # Добавляем информацию о странице, если выводов больше одного
    if total > 1:
        page_info = f"📄 Страница {page} из {total}\n\n"
        text = page_info + text
    
    keyboard = create_withdrawal_item_keyboard(item_index_global, total, page)
    
    return text, keyboard, total

# Создание клавиатуры для отдельного вывода
def create_withdrawal_item_keyboard(item_index_global, total_items, page_num=None):
    """Создает клавиатуру с кнопками для вывода и навигацией (как в расчетах)"""
    if page_num is None:
        page_num = total_items - item_index_global
    
    keyboard_buttons = []
    
    # Кнопки действий - "Редактировать" и "Удалить" в одном ряду
    keyboard_buttons.append([
        InlineKeyboardButton(text="✏️ Редактировать", callback_data=f"wd_item_edit_{item_index_global}"),
        InlineKeyboardButton(text="🗑️ Удалить", callback_data=f"wd_item_delete_{item_index_global}")
    ])
    
    # Кнопка "К объявлению" отдельно ниже
    keyboard_buttons.append([
        InlineKeyboardButton(text="🔙 К объявлению", callback_data="wd_back_to_announcement")
    ])
    
    # Кнопки навигации (пагинация) - в самом низу
    if total_items > 1:
        nav_buttons = []
        # Показываем максимум 5 кнопок страниц
        max_buttons = 5
        start_page = max(1, page_num - 2)
        end_page = min(total_items, start_page + max_buttons - 1)
        
        # Кнопка "Назад" если не на первой странице
        if page_num > 1:
            prev_item_index = item_index_global + 1
            nav_buttons.append(InlineKeyboardButton(text="◀️", callback_data=f"wd_item_page_{prev_item_index}"))
        
        # Кнопки номеров страниц
        for p in range(start_page, end_page + 1):
            p_item_index = total_items - p  # Инвертируем (последний = страница 1)
            if p == page_num:
                nav_buttons.append(InlineKeyboardButton(text=f"•{p}•", callback_data=f"wd_item_page_current_{p_item_index}"))
            else:
                nav_buttons.append(InlineKeyboardButton(text=str(p), callback_data=f"wd_item_page_{p_item_index}"))
        
        # Кнопка "Вперед" если не на последней странице
        if page_num < total_items:
            next_item_index = item_index_global - 1
            nav_buttons.append(InlineKeyboardButton(text="▶️", callback_data=f"wd_item_page_{next_item_index}"))
        
        if nav_buttons:
            keyboard_buttons.append(nav_buttons)
    
    return InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)

# Обновление отдельного вывода в объявлении и исходном расчете
def update_withdrawal_item(user_id, item_index_global, new_withdrawals):
    """Обновляет количество выводов в конкретном item и исходном расчете"""
    global WITHDRAWALS_ANNOUNCEMENTS, CALCULATIONS
    load_data()
    
    all_items = get_all_withdrawal_items(user_id)
    
    if item_index_global < 0 or item_index_global >= len(all_items):
        return False
    
    item = all_items[item_index_global]
    item_date = item["date"]
    user_id_str = str(user_id)
    
    # Сначала обновляем в исходном расчете (calculations.json)
    if user_id_str in CALCULATIONS:
        for calc in CALCULATIONS[user_id_str]:
            if calc.get("date") == item_date:
                calc["total_withdrawals"] = new_withdrawals
                calc["updated_at"] = datetime.now().isoformat()
                break
    
    # Сохраняем изменения в calculations
    save_data()
    
    # Обновляем объявления заново на основе обновленных calculations
    # Это пересоздаст объявления с правильными данными
    create_or_update_withdrawals_announcements(user_id)
    save_data()
    
    return True

# Обновление выводов в объявлении
def update_withdrawal_announcement(user_id, announcement_index, new_total):
    """Обновляет количество выводов в объявлении"""
    global WITHDRAWALS_ANNOUNCEMENTS
    load_data()
    
    user_id_str = str(user_id)
    if user_id_str in WITHDRAWALS_ANNOUNCEMENTS and 0 <= announcement_index < len(WITHDRAWALS_ANNOUNCEMENTS[user_id_str]):
        WITHDRAWALS_ANNOUNCEMENTS[user_id_str][announcement_index]["total_withdrawals"] = new_total
        WITHDRAWALS_ANNOUNCEMENTS[user_id_str][announcement_index]["updated_at"] = datetime.now().isoformat()
        save_data()
        return True
    return False

# Функция для возврата удаленного пользователя к экрану ввода кода
async def send_code_request(callback: types.CallbackQuery, state: FSMContext):
    """Отправляет запрос на ввод кода доступа для удаленного пользователя"""
    # ВАЖНО: Админ не должен видеть запрос кода!
    load_config()
    username = callback.from_user.username
    if await is_admin(callback.from_user.id, username):
        # Если это админ, показываем админ-меню вместо запроса кода
        await callback.message.edit_text(
            "👋 Добро пожаловать, Администратор!\n\n"
            "Выберите действие:",
            reply_markup=create_admin_menu()
        )
        await callback.answer()
        return
    
    await state.clear()
    # Сохраняем ID текущего сообщения для последующего редактирования
    current_msg_id = callback.message.message_id
    
    # Пытаемся отредактировать существующее сообщение
    try:
        await callback.message.edit_text(
            "🔐 Для использования бота Bayzen нужен код доступа.\n\n"
            "Ваш аккаунт был удален из системы.\n\n"
            "Введите код доступа, который вы получили от администратора:"
        )
        await state.update_data(code_request_message_id=current_msg_id)
    except Exception:
        # Если не удалось отредактировать, удаляем старое сообщение и отправляем новое
        try:
            await callback.message.delete()
        except Exception:
            pass
        sent_message = await callback.message.answer(
            "🔐 Для использования бота Bayzen нужен код доступа.\n\n"
            "Ваш аккаунт был удален из системы.\n\n"
            "Введите код доступа, который вы получили от администратора:"
        )
        await state.update_data(code_request_message_id=sent_message.message_id)
    await state.set_state(RegistrationStates.waiting_for_code)
    await callback.answer()

# Получение пользователей по странице (страница 1 = первые пользователи)
def get_users_by_page(page=1, users_per_page=10):
    """Возвращает пользователей для конкретной страницы"""
    load_data()
    user_items = list(REGISTERED_USERS.items())
    
    if not user_items:
        return [], 0, 0
    
    total = len(user_items)
    total_pages = (total + users_per_page - 1) // users_per_page  # Округление вверх
    
    # Вычисляем индексы для текущей страницы
    start_idx = (page - 1) * users_per_page
    end_idx = min(start_idx + users_per_page, total)
    
    # Получаем пользователей для текущей страницы
    page_users = user_items[start_idx:end_idx]
    
    return page_users, total, total_pages

# Форматирование текста и клавиатуры для страницы пользователей
def format_users_page(page=1):
    """Формирует текст и клавиатуру для отображения страницы пользователей"""
    page_users, total, total_pages = get_users_by_page(page)
    
    if not page_users:
        return None, None, 0, 0
    
    users_text_parts = []
    keyboard = []
    
    # Вычисляем глобальный номер пользователя (для отображения)
    global_start_num = (page - 1) * 10 + 1
    
    for idx, (uid, user_data) in enumerate(page_users):
        name = user_data.get("full_name", "Unknown")
        username = user_data.get("username", "")
        global_num = global_start_num + idx
        
        # Форматируем отображение с ником
        if username:
            users_text_parts.append(f"{global_num}. {name} (@{username})")
        else:
            users_text_parts.append(f"{global_num}. {name} (нет никнейма)")
        
        # Формируем текст кнопок
        # Первая кнопка: ник и иконка корзины
        if username:
            delete_text = f"@{username[:15]}{'...' if len(username) > 15 else ''} 🗑️"
        else:
            # Если нет ника, используем короткое имя
            short_name = name[:12] + ('...' if len(name) > 12 else '')
            delete_text = f"{short_name} 🗑️"
        
        # Вторая кнопка: просто текст без ника
        payment_text = "💰 Запрос оплаты"
        
        # Две кнопки в одном ряду: Удалить (с ником) и Запрос оплаты (без ника)
        keyboard.append([
            InlineKeyboardButton(
                text=delete_text, 
                callback_data=f"delete_user_{uid}"
            ),
            InlineKeyboardButton(
                text=payment_text, 
                callback_data=f"payment_request_{uid}"
            )
        ])
    
    users_text = "\n".join(users_text_parts)
    
    # Добавляем информацию о странице, если страниц больше одной
    if total_pages > 1:
        page_info = f"📄 Страница {page} из {total_pages}\n\n"
        users_text = page_info + users_text
    
    # Добавляем кнопку возврата
    keyboard.append([InlineKeyboardButton(text="🔙 Назад в админ панель", callback_data="back_to_admin")])
    
    # Добавляем кнопки навигации (пагинация) - в самом низу
    if total_pages > 1:
        nav_buttons = []
        # Показываем максимум 5 кнопок страниц
        max_buttons = 5
        start_page = max(1, page - 2)
        end_page = min(total_pages, start_page + max_buttons - 1)
        
        # Кнопка "Назад" если не на первой странице
        if page > 1:
            nav_buttons.append(InlineKeyboardButton(text="◀️", callback_data=f"users_page_{page - 1}"))
        
        # Кнопки номеров страниц
        for p in range(start_page, end_page + 1):
            if p == page:
                nav_buttons.append(InlineKeyboardButton(text=f"•{p}•", callback_data=f"users_page_current_{p}"))
            else:
                nav_buttons.append(InlineKeyboardButton(text=str(p), callback_data=f"users_page_{p}"))
        
        # Кнопка "Вперед" если не на последней странице
        if page < total_pages:
            nav_buttons.append(InlineKeyboardButton(text="▶️", callback_data=f"users_page_{page + 1}"))
        
        if nav_buttons:
            keyboard.append(nav_buttons)
    
    return users_text, InlineKeyboardMarkup(inline_keyboard=keyboard), total, total_pages

# Создание главного меню
def create_main_menu():
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="📊 Посчитать сумму", callback_data="calculate_sum"),
            InlineKeyboardButton(text="📅 Выводы по дням", callback_data="withdrawals_by_day")
        ],
        [
            InlineKeyboardButton(text="ℹ️ Информация", callback_data="info"),
            InlineKeyboardButton(text="💬 Поддержка", url="https://t.me/Prd_ars")
        ]
    ])
    return keyboard

# Создание меню админа
def create_admin_menu():
    # Подсчитываем количество непрочитанных уведомлений
    load_data()
    unread_count = len([n for n in PAYMENT_NOTIFICATIONS if not n.get("read", False)])
    notification_text = "💰 Оплаты"
    if unread_count > 0:
        notification_text = f"💰 Оплаты ({unread_count})"
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔑 Сгенерировать код доступа", callback_data="generate_code")],
        [
            InlineKeyboardButton(text="📊 Посчитать сумму", callback_data="calculate_sum"),
            InlineKeyboardButton(text="📅 Выводы по дням", callback_data="withdrawals_by_day")
        ],
        [
            InlineKeyboardButton(text="📋 Список пользователей", callback_data="list_users"),
            InlineKeyboardButton(text=notification_text, callback_data="admin_payment_notifications")
        ],
        [InlineKeyboardButton(text="👥 Выводы пользователей", callback_data="admin_user_withdrawals")]
    ])
    return keyboard

# Загрузка данных при старте
print("=" * 50)
print("🚀 Инициализация бота Bayzen...")
print("=" * 50)

# Загружаем конфигурацию
print("📋 Загрузка конфигурации...")
load_config()
print(f"📋 ADMIN_ID после загрузки: {ADMIN_ID}")

# Загружаем данные
print("📋 Загрузка данных...")
load_data()
print("✅ Инициализация завершена")
print("=" * 50)

# Инициализация бота
BOT_TOKEN = ""

# Сначала проверяем переменную окружения (приоритет для bothost.ru)
BOT_TOKEN = os.getenv("BOT_TOKEN", "")

# Если переменной окружения нет, используем config.json
if not BOT_TOKEN:
    if os.path.exists("config.json"):
        try:
            with open("config.json", "r") as f:
                config = json.load(f)
                BOT_TOKEN = config.get("bot_token", "")
        except Exception as e:
            print(f"Ошибка чтения токена: {e}")

# Инициализация бота (токен будет проверен в main())
if not BOT_TOKEN:
    print("⚠️ ВАЖНО: Сначала добавьте токен бота в переменную окружения BOT_TOKEN или в config.json!")
    # Используем заглушку для токена (будет проверено в main() перед запуском)
    BOT_TOKEN = ""

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

# Команда /start
@dp.message(Command("start"))
async def cmd_start(message: types.Message, state: FSMContext):
    user_id = str(message.from_user.id)
    
    await state.clear()
    
    # Проверка админа (ПЕРВЫЙ ПРИОРИТЕТ - админ не должен вводить код!)
    print(f"🚀 Команда /start от пользователя: {user_id}")
    
    # Перезагружаем конфиг перед проверкой
    load_config()
    
    # Проверяем администратора ПЕРВЫМ делом (как в Bayzen Learn)
    username = message.from_user.username
    is_user_admin = await is_admin(message.from_user.id, username)
    print(f"🔍 Результат проверки администратора: {is_user_admin}")
    
    if is_user_admin:
        print(f"✅ Показываем админ-меню для пользователя {user_id}")
        await message.answer(
            "👋 Добро пожаловать, Администратор!\n\n"
            "Выберите действие:",
            reply_markup=create_admin_menu()
        )
        return
    else:
        print(f"ℹ️ Пользователь {user_id} не является администратором, продолжаем проверку регистрации")
    
    # Проверка регистрации
    if await is_registered(message.from_user.id):
        # Проверка блокировки
        if await is_blocked(message.from_user.id):
            await message.answer(
                "🚫 <b>Ваш аккаунт заблокирован</b>\n\n"
                "Для разблокировки аккаунта необходимо подтвердить оплату "
                "недельного трафика согласно условиям, оговоренным в договоре.\n\n"
                "Пожалуйста, дождитесь запроса на подтверждение оплаты от администратора.",
                parse_mode="HTML"
            )
            return
        
        # Проверяем, есть ли сохраненное сообщение главного меню - если есть, пытаемся отредактировать его
        # чтобы избежать дублирования
        load_data()
        last_menu_msg_id = REGISTERED_USERS.get(user_id, {}).get("last_main_menu_message_id")
        
        if last_menu_msg_id:
            # Пытаемся отредактировать существующее сообщение
            try:
                await bot.edit_message_text(
                    chat_id=message.from_user.id,
                    message_id=last_menu_msg_id,
                    text="👋 Главное меню Bayzen Bot\n\n"
                         "Выберите действие:",
                    reply_markup=create_main_menu()
                )
                # Сохраняем обновленный ID
                REGISTERED_USERS[user_id]["last_main_menu_message_id"] = last_menu_msg_id
                save_data()
                return
            except Exception:
                # Если не удалось отредактировать (сообщение удалено), отправляем новое
                pass
        
        # Если нет сохраненного ID или редактирование не удалось, отправляем новое сообщение
        main_menu_msg = await message.answer(
            "👋 Главное меню Bayzen Bot\n\n"
            "Выберите действие:",
            reply_markup=create_main_menu()
        )
        # Сохраняем ID сообщения главного меню
        REGISTERED_USERS[user_id]["last_main_menu_message_id"] = main_menu_msg.message_id
        save_data()
        return
    
    # Первый вход - запрос кода
    sent_message = await message.answer(
        "🔐 Здравствуйте! Для использования бота Bayzen нужен код доступа.\n\n"
        "Введите код доступа, который вы получили от администратора:"
    )
    # Сохраняем ID сообщения с запросом кода для последующего удаления
    await state.update_data(code_request_message_id=sent_message.message_id)
    await state.set_state(RegistrationStates.waiting_for_code)

# Обработка ввода кода доступа
@dp.message(RegistrationStates.waiting_for_code)
async def process_code(message: types.Message, state: FSMContext):
    user_id = str(message.from_user.id)
    entered_code = message.text.strip().upper()
    
    # Проверка кода
    if entered_code in ACCESS_CODES:
        # Получаем данные состояния (ID сообщения с запросом кода)
        state_data = await state.get_data()
        code_request_msg_id = state_data.get("code_request_message_id")
        
        # Регистрируем пользователя
        REGISTERED_USERS[user_id] = {
            "username": message.from_user.username or "",
            "full_name": message.from_user.full_name or "Unknown",
            "registered_at": datetime.now().isoformat(),
            "access_code": entered_code
        }
        
        # Удаляем использованный код из активных (код теперь привязан к пользователю)
        del ACCESS_CODES[entered_code]
        save_data()
        
        # Удаляем старое сообщение с запросом кода
        try:
            if code_request_msg_id:
                await message.bot.delete_message(chat_id=message.chat.id, message_id=code_request_msg_id)
        except Exception:
            pass  # Игнорируем ошибки при удалении (сообщение уже может быть удалено)
        
        # Удаляем сообщение пользователя с кодом
        try:
            await message.delete()
        except Exception:
            pass  # Игнорируем ошибки при удалении
        
        main_menu_msg = await message.answer(
            "✅ Отлично! Вы успешно зарегистрированы.\n\n"
            "Теперь у вас есть доступ к функциям бота:",
            reply_markup=create_main_menu()
        )
        # Сохраняем ID сообщения главного меню
        REGISTERED_USERS[user_id]["last_main_menu_message_id"] = main_menu_msg.message_id
        save_data()
        await state.clear()
    else:
        await message.answer(
            "❌ Неверный код доступа. Попробуйте еще раз:"
        )

# Обработка callback "generate_code" - открытие меню генерации кода
@dp.callback_query(lambda c: c.data == "generate_code")
async def generate_code_menu(callback: types.CallbackQuery, state: FSMContext):
    if not await is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет прав администратора!", show_alert=True)
        return
    
    # Сохраняем ID исходного сообщения админ-меню для возврата
    admin_menu_msg_id = callback.message.message_id
    await state.update_data(admin_menu_message_id=admin_menu_msg_id)
    
    await callback.message.edit_text(
        "🔑 <b>Генерация кода доступа</b>\n\n"
        "Нажмите кнопку ниже, чтобы сгенерировать новый код доступа.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Сгенерировать", callback_data="generate_code_confirm")],
            [InlineKeyboardButton(text="🔙 На главную", callback_data="admin_back_to_main")]
        ]),
        parse_mode="HTML"
    )
    await callback.answer()

# Обработка callback "generate_code_confirm" - фактическая генерация кода
@dp.callback_query(lambda c: c.data == "generate_code_confirm")
async def generate_access_code(callback: types.CallbackQuery, state: FSMContext):
    if not await is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет прав администратора!", show_alert=True)
        return
    
    # Перезагружаем данные для проверки уникальности
    load_data()
    
    # Генерируем новый уникальный код (функция generate_code() уже проверяет уникальность)
    code = generate_code()
    
    # Дополнительная проверка уникальности на всякий случай
    max_attempts = 100
    attempts = 0
    while code in ACCESS_CODES and attempts < max_attempts:
        # Проверяем также у зарегистрированных пользователей
        is_used = False
        for user_data in REGISTERED_USERS.values():
            if user_data.get("access_code") == code:
                is_used = True
                break
        if is_used or code in ACCESS_CODES:
            code = generate_code()  # Генерируем новый
            attempts += 1
        else:
            break
    
    # Сохраняем новый код
    ACCESS_CODES[code] = {
        "created_at": datetime.now().isoformat(),
        "created_by": callback.from_user.id
    }
    save_data()
    
    safe_code = escape(code)
    await callback.message.edit_text(
        f"🔑 <b>Генерация кода доступа</b>\n\n"
        f"✅ <b>Новый код доступа сгенерирован и сохранен!</b>\n\n"
        f"🔑 <b>Код:</b> <code>{safe_code}</code>\n\n"
        f"Сообщите этот код пользователю для доступа к боту.\n\n"
        f"💡 При каждом нажатии на кнопку будет генерироваться новый уникальный код.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="Сгенерировать", callback_data="generate_code_confirm")],
            [InlineKeyboardButton(text="🔙 На главную", callback_data="admin_back_to_main")]
        ]),
        parse_mode="HTML"
    )
    await callback.answer("✅ Код сгенерирован!")

# Обработка callback "admin_back_to_main" - возврат в админ-меню
@dp.callback_query(lambda c: c.data == "admin_back_to_main")
async def admin_back_to_main(callback: types.CallbackQuery, state: FSMContext):
    if not await is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет прав администратора!", show_alert=True)
        return
    
    # Получаем сохраненный ID сообщения админ-меню
    state_data = await state.get_data()
    admin_menu_msg_id = state_data.get("admin_menu_message_id")
    
    # Пытаемся отредактировать исходное сообщение админ-меню
    if admin_menu_msg_id:
        try:
            await callback.bot.edit_message_text(
                chat_id=callback.from_user.id,
                message_id=admin_menu_msg_id,
                text="👋 Добро пожаловать, Администратор!\n\n"
                     "Выберите действие:",
                reply_markup=create_admin_menu()
            )
            # Удаляем текущее сообщение, если это не то же самое
            if callback.message.message_id != admin_menu_msg_id:
                try:
                    await callback.message.delete()
                except:
                    pass
        except Exception:
            # Если не удалось отредактировать, отправляем новое сообщение
            await callback.message.edit_text(
                "👋 Добро пожаловать, Администратор!\n\n"
                "Выберите действие:",
                reply_markup=create_admin_menu()
            )
    else:
        # Если нет сохраненного ID, редактируем текущее сообщение
        try:
            await callback.message.edit_text(
                "👋 Добро пожаловать, Администратор!\n\n"
                "Выберите действие:",
                reply_markup=create_admin_menu()
            )
        except Exception:
            await callback.message.answer(
                "👋 Добро пожаловать, Администратор!\n\n"
                "Выберите действие:",
                reply_markup=create_admin_menu()
            )
    
    await callback.answer()

# Обработка callback "list_users" - показать список пользователей
@dp.callback_query(lambda c: c.data == "list_users")
async def show_users_list(callback: types.CallbackQuery, state: FSMContext):
    if not await is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет прав администратора!", show_alert=True)
        return
    
    # Перезагружаем данные для актуальности
    load_data()
    
    if not REGISTERED_USERS:
        await callback.message.edit_text(
            "📝 Нет зарегистрированных пользователей.",
            reply_markup=create_admin_menu()
        )
    else:
        # Получаем сохраненную страницу из state, если есть
        state_data = await state.get_data()
        saved_page = state_data.get("admin_users_page", 1)
        
        # Показываем сохраненную страницу или первую
        users_text, keyboard, total, total_pages = format_users_page(page=saved_page)
        
        # Если сохраненная страница больше общего количества, используем страницу 1
        if saved_page > total_pages:
            users_text, keyboard, total, total_pages = format_users_page(page=1)
            saved_page = 1
        
        if users_text:
            await callback.message.edit_text(
                f"📋 <b>Список пользователей</b>\n\n"
                f"{users_text}\n\n"
                f"📊 Всего пользователей: {total}\n\n"
                f"Выберите пользователя для удаления:",
                reply_markup=keyboard,
                parse_mode="HTML"
            )
            # Сохраняем текущую страницу
            await state.update_data(admin_users_page=saved_page)
        else:
            await callback.message.edit_text(
                "📝 Нет зарегистрированных пользователей.",
                reply_markup=create_admin_menu()
            )
    await callback.answer()

# Обработка навигации по страницам пользователей
@dp.callback_query(lambda c: c.data and (c.data.startswith("users_page_") or c.data.startswith("users_page_current_")))
async def users_page_navigation(callback: types.CallbackQuery, state: FSMContext):
    if not await is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет прав администратора!", show_alert=True)
        return
    
    try:
        # Перезагружаем данные для актуальности
        load_data()
        
        if callback.data.startswith("users_page_current_"):
            page = int(callback.data.split("_")[-1])
            await callback.answer(f"📍 Вы уже находитесь на странице {page}", show_alert=True)
            return
        
        # Извлекаем номер страницы
        page = int(callback.data.split("_")[-1])
        
        # Сохраняем текущую страницу в state
        await state.update_data(admin_users_page=page)
        
        users_text, keyboard, total, total_pages = format_users_page(page=page)
        
        if users_text:
            try:
                await callback.message.edit_text(
                    f"📋 <b>Список пользователей</b>\n\n"
                    f"{users_text}\n\n"
                    f"📊 Всего пользователей: {total}\n\n"
                    f"Выберите пользователя для удаления:",
                    reply_markup=keyboard,
                    parse_mode="HTML"
                )
            except Exception as edit_error:
                # Обрабатываем ошибку "message is not modified"
                error_str = str(edit_error).lower()
                if "message is not modified" not in error_str and "bad request" not in error_str:
                    # Если другая ошибка, пробуем отправить новое сообщение
                    try:
                        await callback.message.answer(
                            f"📋 <b>Список пользователей</b>\n\n"
                            f"{users_text}\n\n"
                            f"📊 Всего пользователей: {total}\n\n"
                            f"Выберите пользователя для удаления:",
                            reply_markup=keyboard,
                            parse_mode="HTML"
                        )
                    except:
                        pass
            
            await callback.answer()
        else:
            await callback.answer("❌ Пользователи не найдены", show_alert=True)
    except Exception as e:
        await callback.answer(f"❌ Ошибка: {str(e)}", show_alert=True)

# Обработка callback "main_menu" - переход в главное меню
@dp.callback_query(lambda c: c.data == "main_menu")
async def go_to_main_menu(callback: types.CallbackQuery, state: FSMContext):
    # Проверка регистрации для не-админов
    if not await is_admin(callback.from_user.id) and not await is_registered(callback.from_user.id):
        await send_code_request(callback, state)
        return
    
    # Проверка разблокировки (показываем alert и переходим в главное меню)
    if not await is_admin(callback.from_user.id):
        if await check_and_handle_unblock(callback, state):
            return
    
    if await is_admin(callback.from_user.id):
        await callback.message.edit_text(
            "👋 Добро пожаловать, Администратор!\n\n"
            "Выберите действие:",
            reply_markup=create_admin_menu()
        )
    else:
        main_menu_msg = await callback.message.edit_text(
            "👋 Главное меню Bayzen Bot\n\n"
            "Выберите действие:",
            reply_markup=create_main_menu()
        )
        # Сохраняем ID сообщения главного меню
        user_id_str = str(callback.from_user.id)
        load_data()
        if user_id_str in REGISTERED_USERS:
            REGISTERED_USERS[user_id_str]["last_main_menu_message_id"] = callback.message.message_id
            save_data()
    await callback.answer()

# Обработка callback "calculate_sum" - посчитать сумму
@dp.callback_query(lambda c: c.data == "calculate_sum")
async def calculate_sum_menu(callback: types.CallbackQuery, state: FSMContext):
    # Проверка регистрации
    if not await is_admin(callback.from_user.id) and not await is_registered(callback.from_user.id):
        await send_code_request(callback, state)
        return
    
    # Проверка разблокировки (показываем alert и переходим в главное меню)
    if not await is_admin(callback.from_user.id):
        if await check_and_handle_unblock(callback, state):
            return
    
    # Проверка блокировки (только для обычных пользователей, не админов)
    if not await is_admin(callback.from_user.id):
        if await is_blocked(callback.from_user.id):
            await callback.answer("🚫 Ваш аккаунт заблокирован. Подтвердите оплату для разблокировки.", show_alert=True)
            return
    
    # Сохраняем ID исходного сообщения меню для возврата
    main_menu_msg_id = callback.message.message_id
    await state.update_data(main_menu_message_id=main_menu_msg_id)
    
    # Проверяем, есть ли сохраненные расчеты
    calculations = get_user_calculations(callback.from_user.id)
    
    if calculations:
        # Показываем страницу 1 (последний расчет)
        page_text, keyboard, total = format_calculation_page(callback.from_user.id, page=1)
        
        await callback.message.edit_text(
            page_text,
            reply_markup=keyboard,
            parse_mode="HTML"
        )
    else:
        # Если истории нет, начинаем новый расчет
        await state.clear()
        await state.set_state(CalculatorStates.waiting_for_amount_som)
        await callback.message.edit_text(
            "💼 Посчитать сумму\n\n"
            "Введите общую сумму в <b>сомах</b>:\n\n"
            "<i>Например: 57250</i>",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔙 Назад в меню", callback_data="back_to_main")]
            ]),
            parse_mode="HTML"
        )
        await state.update_data(
            calc_message_id=callback.message.message_id,
            main_menu_message_id=main_menu_msg_id
        )
    
    await callback.answer()

# Обработка callback "withdrawals_by_day" - выводы по дням
@dp.callback_query(lambda c: c.data == "withdrawals_by_day")
async def withdrawals_menu(callback: types.CallbackQuery, state: FSMContext):
    # Проверка регистрации
    if not await is_admin(callback.from_user.id) and not await is_registered(callback.from_user.id):
        await send_code_request(callback, state)
        return
    
    # Проверка разблокировки (показываем alert и переходим в главное меню)
    if not await is_admin(callback.from_user.id):
        if await check_and_handle_unblock(callback, state):
            return
    
    # Проверка блокировки (только для обычных пользователей, не админов)
    if not await is_admin(callback.from_user.id):
        if await is_blocked(callback.from_user.id):
            await callback.answer("🚫 Ваш аккаунт заблокирован. Подтвердите оплату для разблокировки.", show_alert=True)
            return
    
    # Создаем или обновляем объявления о выплатах
    announcements = create_or_update_withdrawals_announcements(callback.from_user.id)
    
    # Сохраняем ID исходного сообщения главного меню и отмечаем, что мы в разделе выводов
    main_menu_msg_id = callback.message.message_id
    await state.update_data(
        main_menu_message_id=main_menu_msg_id,
        in_withdrawals_section=True  # Флаг, что мы в разделе выводов
    )
    
    if not announcements:
        # Если нет расчетов, показываем сообщение с правилами и информацией
        rules_text = format_payout_rules()
        no_calculations_text = rules_text + "\n\nℹ️ У вас пока нет сохраненных расчетов."
        
        # Редактируем исходное сообщение главного меню
        await callback.message.edit_text(
            no_calculations_text,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔙 На главный меню", callback_data="back_to_main")]
            ]),
            parse_mode="HTML"
        )
        await state.update_data(
            withdrawal_announcement_message_id=callback.message.message_id,
            last_withdrawal_page=1
        )
    else:
        # Проверяем, была ли сохранена последняя просмотренная страница
        state_data = await state.get_data()
        last_page = state_data.get("last_withdrawal_page", 1)
        
        # Проверяем, что страница существует
        if last_page < 1:
            last_page = 1
        
        # Отправляем расчеты, редактируя исходное сообщение главного меню
        page_text, keyboard, total = format_withdrawal_announcement_page(callback.from_user.id, page=last_page, include_rules=True)
        
        # Если сохраненная страница больше общего количества, используем страницу 1
        if last_page > total:
            page_text, keyboard, total = format_withdrawal_announcement_page(callback.from_user.id, page=1, include_rules=True)
            last_page = 1
        
        await state.update_data(last_withdrawal_page=last_page)
        
        # Редактируем исходное сообщение главного меню в объявление
        await callback.message.edit_text(
            page_text,
            reply_markup=keyboard,
            parse_mode="HTML"
        )
        await state.update_data(withdrawal_announcement_message_id=callback.message.message_id)
    
    await callback.answer()

# Обработка callback "info" - информация о боте
@dp.callback_query(lambda c: c.data == "info")
async def show_info(callback: types.CallbackQuery, state: FSMContext):
    # Проверка регистрации
    if not await is_admin(callback.from_user.id) and not await is_registered(callback.from_user.id):
        await send_code_request(callback, state)
        return
    
    # Проверка разблокировки (показываем alert и переходим в главное меню)
    if not await is_admin(callback.from_user.id):
        if await check_and_handle_unblock(callback, state):
            return
    
    # Проверка блокировки (только для обычных пользователей, не админов)
    if not await is_admin(callback.from_user.id):
        if await is_blocked(callback.from_user.id):
            await callback.answer("🚫 Ваш аккаунт заблокирован. Подтвердите оплату для разблокировки.", show_alert=True)
            return
    admin_text = "\n👤 Вы являетесь администратором бота." if await is_admin(callback.from_user.id) else ""
    await callback.message.edit_text(
        f"ℹ️ Информация о боте\n\n"
        f"<b>Bayzen Bot</b> - ваш персональный помощник\n\n"
        f"Функции:\n"
        f"📊 Посчитать сумму\n"
        f"📅 Выводы по дням\n"
        f"ℹ️ Информация\n\n"
        f"{admin_text}",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_main")]
        ]),
        parse_mode="HTML"
    )
    await callback.answer()

# Проверка и обработка флага разблокировки (показывает alert и переходит в главное меню)
async def check_and_handle_unblock(callback: types.CallbackQuery, state: FSMContext):
    """Проверяет флаг разблокировки и показывает alert, возвращает True если пользователь был разблокирован"""
    load_data()
    user_id = str(callback.from_user.id)
    
    if user_id in REGISTERED_USERS and REGISTERED_USERS[user_id].get("just_unblocked", False):
        # Удаляем флаг
        REGISTERED_USERS[user_id]["just_unblocked"] = False
        save_data()
        
        # Показываем alert
        await callback.answer(
            "✅ Ваш аккаунт был разблокирован администратором. Теперь вы снова можете использовать все функции бота.",
            show_alert=True
        )
        
        # Редактируем текущее сообщение, а не отправляем новое
        # Это предотвращает дублирование
        if await is_admin(callback.from_user.id):
            try:
                await callback.message.edit_text(
                    "👋 Добро пожаловать, Администратор!\n\n"
                    "Выберите действие:",
                    reply_markup=create_admin_menu()
                )
            except:
                # Если не удалось отредактировать, не делаем ничего - избегаем дубликата
                pass
        else:
            try:
                await callback.message.edit_text(
                    "👋 Главное меню Bayzen Bot\n\n"
                    "Выберите действие:",
                    reply_markup=create_main_menu()
                )
                # Сохраняем ID сообщения главного меню
                REGISTERED_USERS[user_id]["last_main_menu_message_id"] = callback.message.message_id
                save_data()
            except:
                # Если не удалось отредактировать, не делаем ничего - избегаем дубликата
                pass
        return True
    return False

# Обработка callback "back_to_main" - возврат в главное меню
@dp.callback_query(lambda c: c.data == "back_to_main")
async def back_to_main(callback: types.CallbackQuery, state: FSMContext):
    # Проверка регистрации для не-админов
    if not await is_admin(callback.from_user.id) and not await is_registered(callback.from_user.id):
        await send_code_request(callback, state)
        return
    
    # Проверка разблокировки (показываем alert и переходим в главное меню)
    if not await is_admin(callback.from_user.id):
        if await check_and_handle_unblock(callback, state):
            return
    
    # Проверка блокировки (только для обычных пользователей, не админов)
    if not await is_admin(callback.from_user.id):
        if await is_blocked(callback.from_user.id):
            await callback.answer("🚫 Ваш аккаунт заблокирован. Подтвердите оплату для разблокировки.", show_alert=True)
            # Показываем сообщение о блокировке
            try:
                await callback.message.answer(
                    "🚫 <b>Ваш аккаунт заблокирован</b>\n\n"
                    "Для разблокировки аккаунта необходимо подтвердить оплату "
                    "недельного трафика согласно условиям, оговоренным в договоре.\n\n"
                    "Пожалуйста, дождитесь запроса на подтверждение оплаты от администратора.",
                    parse_mode="HTML"
                )
            except:
                pass
            return
    
    # Получаем сохраненные данные
    state_data = await state.get_data()
    in_withdrawals = state_data.get("in_withdrawals_section", False)
    main_menu_message_id = state_data.get("main_menu_message_id")
    announcement_message_id = state_data.get("withdrawal_announcement_message_id")
    rules_message_id = state_data.get("rules_message_id")
    
    # Проверяем флаг для показа alert об успешном сохранении перед переходом на главное меню
    show_alert = state_data.get("show_success_alert", False)
    if show_alert:
        await state.update_data(show_success_alert=False)  # Сбрасываем флаг
    
    # Сохраняем текущую страницу, если мы на странице объявления о выплате
    message_text = callback.message.text or ""
    if "Ваша выплата состоится" in message_text:
        try:
            # Пытаемся извлечь номер страницы из текста
            import re
            match = re.search(r'📄 Страница (\d+)', message_text)
            if match:
                current_page = int(match.group(1))
                await state.update_data(last_withdrawal_page=current_page)
            else:
                # Если нет информации о странице, значит это страница 1
                await state.update_data(last_withdrawal_page=1)
        except:
            pass
    
    # Удаляем все промежуточные сообщения (подтверждения, формы ввода и т.д.)
    # Удаляем сообщение с объявлением, если оно есть
    if announcement_message_id and callback.message.message_id != announcement_message_id:
        try:
            await callback.bot.delete_message(
                chat_id=callback.from_user.id,
                message_id=announcement_message_id
            )
        except Exception:
            # Игнорируем ошибки удаления (сообщение могло быть уже удалено)
            pass
    
    # Удаляем текущее сообщение, если это не главное меню (которое мы сейчас восстановим)
    if main_menu_message_id and callback.message.message_id != main_menu_message_id:
        try:
            await callback.message.delete()
        except Exception:
            # Игнорируем ошибки удаления (сообщение могло быть уже удалено)
            pass
    
    # Редактируем исходное сообщение главного меню обратно в главное меню
    # Это сообщение могло быть с правилами выплаты, поэтому редактируем его в главное меню
    # Сохраняем ID сообщения главного меню для последующего использования при разблокировке
    if main_menu_message_id:
        try:
            if await is_admin(callback.from_user.id):
                await callback.bot.edit_message_text(
                    chat_id=callback.from_user.id,
                    message_id=main_menu_message_id,
                    text="👋 Добро пожаловать, Администратор!\n\n"
                         "Выберите действие:",
                    reply_markup=create_admin_menu()
                )
            else:
                await callback.bot.edit_message_text(
                    chat_id=callback.from_user.id,
                    message_id=main_menu_message_id,
                    text="👋 Главное меню Bayzen Bot\n\n"
                         "Выберите действие:",
                    reply_markup=create_main_menu()
                )
                # Сохраняем ID сообщения главного меню
                user_id_str = str(callback.from_user.id)
                load_data()
                if user_id_str in REGISTERED_USERS:
                    REGISTERED_USERS[user_id_str]["last_main_menu_message_id"] = main_menu_message_id
                    save_data()
        except Exception:
            # Если не получилось отредактировать, отправляем новое сообщение
            if await is_admin(callback.from_user.id):
                await callback.message.answer(
                    "👋 Добро пожаловать, Администратор!\n\n"
                    "Выберите действие:",
                    reply_markup=create_admin_menu()
                )
            else:
                await callback.message.answer(
                    "👋 Главное меню Bayzen Bot\n\n"
                    "Выберите действие:",
                    reply_markup=create_main_menu()
                )
    else:
        # Если нет сохраненного ID, редактируем текущее сообщение или отправляем новое
        try:
            if await is_admin(callback.from_user.id):
                await callback.message.edit_text(
                    "👋 Добро пожаловать, Администратор!\n\n"
                    "Выберите действие:",
                    reply_markup=create_admin_menu()
                )
            else:
                await callback.message.edit_text(
                    "👋 Главное меню Bayzen Bot\n\n"
                    "Выберите действие:",
                    reply_markup=create_main_menu()
                )
        except Exception:
            # Если не получилось отредактировать, отправляем новое сообщение
            if await is_admin(callback.from_user.id):
                await callback.message.answer(
                    "👋 Добро пожаловать, Администратор!\n\n"
                    "Выберите действие:",
                    reply_markup=create_admin_menu()
                )
            else:
                await callback.message.answer(
                    "👋 Главное меню Bayzen Bot\n\n"
                    "Выберите действие:",
                    reply_markup=create_main_menu()
                )
    
    # Очищаем флаг раздела выводов
    await state.update_data(in_withdrawals_section=False)
    
    # Показываем alert об успешном сохранении, если был установлен флаг
    if show_alert:
        await callback.answer("✅ Количество выводов успешно изменено!", show_alert=True)
    else:
        await callback.answer()

# Обработка callback "back_to_admin" - возврат в админ панель
@dp.callback_query(lambda c: c.data == "back_to_admin")
async def back_to_admin(callback: types.CallbackQuery):
    if not await is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет прав администратора!", show_alert=True)
        return
    
    await callback.message.edit_text(
        "👋 Добро пожаловать, Администратор!\n\n"
        "Выберите действие:",
        reply_markup=create_admin_menu()
    )
    await callback.answer()

# Форматирование страницы уведомлений о платежах
def format_payment_notifications_page(page=1, notifications_per_page=10):
    """Формирует текст и клавиатуру для отображения страницы уведомлений"""
    load_data()
    
    # Фильтруем непрочитанные уведомления (или показываем все)
    unread_notifications = [n for n in PAYMENT_NOTIFICATIONS if not n.get("read", False)]
    
    if not unread_notifications:
        return None, None, 0, 0
    
    total = len(unread_notifications)
    total_pages = (total + notifications_per_page - 1) // notifications_per_page
    
    # Вычисляем индексы для текущей страницы
    start_idx = (page - 1) * notifications_per_page
    end_idx = min(start_idx + notifications_per_page, total)
    
    # Получаем уведомления для текущей страницы
    page_notifications = unread_notifications[start_idx:end_idx]
    
    text_parts = []
    keyboard = []
    
    for idx, notif in enumerate(page_notifications, 1):
        user_name = notif.get("user_name", "Unknown")
        username = notif.get("username", "")
        confirmed_at = notif.get("confirmed_at", "")
        notification_id = notif.get("notification_id", 0)
        
        # Парсим время подтверждения
        try:
            dt = datetime.fromisoformat(confirmed_at)
            time_str = dt.strftime("%d.%m.%Y %H:%M")
        except:
            time_str = confirmed_at
        
        username_display = f" (@{username})" if username else " (нет никнейма)"
        global_num = start_idx + idx
        
        text_parts.append(
            f"{global_num}. <b>{user_name}</b>{username_display}\n"
            f"   📅 {time_str}"
        )
        
        # Формируем текст для кнопки "Разблокировать" с галочкой и ником
        if username:
            unblock_text = f"✅ @{username}"
        else:
            # Если нет ника, используем короткое имя
            short_name = user_name[:8] + ('...' if len(user_name) > 8 else '')
            unblock_text = f"✅ {short_name}"
        
        keyboard.append([
            InlineKeyboardButton(
                text=unblock_text,
                callback_data=f"admin_unblock_from_notif_{notification_id}|{notif.get('user_id', '')}"
            ),
            InlineKeyboardButton(
                text="❌ Отменить",
                callback_data=f"admin_cancel_payment_{notification_id}|{notif.get('user_id', '')}"
            )
        ])
    
    notifications_text = "\n\n".join(text_parts)
    
    # Добавляем информацию о странице
    if total_pages > 1:
        page_info = f"📄 Страница {page} из {total_pages}\n\n"
        notifications_text = page_info + notifications_text
    
    keyboard.append([InlineKeyboardButton(text="🔙 Назад в админ панель", callback_data="back_to_admin")])
    
    # Кнопки навигации
    if total_pages > 1:
        nav_buttons = []
        max_buttons = 5
        start_page = max(1, page - 2)
        end_page = min(total_pages, start_page + max_buttons - 1)
        
        if page > 1:
            nav_buttons.append(InlineKeyboardButton(text="◀️", callback_data=f"notif_page_{page - 1}"))
        
        for p in range(start_page, end_page + 1):
            if p == page:
                nav_buttons.append(InlineKeyboardButton(text=f"•{p}•", callback_data=f"notif_page_current_{p}"))
            else:
                nav_buttons.append(InlineKeyboardButton(text=str(p), callback_data=f"notif_page_{p}"))
        
        if page < total_pages:
            nav_buttons.append(InlineKeyboardButton(text="▶️", callback_data=f"notif_page_{page + 1}"))
        
        if nav_buttons:
            keyboard.append(nav_buttons)
    
    return notifications_text, InlineKeyboardMarkup(inline_keyboard=keyboard), total, total_pages

# Обработка callback "admin_payment_notifications" - список уведомлений о платежах
@dp.callback_query(lambda c: c.data == "admin_payment_notifications")
async def admin_payment_notifications(callback: types.CallbackQuery, state: FSMContext):
    if not await is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет прав администратора!", show_alert=True)
        return
    
    load_data()
    
    # Сохраняем ID сообщения для возврата
    await state.update_data(admin_notifications_message_id=callback.message.message_id)
    
    # Получаем уведомления
    notifications_text, keyboard, total, total_pages = format_payment_notifications_page(page=1)
    
    # Показываем alert если есть новые уведомления
    if total > 0:
        await callback.answer(
            f"💰 У вас {total} нов{'ое' if total == 1 else 'ых'} уведомлени{'е' if total == 1 else 'й'} о платежах!",
            show_alert=True
        )
    
    if notifications_text:
        await callback.message.edit_text(
            f"💰 <b>Уведомления о платежах</b>\n\n"
            f"{notifications_text}\n\n"
            f"📊 Всего непрочитанных: {total}",
            reply_markup=keyboard,
            parse_mode="HTML"
        )
    else:
        await callback.message.edit_text(
            "💰 <b>Уведомления о платежах</b>\n\n"
            "✅ Нет непрочитанных уведомлений.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔙 Назад в админ панель", callback_data="back_to_admin")]
            ]),
            parse_mode="HTML"
        )
        await callback.answer()

# Обработка навигации по страницам уведомлений
@dp.callback_query(lambda c: c.data and (c.data.startswith("notif_page_") or c.data.startswith("notif_page_current_")))
async def payment_notifications_page_navigation(callback: types.CallbackQuery):
    if not await is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет прав администратора!", show_alert=True)
        return
    
    try:
        load_data()
        
        if callback.data.startswith("notif_page_current_"):
            page = int(callback.data.split("_")[-1])
            await callback.answer(f"📍 Вы уже находитесь на странице {page}", show_alert=True)
            return
        
        page = int(callback.data.split("_")[-1])
        
        notifications_text, keyboard, total, total_pages = format_payment_notifications_page(page=page)
        
        if notifications_text:
            try:
                await callback.message.edit_text(
                    f"💰 <b>Уведомления о платежах</b>\n\n"
                    f"{notifications_text}\n\n"
                    f"📊 Всего непрочитанных: {total}",
                    reply_markup=keyboard,
                    parse_mode="HTML"
                )
            except Exception as edit_error:
                error_str = str(edit_error).lower()
                if "message is not modified" not in error_str and "bad request" not in error_str:
                    try:
                        await callback.message.answer(
                            f"💰 <b>Уведомления о платежах</b>\n\n"
                            f"{notifications_text}\n\n"
                            f"📊 Всего непрочитанных: {total}",
                            reply_markup=keyboard,
                            parse_mode="HTML"
                        )
                    except:
                        pass
            
            await callback.answer()
        else:
            await callback.answer("❌ Уведомления не найдены", show_alert=True)
    except Exception as e:
        await callback.answer(f"❌ Ошибка: {str(e)}", show_alert=True)

# Функция для поиска пользователя по нику
def find_user_by_username(username_input):
    """Находит пользователя по нику (без @)"""
    load_data()
    if not username_input:
        return None, None
    
    username_input = username_input.strip().lstrip('@').lower()
    
    if not username_input:
        return None, None
    
    for user_id, user_data in REGISTERED_USERS.items():
        user_username = user_data.get("username", "")
        if not user_username:
            continue
        user_username = user_username.strip().lstrip('@').lower()
        if user_username == username_input:
            return user_id, user_data
    return None, None

# Функция для получения всех пользователей с количеством выводов
def get_all_users_with_withdrawals_count():
    """Возвращает список всех пользователей с общим количеством их выводов"""
    load_data()
    users_list = []
    seen_user_ids = set()  # Для предотвращения дубликатов
    
    for user_id, user_data in REGISTERED_USERS.items():
        user_id_str = str(user_id)
        # Проверяем, что пользователь еще не был добавлен
        if user_id_str in seen_user_ids:
            continue
        seen_user_ids.add(user_id_str)
        
        # Используем админские выводы (не удаляются когда пользователь удаляет)
        admin_calcs = ADMIN_CALCULATIONS.get(user_id_str, [])
        total_count = len(admin_calcs)
        
        users_list.append({
            "user_id": user_id_str,
            "username": user_data.get("username", ""),
            "full_name": user_data.get("full_name", "Unknown"),
            "withdrawals_count": total_count
        })
    
    # Сортируем по количеству выводов (от большего к меньшему)
    users_list.sort(key=lambda x: x["withdrawals_count"], reverse=True)
    return users_list

# Форматирование списка пользователей с выводами для админа
def format_users_withdrawals_list():
    """Формирует текст и клавиатуру для отображения списка пользователей с выводами"""
    users_list = get_all_users_with_withdrawals_count()
    
    if not users_list:
        return None, None
    
    text_parts = []
    keyboard = []
    seen_user_ids = set()  # Для предотвращения дубликатов пользователей
    seen_callbacks = set()  # Для предотвращения дубликатов callback_data
    
    # Добавляем кнопки для каждого пользователя (только один раз)
    for idx, user_info in enumerate(users_list, 1):
        user_id = str(user_info["user_id"])
        
        # Проверяем, что пользователь еще не был добавлен
        if user_id in seen_user_ids:
            continue
        seen_user_ids.add(user_id)
        
        username = user_info["username"]
        full_name = user_info["full_name"]
        count = user_info["withdrawals_count"]
        
        username_display = f" (@{username})" if username else " (нет никнейма)"
        text_parts.append(f"{len(seen_user_ids)}. <b>{full_name}</b>{username_display}\n   📊 Выводов: {count}")
        
        # Проверяем уникальность callback_data
        details_callback = f"admin_withdrawals_details_{user_id}"
        delete_callback = f"admin_withdrawals_delete_{user_id}"
        
        if details_callback not in seen_callbacks and delete_callback not in seen_callbacks:
            seen_callbacks.add(details_callback)
            seen_callbacks.add(delete_callback)
            
            # Добавляем кнопки только один раз для каждого пользователя
            keyboard.append([
                InlineKeyboardButton(
                    text="ℹ️ Узнать подробнее",
                    callback_data=details_callback
                ),
                InlineKeyboardButton(
                    text="🗑️ Удалить выводы",
                    callback_data=delete_callback
                )
            ])
    
    text = "\n\n".join(text_parts)
    
    # Добавляем кнопку "Назад" только один раз в конце (после всех пользователей)
    if "back_to_admin" not in seen_callbacks:
        keyboard.append([InlineKeyboardButton(text="🔙 Назад в админ панель", callback_data="back_to_admin")])
    
    # Создаем клавиатуру
    return text, InlineKeyboardMarkup(inline_keyboard=keyboard)

# Форматирование детального отчета по пользователю
def format_user_withdrawals_details(user_id):
    """Формирует детальный отчет по выводам пользователя с группировкой по дням"""
    load_data()
    user_id_str = str(user_id)
    
    admin_calcs = ADMIN_CALCULATIONS.get(user_id_str, [])
    
    if not admin_calcs:
        return None, None
    
    # Группируем по датам
    by_date = {}
    for calc in admin_calcs:
        date_str = calc.get("date", "Без даты")
        if date_str not in by_date:
            by_date[date_str] = []
        by_date[date_str].append(calc)
    
    # Сортируем даты
    sorted_dates = sorted(by_date.keys(), key=lambda x: parse_date(x) or datetime.min, reverse=True)
    
    text_parts = []
    for date_str in sorted_dates:
        calcs_for_date = by_date[date_str]
        text_parts.append(f"📅 <b>{date_str}</b> - {len(calcs_for_date)} записей")
        
        for calc in calcs_for_date:
            calc_text = strip_html(calc.get("text", ""))
            # Обрезаем длинный текст
            if len(calc_text) > 200:
                calc_text = calc_text[:200] + "..."
            text_parts.append(f"   • {calc_text}")
    
    user_info = REGISTERED_USERS.get(user_id_str, {})
    username = user_info.get("username", "")
    full_name = user_info.get("full_name", "Unknown")
    username_display = f" (@{username})" if username else " (нет никнейма)"
    
    text = f"📊 <b>Детальный отчет по выводам</b>\n\n"
    text += f"👤 <b>Пользователь:</b> {full_name}{username_display}\n\n"
    text += "\n".join(text_parts)
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="📝 Удалить выбранный текст", callback_data=f"admin_delete_selected_text_{user_id_str}"),
            InlineKeyboardButton(text="🗑️ Удалить весь текст", callback_data=f"admin_delete_all_text_{user_id_str}")
        ],
        [InlineKeyboardButton(text="⬅️ Свернуть", callback_data="admin_user_withdrawals")]
    ])
    
    return text, keyboard

# Обработка callback "admin_user_withdrawals" - выводы пользователей
@dp.callback_query(lambda c: c.data == "admin_user_withdrawals")
async def admin_user_withdrawals(callback: types.CallbackQuery, state: FSMContext):
    if not await is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет прав администратора!", show_alert=True)
        return
    
    # Отвечаем на callback, чтобы убрать индикатор загрузки
    await callback.answer()
    
    load_data()
    users_text, keyboard = format_users_withdrawals_list()
    
    # Всегда редактируем существующее сообщение (кнопка "Свернуть" возвращает по памяти)
    if users_text and keyboard:
        try:
            # Редактируем текст и клавиатуру одновременно
            await callback.message.edit_text(
                f"👥 <b>Выводы пользователей</b>\n\n"
                f"{users_text}",
                reply_markup=keyboard,
                parse_mode="HTML"
            )
            # Сохраняем ID сообщения для возврата по памяти
            await state.update_data(admin_withdrawals_list_message_id=callback.message.message_id)
        except Exception:
            # Если не удалось отредактировать (например, сообщение из другого чата), создаем новое
            try:
                new_msg = await callback.message.answer(
                    f"👥 <b>Выводы пользователей</b>\n\n"
                    f"{users_text}",
                    reply_markup=keyboard,
                    parse_mode="HTML"
                )
                await state.update_data(admin_withdrawals_list_message_id=new_msg.message_id)
            except:
                pass
    else:
        try:
            await callback.message.edit_text(
                "👥 <b>Выводы пользователей</b>\n\n"
                "📝 Нет записей о выводах пользователей.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="🔙 Назад в админ панель", callback_data="back_to_admin")]
                ]),
                parse_mode="HTML"
            )
            await state.update_data(admin_withdrawals_list_message_id=callback.message.message_id)
        except:
            try:
                new_msg = await callback.message.answer(
                    "👥 <b>Выводы пользователей</b>\n\n"
                    "📝 Нет записей о выводах пользователей.",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="🔙 Назад в админ панель", callback_data="back_to_admin")]
                    ]),
                    parse_mode="HTML"
                )
                await state.update_data(admin_withdrawals_list_message_id=new_msg.message_id)
            except:
                pass
    
    await callback.answer()

# Обработка callback "admin_withdrawals_details_*" - запрос ника для детального просмотра
@dp.callback_query(lambda c: c.data and c.data.startswith("admin_withdrawals_details_"))
async def admin_withdrawals_details_request(callback: types.CallbackQuery, state: FSMContext):
    if not await is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет прав администратора!", show_alert=True)
        return
    
    user_id = callback.data.replace("admin_withdrawals_details_", "")
    # Сохраняем ID сообщения запроса для последующего редактирования
    request_msg = await callback.message.edit_text(
        "📊 <b>Узнать подробнее</b>\n\n"
        "Введите ник пользователя (без @):",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ Свернуть", callback_data="admin_user_withdrawals")]
        ]),
        parse_mode="HTML"
    )
    
    await state.update_data(
        admin_details_user_id=user_id,
        admin_withdrawals_list_message_id=callback.message.message_id,
        prev_bot_message_id=callback.message.message_id  # Сохраняем для редактирования
    )
    await state.set_state(AdminWithdrawalsStates.waiting_for_username_details)
    await callback.answer()

# Обработка callback "admin_withdrawals_delete_*" - запрос ника для удаления выводов
@dp.callback_query(lambda c: c.data and c.data.startswith("admin_withdrawals_delete_"))
async def admin_withdrawals_delete_request(callback: types.CallbackQuery, state: FSMContext):
    if not await is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет прав администратора!", show_alert=True)
        return
    
    user_id = callback.data.replace("admin_withdrawals_delete_", "")
    
    await callback.message.edit_text(
        "🗑️ <b>Удалить выводы</b>\n\n"
        "Введите ник пользователя (без @):",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ Свернуть", callback_data="admin_user_withdrawals")]
        ]),
        parse_mode="HTML"
    )
    
    await state.update_data(
        admin_delete_user_id=user_id,
        admin_withdrawals_list_message_id=callback.message.message_id,
        prev_bot_message_id=callback.message.message_id  # Сохраняем для редактирования
    )
    await state.set_state(AdminWithdrawalsStates.waiting_for_username_delete)
    await callback.answer()

# Обработка ввода ника для детального просмотра
@dp.message(AdminWithdrawalsStates.waiting_for_username_details)
async def process_username_details(message: types.Message, state: FSMContext):
    if not await is_admin(message.from_user.id):
        await message.answer("❌ У вас нет прав администратора!")
        await state.clear()
        return
    
    username_input = message.text.strip()
    state_data = await state.get_data()
    saved_user_id = state_data.get("admin_details_user_id")
    prev_bot_message_id = state_data.get("prev_bot_message_id", message.message_id - 1)
    
    # Находим пользователя по введенному нику
    found_user_id, found_user_data = find_user_by_username(username_input)
    
    if not found_user_id or str(found_user_id) != str(saved_user_id):
        # Редактируем предыдущее сообщение бота с ошибкой
        try:
            await bot.edit_message_text(
                chat_id=message.chat.id,
                message_id=prev_bot_message_id,
                text="❌ Пользователь не найден или ник не совпадает. Попробуйте еще раз.\n\n"
                     "📊 <b>Узнать подробнее</b>\n\n"
                     "Введите ник пользователя (без @):",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="⬅️ Свернуть", callback_data="admin_user_withdrawals")]
                ]),
                parse_mode="HTML"
            )
        except:
            await message.answer("❌ Пользователь не найден или ник не совпадает. Попробуйте еще раз.")
        return
    
    # Показываем детальный отчет - редактируем предыдущее сообщение бота (запрос ника)
    details_text, details_keyboard = format_user_withdrawals_details(int(found_user_id))
    
    if details_text:
        try:
            await bot.edit_message_text(
                chat_id=message.chat.id,
                message_id=prev_bot_message_id,
                text=details_text,
                reply_markup=details_keyboard,
                parse_mode="HTML"
            )
        except:
            # Если не удалось отредактировать, отправляем новое
            await message.answer(
                details_text,
                reply_markup=details_keyboard,
                parse_mode="HTML"
            )
    else:
        try:
            await bot.edit_message_text(
                chat_id=message.chat.id,
                message_id=prev_bot_message_id,
                text="📊 <b>Детальный отчет по выводам</b>\n\n"
                     "Записи отсутствуют в базе данных.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="⬅️ Свернуть", callback_data="admin_user_withdrawals")]
                ]),
                parse_mode="HTML"
            )
        except:
            await message.answer(
                "📊 <b>Детальный отчет по выводам</b>\n\n"
                "Записи отсутствуют в базе данных.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="⬅️ Свернуть", callback_data="admin_user_withdrawals")]
                ]),
                parse_mode="HTML"
            )
    
    await state.clear()

# Обработка ввода ника для удаления выводов
@dp.message(AdminWithdrawalsStates.waiting_for_username_delete)
async def process_username_delete(message: types.Message, state: FSMContext):
    if not await is_admin(message.from_user.id):
        await message.answer("❌ У вас нет прав администратора!")
        await state.clear()
        return
    
    username_input = message.text.strip()
    state_data = await state.get_data()
    saved_user_id = state_data.get("admin_delete_user_id")
    
    # Находим пользователя по введенному нику
    found_user_id, found_user_data = find_user_by_username(username_input)
    
    if not found_user_id or str(found_user_id) != str(saved_user_id):
        await message.answer("❌ Пользователь не найден или ник не совпадает. Попробуйте еще раз.")
        return
    
    # Переходим к запросу количества записей для удаления
    user_id_str = str(found_user_id)
    state_data = await state.get_data()
    prev_bot_message_id = state_data.get("prev_bot_message_id", message.message_id - 1)
    
    await state.update_data(admin_delete_confirmed_user_id=user_id_str)
    await state.set_state(AdminWithdrawalsStates.waiting_for_delete_count)
    
    admin_calcs = ADMIN_CALCULATIONS.get(user_id_str, [])
    total_count = len(admin_calcs)
    
    # Редактируем предыдущее сообщение бота
    try:
        await bot.edit_message_text(
            chat_id=message.chat.id,
            message_id=prev_bot_message_id,
            text=f"🗑️ <b>Удалить выводы</b>\n\n"
                 f"Всего записей: {total_count}\n\n"
                 f"Введите количество записей для удаления:",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="⬅️ Свернуть", callback_data="admin_user_withdrawals")]
            ]),
            parse_mode="HTML"
        )
        await state.update_data(prev_bot_message_id=prev_bot_message_id)
    except:
        new_msg = await message.answer(
            f"🗑️ <b>Удалить выводы</b>\n\n"
            f"Всего записей: {total_count}\n\n"
            f"Введите количество записей для удаления:",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="⬅️ Свернуть", callback_data="admin_user_withdrawals")]
            ]),
            parse_mode="HTML"
        )
        await state.update_data(prev_bot_message_id=new_msg.message_id)

# Обработка ввода количества записей для удаления
@dp.message(AdminWithdrawalsStates.waiting_for_delete_count)
async def process_delete_count(message: types.Message, state: FSMContext):
    if not await is_admin(message.from_user.id):
        await message.answer("❌ У вас нет прав администратора!")
        await state.clear()
        return
    
    try:
        count_to_delete = int(message.text.strip())
        if count_to_delete < 1:
            await message.answer("❌ Количество должно быть больше 0. Попробуйте еще раз.")
            return
    except ValueError:
        await message.answer("❌ Пожалуйста, введите число. Попробуйте еще раз.")
        return
    
    state_data = await state.get_data()
    user_id_str = state_data.get("admin_delete_confirmed_user_id")
    
    if not user_id_str:
        await message.answer("❌ Ошибка: данные пользователя не найдены.")
        await state.clear()
        return
    
    load_data()
    admin_calcs = ADMIN_CALCULATIONS.get(user_id_str, [])
    total_count = len(admin_calcs)
    
    if count_to_delete > total_count:
        # Редактируем предыдущее сообщение бота с ошибкой
        state_data = await state.get_data()
        prev_bot_message_id = state_data.get("prev_bot_message_id")
        
        if prev_bot_message_id:
            try:
                await bot.edit_message_text(
                    chat_id=message.chat.id,
                    message_id=prev_bot_message_id,
                    text=f"❌ Всего записей: {total_count}. Нельзя удалить больше. Попробуйте еще раз.\n\n"
                         f"🗑️ <b>Удалить выводы</b>\n\n"
                         f"Всего записей: {total_count}\n\n"
                         f"Введите количество записей для удаления:",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="⬅️ Свернуть", callback_data="admin_user_withdrawals")]
                    ]),
                    parse_mode="HTML"
                )
            except:
                await message.answer(f"❌ Всего записей: {total_count}. Нельзя удалить больше. Попробуйте еще раз.")
        else:
            await message.answer(f"❌ Всего записей: {total_count}. Нельзя удалить больше. Попробуйте еще раз.")
        return
    
    # Удаляем указанное количество записей (с конца)
    deleted = 0
    for _ in range(min(count_to_delete, total_count)):
        if ADMIN_CALCULATIONS.get(user_id_str):
            ADMIN_CALCULATIONS[user_id_str].pop()
            deleted += 1
    
    save_data()
    
    # Редактируем предыдущее сообщение
    try:
        await message.edit_text(
            f"✅ Изменения сохранены\n\n"
            f"Удалено записей: {deleted}",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="⬅️ Свернуть", callback_data="admin_user_withdrawals")]
            ]),
            parse_mode="HTML"
        )
    except:
        await message.answer(
            f"✅ Изменения сохранены\n\n"
            f"Удалено записей: {deleted}",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="⬅️ Свернуть", callback_data="admin_user_withdrawals")]
            ]),
            parse_mode="HTML"
        )
    
    await state.clear()

# Обработка callback "admin_delete_all_text_*" - удалить весь текст пользователя
@dp.callback_query(lambda c: c.data and c.data.startswith("admin_delete_all_text_"))
async def admin_delete_all_text(callback: types.CallbackQuery, state: FSMContext):
    if not await is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет прав администратора!", show_alert=True)
        return
    
    user_id_str = callback.data.replace("admin_delete_all_text_", "")
    
    load_data()
    
    if user_id_str in ADMIN_CALCULATIONS:
        ADMIN_CALCULATIONS[user_id_str] = []
        save_data()
    
    # Обновляем список пользователей и возвращаем к нему
    load_data()
    users_text, keyboard = format_users_withdrawals_list()
    
    if users_text:
        try:
            await callback.message.edit_text(
                f"👥 <b>Выводы пользователей</b>\n\n"
                f"{users_text}",
                reply_markup=keyboard,
                parse_mode="HTML"
            )
        except:
            await callback.message.answer(
                f"👥 <b>Выводы пользователей</b>\n\n"
                f"{users_text}",
                reply_markup=keyboard,
                parse_mode="HTML"
            )
    else:
        try:
            await callback.message.edit_text(
                "👥 <b>Выводы пользователей</b>\n\n"
                "📝 Нет записей о выводах пользователей.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="🔙 Назад в админ панель", callback_data="back_to_admin")]
                ]),
                parse_mode="HTML"
            )
        except:
            await callback.message.answer(
                "👥 <b>Выводы пользователей</b>\n\n"
                "📝 Нет записей о выводах пользователей.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="🔙 Назад в админ панель", callback_data="back_to_admin")]
                ]),
                parse_mode="HTML"
            )
    
    await callback.answer("✅ Все записи удалены")

# Обработка callback "admin_delete_selected_text_*" - удалить выбранный текст
@dp.callback_query(lambda c: c.data and c.data.startswith("admin_delete_selected_text_"))
async def admin_delete_selected_text_request(callback: types.CallbackQuery, state: FSMContext):
    if not await is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет прав администратора!", show_alert=True)
        return
    
    user_id_str = callback.data.replace("admin_delete_selected_text_", "")
    
    await callback.message.edit_text(
        "📝 <b>Удалить выбранный текст</b>\n\n"
        "Введите текст, который нужно удалить из записей:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ Свернуть", callback_data="admin_user_withdrawals")]
        ]),
        parse_mode="HTML"
    )
    
    await state.update_data(
        admin_delete_text_user_id=user_id_str,
        admin_withdrawals_list_message_id=callback.message.message_id,
        prev_bot_message_id=callback.message.message_id  # Сохраняем для редактирования
    )
    await state.set_state(AdminWithdrawalsStates.waiting_for_delete_text)
    await callback.answer()

# Обработка ввода текста для удаления
@dp.message(AdminWithdrawalsStates.waiting_for_delete_text)
async def process_delete_text(message: types.Message, state: FSMContext):
    if not await is_admin(message.from_user.id):
        await message.answer("❌ У вас нет прав администратора!")
        await state.clear()
        return
    
    text_to_remove = message.text.strip()
    
    if not text_to_remove:
        await message.answer("❌ Текст не может быть пустым. Попробуйте еще раз.")
        return
    
    state_data = await state.get_data()
    user_id_str = state_data.get("admin_delete_text_user_id")
    
    if not user_id_str:
        await message.answer("❌ Ошибка: данные пользователя не найдены.")
        await state.clear()
        return
    
    load_data()
    
    if user_id_str not in ADMIN_CALCULATIONS:
        await message.answer("❌ Записи пользователя не найдены.")
        await state.clear()
        return
    
    # Удаляем текст из всех записей пользователя
    admin_calcs = ADMIN_CALCULATIONS[user_id_str]
    updated_count = 0
    
    for calc in admin_calcs:
        original_text = calc.get("text", "")
        if text_to_remove in original_text:
            calc["text"] = original_text.replace(text_to_remove, "").strip()
            calc["updated_at"] = datetime.now().isoformat()
            updated_count += 1
    
    save_data()
    
    # Показываем обновленный детальный отчет - редактируем предыдущее сообщение бота
    state_data = await state.get_data()
    prev_bot_message_id = state_data.get("prev_bot_message_id", message.message_id - 1)
    
    details_text, details_keyboard = format_user_withdrawals_details(int(user_id_str))
    
    if details_text:
        try:
            await bot.edit_message_text(
                chat_id=message.chat.id,
                message_id=prev_bot_message_id,
                text=f"✅ Текст удален из {updated_count} записей.\n\n{details_text}",
                reply_markup=details_keyboard,
                parse_mode="HTML"
            )
        except:
            await message.answer(
                f"✅ Текст удален из {updated_count} записей.\n\n{details_text}",
                reply_markup=details_keyboard,
                parse_mode="HTML"
            )
    else:
        try:
            await bot.edit_message_text(
                chat_id=message.chat.id,
                message_id=prev_bot_message_id,
                text=f"✅ Текст удален из {updated_count} записей.\n\n"
                     "📊 <b>Детальный отчет по выводам</b>\n\n"
                     "Записи отсутствуют в базе данных.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="⬅️ Свернуть", callback_data="admin_user_withdrawals")]
                ]),
                parse_mode="HTML"
            )
        except:
            await message.answer(
                f"✅ Текст удален из {updated_count} записей.\n\n"
                "📊 <b>Детальный отчет по выводам</b>\n\n"
                "Записи отсутствуют в базе данных.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="⬅️ Свернуть", callback_data="admin_user_withdrawals")]
                ]),
                parse_mode="HTML"
            )
    
    await state.clear()

# Обработка callback "delete_user_*" - подтверждение удаления
@dp.callback_query(lambda c: c.data and c.data.startswith("delete_user_") and not c.data.startswith("confirm_delete_"))
async def delete_user_confirmation(callback: types.CallbackQuery):
    if not await is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет прав администратора!", show_alert=True)
        return
    
    # Перезагружаем данные для актуальности
    load_data()
    
    # Извлекаем ID пользователя из callback_data
    user_id_to_delete = callback.data.replace("delete_user_", "")
    
    if user_id_to_delete not in REGISTERED_USERS:
        await callback.answer("❌ Пользователь не найден!", show_alert=True)
        return
    
    # Получаем информацию о пользователе
    user_info = REGISTERED_USERS[user_id_to_delete]
    user_name = user_info.get("full_name", "Unknown")
    username = user_info.get("username", "")
    user_code = user_info.get("access_code")
    
    # Экранируем специальные символы HTML
    safe_user_name = escape(user_name)
    safe_username = escape(username) if username else ""
    safe_user_code = escape(user_code) if user_code else ""
    
    # Показываем подтверждение удаления
    username_line = f"\n📝 <b>Никнейм:</b> @{safe_username}" if username else ""
    await callback.message.edit_text(
        f"⚠️ <b>Подтверждение удаления</b>\n\n"
        f"Вы уверены, что хотите удалить пользователя?\n\n"
        f"👤 <b>Пользователь:</b> {safe_user_name}"
        f"{username_line}\n"
        f"🔑 <b>Код:</b> <code>{safe_user_code}</code>\n\n"
        f"<b>После удаления:</b>\n"
        f"❌ Профиль пользователя будет полностью удален\n"
        f"❌ Все данные пользователя будут удалены\n"
        f"❌ Код доступа будет удален\n"
        f"❌ Пользователю придется регистрироваться заново\n\n"
        f"⚠️ Это действие нельзя отменить!\n\n"
        f"❓ Удалить этого пользователя?",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Да", callback_data=f"confirm_delete_{user_id_to_delete}"),
                InlineKeyboardButton(text="❌ Нет", callback_data=f"cancel_delete_{user_id_to_delete}")
            ]
        ]),
        parse_mode="HTML"
    )
    await callback.answer()

# Обработка callback "confirm_delete_*" - подтвержденное удаление
@dp.callback_query(lambda c: c.data and c.data.startswith("confirm_delete_"))
async def delete_user_confirmed(callback: types.CallbackQuery):
    if not await is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет прав администратора!", show_alert=True)
        return
    
    # Перезагружаем данные для актуальности
    load_data()
    
    # Извлекаем ID пользователя из callback_data
    user_id_to_delete = callback.data.replace("confirm_delete_", "")
    
    if user_id_to_delete not in REGISTERED_USERS:
        await callback.answer("❌ Пользователь не найден!", show_alert=True)
        return
    
    # Пытаемся определить текущую страницу из предыдущего сообщения (если есть)
    # Нужно найти сообщение со списком пользователей в истории
    current_page = 1
    try:
        # Пытаемся извлечь номер страницы из callback через сохраненный текст
        # Для упрощения, будем использовать страницу 1 или определять по номеру пользователя
        import re
        # Ищем номер пользователя в списке
        message_text = callback.message.text or ""
        match = re.search(r'📄 Страница (\d+)', message_text)
        if match:
            current_page = int(match.group(1))
    except:
        current_page = 1
    
    # Получаем информацию о пользователе перед удалением
    user_info = REGISTERED_USERS[user_id_to_delete]
    user_name = user_info.get("full_name", "Unknown")
    username = user_info.get("username", "")
    user_code = user_info.get("access_code")
    
    # Удаляем пользователя (все данные автоматически удалятся вместе с профилем)
    del REGISTERED_USERS[user_id_to_delete]
    save_data()
    
    # Показываем успешное сообщение
    await callback.answer(f"✅ Пользователь {user_name} полностью удален", show_alert=True)
    
    # Перезагружаем данные для актуальности перед отображением
    load_data()
    
    # Возвращаемся к списку пользователей с пагинацией
    if not REGISTERED_USERS:
        await callback.message.edit_text(
            "📝 Нет зарегистрированных пользователей.",
            reply_markup=create_admin_menu()
        )
    else:
        # Вычисляем правильную страницу после удаления
        # Если на текущей странице не осталось пользователей, переходим на предыдущую
        _, total_before, total_pages_before = get_users_by_page(current_page)
        
        # Перезагружаем после удаления
        load_data()
        _, total_after, total_pages_after = get_users_by_page(1)
        
        # Определяем нужную страницу
        if total_pages_after == 0:
            page_to_show = 1
        elif current_page > total_pages_after:
            page_to_show = total_pages_after
        else:
            page_to_show = current_page
        
        # Показываем обновленный список пользователей
        users_text, keyboard, total, total_pages = format_users_page(page=page_to_show)
        
        if users_text:
            await callback.message.edit_text(
                f"📋 <b>Список пользователей</b>\n\n"
                f"{users_text}\n\n"
                f"📊 Всего пользователей: {total}\n\n"
                f"Выберите пользователя для удаления:",
                reply_markup=keyboard,
                parse_mode="HTML"
            )
        else:
            await callback.message.edit_text(
                "📝 Нет зарегистрированных пользователей.",
                reply_markup=create_admin_menu()
            )

# Обработка callback "cancel_delete_*" - отмена удаления
@dp.callback_query(lambda c: c.data and c.data.startswith("cancel_delete_"))
async def cancel_delete(callback: types.CallbackQuery):
    if not await is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет прав администратора!", show_alert=True)
        return
    
    # Перезагружаем данные для актуальности
    load_data()
    
    # Пытаемся определить текущую страницу из предыдущего сообщения
    current_page = 1
    try:
        import re
        message_text = callback.message.text or ""
        match = re.search(r'📄 Страница (\d+)', message_text)
        if match:
            current_page = int(match.group(1))
    except:
        current_page = 1
    
    # Возвращаемся к списку пользователей с пагинацией
    if not REGISTERED_USERS:
        await callback.message.edit_text(
            "📝 Нет зарегистрированных пользователей.",
            reply_markup=create_admin_menu()
        )
    else:
        # Используем текущую страницу или страницу 1
        users_text, keyboard, total, total_pages = format_users_page(page=current_page)
        
        if users_text:
            await callback.message.edit_text(
                f"📋 <b>Список пользователей</b>\n\n"
                f"{users_text}\n\n"
                f"📊 Всего пользователей: {total}\n\n"
                f"Выберите пользователя для удаления:",
                reply_markup=keyboard,
                parse_mode="HTML"
            )
        else:
            # Если страница не существует, показываем первую
            users_text, keyboard, total, total_pages = format_users_page(page=1)
            if users_text:
                await callback.message.edit_text(
                    f"📋 <b>Список пользователей</b>\n\n"
                    f"{users_text}\n\n"
                    f"📊 Всего пользователей: {total}\n\n"
                    f"Выберите пользователя для удаления:",
                    reply_markup=keyboard,
                    parse_mode="HTML"
                )
            else:
                await callback.message.edit_text(
                    "📝 Нет зарегистрированных пользователей.",
                    reply_markup=create_admin_menu()
                )
    await callback.answer("❌ Удаление отменено", show_alert=False)

# Обработка callback "payment_request_*" - запрос оплаты пользователя
@dp.callback_query(lambda c: c.data and c.data.startswith("payment_request_"))
async def payment_request(callback: types.CallbackQuery, state: FSMContext):
    if not await is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет прав администратора!", show_alert=True)
        return
    
    # Перезагружаем данные для актуальности
    load_data()
    
    # Извлекаем ID пользователя из callback_data
    user_id = callback.data.replace("payment_request_", "")
    
    if user_id not in REGISTERED_USERS:
        await callback.answer("❌ Пользователь не найден!", show_alert=True)
        return
    
    # Получаем информацию о пользователе
    user_info = REGISTERED_USERS[user_id]
    user_name = user_info.get("full_name", "Unknown")
    username = user_info.get("username", "")
    
    # Сохраняем состояние для возврата (определяем текущую страницу из сообщения)
    current_page = 1
    try:
        import re
        message_text = callback.message.text or ""
        match = re.search(r'📄 Страница (\d+)', message_text)
        if match:
            current_page = int(match.group(1))
    except:
        current_page = 1
    
    # Сохраняем данные для возврата
    await state.update_data(
        admin_users_page=current_page,
        admin_payment_request_user_id=user_id,
        admin_payment_message_id=callback.message.message_id
    )
    
    # Сохраняем состояние пользователя перед блокировкой (используем last_main_menu_message_id)
    load_data()
    user_id_str = str(user_id)
    if user_id_str in REGISTERED_USERS:
        last_menu_msg_id = REGISTERED_USERS[user_id_str].get("last_main_menu_message_id")
        if last_menu_msg_id:
            # Сохраняем состояние до блокировки
            REGISTERED_USERS[user_id_str]["last_state_before_block"] = {
                "message_id": last_menu_msg_id,
                "text": "👋 Главное меню Bayzen Bot\n\nВыберите действие:",
                "keyboard": None  # Будет использовано главное меню по умолчанию
            }
            save_data()
    
    # Блокируем пользователя
    if block_user(user_id):
        # Отправляем сообщение пользователю с запросом оплаты
        try:
            payment_message = await bot.send_message(
                chat_id=int(user_id),
                text=(
                    "⚠️ <b>Требуется подтверждение оплаты</b>\n\n"
                    "Для продолжения использования бота необходимо подтвердить оплату "
                    "недельного трафика согласно условиям, оговоренным в договоре "
                    "при начале совместной работы.\n\n"
                    "💰 <b>Реквизиты для оплаты</b>\n"
                    "Для получения реквизитов и деталей оплаты обратитесь к администратору "
                    "по ссылке: @Prd_ars\n\n"
                    "📸 <b>После оплаты</b>\n"
                    "После совершения оплаты отправьте скриншот подтверждения оплаты "
                    "администратору по ссылке: @Prd_ars\n\n"
                    "Пожалуйста, подтвердите факт оплаты:"
                ),
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [
                        InlineKeyboardButton(text="✅ Да, оплатил", callback_data=f"user_payment_yes_{user_id}"),
                        InlineKeyboardButton(text="❌ Нет", callback_data=f"user_payment_no_{user_id}")
                    ]
                ]),
                parse_mode="HTML"
            )
            
            # Сохраняем ID сообщения пользователю в state и в данных пользователя
            await state.update_data(user_payment_message_id=payment_message.message_id)
            # Сохраняем также в данных пользователя для использования при отмене
            REGISTERED_USERS[user_id_str]["payment_request_message_id"] = payment_message.message_id
            save_data()
            
            # Экранируем специальные символы HTML
            safe_user_name = escape(user_name)
            safe_username = escape(username) if username else ""
            username_line = f" (@{safe_username})" if username else " (нет никнейма)"
            
            # Просто отвечаем alert и оставляем текущее сообщение без изменений
            await callback.answer("✅ Запрос оплаты отправлен. Пользователь заблокирован.", show_alert=False)
        except Exception as e:
            # Если не удалось отправить сообщение пользователю
            await callback.answer("⚠️ Пользователь заблокирован, но уведомление не отправлено", show_alert=True)
    else:
        await callback.answer("❌ Ошибка при блокировке пользователя", show_alert=True)

# Обработка callback "user_payment_yes_*" - пользователь подтвердил оплату
@dp.callback_query(lambda c: c.data and c.data.startswith("user_payment_yes_"))
async def user_payment_confirmed(callback: types.CallbackQuery):
    # Извлекаем ID пользователя
    user_id = callback.data.replace("user_payment_yes_", "")
    
    # Проверяем, что это действительно этот пользователь
    if str(callback.from_user.id) != str(user_id):
        await callback.answer("❌ Это действие доступно только вам", show_alert=True)
        return
    
    load_data()
    
    if user_id not in REGISTERED_USERS:
        await callback.answer("❌ Пользователь не найден", show_alert=True)
        return
    
    # Получаем информацию о пользователе
    user_info = REGISTERED_USERS[user_id]
    user_name = user_info.get("full_name", "Unknown")
    username = user_info.get("username", "")
    
    # Обновляем статус - пользователь подтвердил оплату
    REGISTERED_USERS[user_id]["payment_confirmed"] = True
    REGISTERED_USERS[user_id]["payment_confirmed_at"] = datetime.now().isoformat()
    
    # Сохраняем уведомление в список (вместо отправки сообщения админу)
    global PAYMENT_NOTIFICATIONS
    notification = {
        "user_id": user_id,
        "user_name": user_name,
        "username": username,
        "confirmed_at": datetime.now().isoformat(),
        "read": False,
        "notification_id": len(PAYMENT_NOTIFICATIONS)  # Уникальный ID уведомления
    }
    PAYMENT_NOTIFICATIONS.append(notification)
    save_data()
    
    # Уведомляем пользователя
    await callback.message.edit_text(
        f"✅ <b>Подтверждение получено</b>\n\n"
        f"Ваше подтверждение оплаты получено и передано администратору.\n\n"
        f"⏳ Ожидайте разблокировки аккаунта администратором.",
        parse_mode="HTML"
    )
    await callback.answer("✅ Подтверждение отправлено администратору")

# Обработка callback "user_payment_no_*" - пользователь не оплатил
@dp.callback_query(lambda c: c.data and c.data.startswith("user_payment_no_"))
async def user_payment_denied(callback: types.CallbackQuery):
    # Извлекаем ID пользователя
    user_id = callback.data.replace("user_payment_no_", "")
    
    # Проверяем, что это действительно этот пользователь
    if str(callback.from_user.id) != str(user_id):
        await callback.answer("❌ Это действие доступно только вам", show_alert=True)
        return
    
    await callback.message.edit_text(
        "❌ <b>Подтверждение отклонено</b>\n\n"
        "Вы не подтвердили оплату.\n\n"
        "Для разблокировки аккаунта необходимо подтвердить оплату.\n\n"
        "Если вы уже оплатили, пожалуйста, обратитесь к администратору.",
        parse_mode="HTML"
    )
    await callback.answer("❌ Подтверждение отклонено")

# Функция разблокировки пользователя (общая логика)
async def perform_user_unblock(user_id, callback: types.CallbackQuery, state: FSMContext, from_notifications=False):
    """Выполняет разблокировку пользователя и возврат по памяти"""
    load_data()
    
    if user_id not in REGISTERED_USERS:
        await callback.answer("❌ Пользователь не найден", show_alert=True)
        return False
    
    # Получаем информацию о пользователе
    user_info = REGISTERED_USERS[user_id]
    user_name = user_info.get("full_name", "Unknown")
    username = user_info.get("username", "")
    
    # Разблокируем пользователя
    if unblock_user(user_id):
        # Удаляем флаг подтверждения оплаты
        if "payment_confirmed" in REGISTERED_USERS[user_id]:
            del REGISTERED_USERS[user_id]["payment_confirmed"]
        if "payment_confirmed_at" in REGISTERED_USERS[user_id]:
            del REGISTERED_USERS[user_id]["payment_confirmed_at"]
        
        # Помечаем уведомление как прочитанное
        global PAYMENT_NOTIFICATIONS
        for notif in PAYMENT_NOTIFICATIONS:
            if notif.get("user_id") == user_id and not notif.get("read", False):
                notif["read"] = True
                break
        save_data()
        
        # Получаем данные состояния один раз
        state_data = await state.get_data()
        
        # Удаляем старое сообщение о блокировке у пользователя, если оно было сохранено
        user_payment_msg_id = state_data.get("user_payment_message_id")
        if user_payment_msg_id:
            try:
                await bot.delete_message(chat_id=int(user_id), message_id=user_payment_msg_id)
            except Exception:
                pass
        
        # Возвращаем пользователя в его последнее состояние ДО блокировки по памяти
        user_id_str = str(user_id)
        
        # Проверяем, есть ли сохраненное состояние до блокировки
        last_state = REGISTERED_USERS[user_id_str].get("last_state_before_block")
        
        # Флаг для отслеживания успешного восстановления
        state_restored = False
        
        if last_state and last_state.get("message_id"):
            # Пытаемся восстановить последнее состояние пользователя до блокировки
            try:
                restored_msg_id = last_state["message_id"]
                restored_text = last_state.get("text", "👋 Главное меню Bayzen Bot\n\nВыберите действие:")
                restored_keyboard_dict = last_state.get("keyboard")
                
                # Восстанавливаем клавиатуру из dict
                restored_keyboard = None
                if restored_keyboard_dict:
                    try:
                        # Пытаемся создать клавиатуру из сохраненных данных
                        # Если это была клавиатура главного меню, создаем её
                        if "Главное меню" in restored_text or not restored_keyboard_dict:
                            restored_keyboard = create_main_menu()
                        else:
                            # Для других клавиатур используем главное меню по умолчанию
                            restored_keyboard = create_main_menu()
                    except:
                        restored_keyboard = create_main_menu()
                else:
                    restored_keyboard = create_main_menu()
                
                # Редактируем сообщение, возвращая пользователя в его последнее состояние
                await bot.edit_message_text(
                    chat_id=int(user_id),
                    message_id=restored_msg_id,
                    text=restored_text,
                    reply_markup=restored_keyboard,
                    parse_mode="HTML" if "<" in restored_text else None
                )
                
                # Удаляем сохраненное состояние после восстановления
                if "last_state_before_block" in REGISTERED_USERS[user_id_str]:
                    del REGISTERED_USERS[user_id_str]["last_state_before_block"]
                
                # Обновляем last_main_menu_message_id
                REGISTERED_USERS[user_id_str]["last_main_menu_message_id"] = restored_msg_id
                state_restored = True
                save_data()
                
            except Exception:
                # Если не удалось восстановить, попробуем использовать last_main_menu_message_id
                last_menu_msg_id = REGISTERED_USERS[user_id_str].get("last_main_menu_message_id")
                if last_menu_msg_id:
                    try:
                        await bot.edit_message_text(
                            chat_id=int(user_id),
                            message_id=last_menu_msg_id,
                            text="👋 Главное меню Bayzen Bot\n\n"
                                 "Выберите действие:",
                            reply_markup=create_main_menu()
                        )
                        state_restored = True
                        save_data()
                    except Exception:
                        pass
        
        # Если не удалось восстановить состояние, используем last_main_menu_message_id
        if not state_restored:
            last_menu_msg_id = REGISTERED_USERS[user_id_str].get("last_main_menu_message_id")
            if last_menu_msg_id:
                try:
                    await bot.edit_message_text(
                        chat_id=int(user_id),
                        message_id=last_menu_msg_id,
                        text="👋 Главное меню Bayzen Bot\n\n"
                             "Выберите действие:",
                        reply_markup=create_main_menu()
                    )
                    state_restored = True
                    save_data()
                except Exception:
                    pass
        
        # НЕ создаем новое сообщение, чтобы избежать дублирования
        # Если ничего не получилось, просто устанавливаем флаг для попытки при следующем взаимодействии
        if not state_restored:
            REGISTERED_USERS[user_id_str]["just_unblocked"] = True
            save_data()
        
        # Определяем, откуда был вызов
        
        if from_notifications:
            # Возвращаемся к списку уведомлений
            notifications_text, keyboard, total, total_pages = format_payment_notifications_page(page=1)
            if notifications_text:
                try:
                    await callback.message.edit_text(
                        f"💰 <b>Уведомления о платежах</b>\n\n"
                        f"{notifications_text}\n\n"
                        f"📊 Всего непрочитанных: {total}",
                        reply_markup=keyboard,
                        parse_mode="HTML"
                    )
                except:
                    await callback.message.answer(
                        f"💰 <b>Уведомления о платежах</b>\n\n"
                        f"{notifications_text}\n\n"
                        f"📊 Всего непрочитанных: {total}",
                        reply_markup=keyboard,
                        parse_mode="HTML"
                    )
            else:
                # Если уведомлений нет, возвращаемся в админ-меню
                try:
                    await callback.message.edit_text(
                        "👋 Добро пожаловать, Администратор!\n\n"
                        "Выберите действие:",
                        reply_markup=create_admin_menu()
                    )
                except:
                    await callback.message.answer(
                        "👋 Добро пожаловать, Администратор!\n\n"
                        "Выберите действие:",
                        reply_markup=create_admin_menu()
                    )
        else:
            # Возвращаемся к списку пользователей на сохраненную страницу
            saved_page = state_data.get("admin_users_page", 1)
            users_text, keyboard, total, total_pages = format_users_page(page=saved_page)
            if saved_page > total_pages:
                users_text, keyboard, total, total_pages = format_users_page(page=1)
                saved_page = 1
            
            if users_text:
                try:
                    await callback.message.edit_text(
                        f"📋 <b>Список пользователей</b>\n\n"
                        f"{users_text}\n\n"
                        f"📊 Всего пользователей: {total}\n\n"
                        f"Выберите пользователя для удаления:",
                        reply_markup=keyboard,
                        parse_mode="HTML"
                    )
                except:
                    await callback.message.answer(
                        f"📋 <b>Список пользователей</b>\n\n"
                        f"{users_text}\n\n"
                        f"📊 Всего пользователей: {total}\n\n"
                        f"Выберите пользователя для удаления:",
                        reply_markup=keyboard,
                        parse_mode="HTML"
                    )
                await state.update_data(admin_users_page=saved_page)
            else:
                # Если пользователей нет, возвращаемся в админ-меню
                try:
                    await callback.message.edit_text(
                        "👋 Добро пожаловать, Администратор!\n\n"
                        "Выберите действие:",
                        reply_markup=create_admin_menu()
                    )
                except:
                    await callback.message.answer(
                        "👋 Добро пожаловать, Администратор!\n\n"
                        "Выберите действие:",
                        reply_markup=create_admin_menu()
                    )
        
        return True
    return False

# Обработка callback "admin_cancel_payment_*" - отмена подтверждения оплаты
@dp.callback_query(lambda c: c.data and c.data.startswith("admin_cancel_payment_"))
async def admin_cancel_payment(callback: types.CallbackQuery, state: FSMContext):
    if not await is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет прав администратора!", show_alert=True)
        return
    
    # Извлекаем notification_id и user_id из callback_data
    # Формат: admin_cancel_payment_{notification_id}|{user_id}
    data_str = callback.data.replace("admin_cancel_payment_", "")
    if "|" not in data_str:
        await callback.answer("❌ Ошибка в данных", show_alert=True)
        return
    
    parts = data_str.split("|", 1)
    notification_id = int(parts[0])
    user_id = parts[1]
    
    load_data()
    
    if user_id not in REGISTERED_USERS:
        await callback.answer("❌ Пользователь не найден", show_alert=True)
        return
    
    # Получаем информацию о пользователе
    user_info = REGISTERED_USERS[user_id]
    
    # Удаляем подтверждение оплаты
    if "payment_confirmed" in REGISTERED_USERS[user_id]:
        del REGISTERED_USERS[user_id]["payment_confirmed"]
    if "payment_confirmed_at" in REGISTERED_USERS[user_id]:
        del REGISTERED_USERS[user_id]["payment_confirmed_at"]
    
    # Помечаем уведомление как прочитанное и удаляем из списка
    global PAYMENT_NOTIFICATIONS
    PAYMENT_NOTIFICATIONS = [n for n in PAYMENT_NOTIFICATIONS if n.get("notification_id") != notification_id]
    
    # Если пользователь разблокирован, блокируем снова
    if not REGISTERED_USERS[user_id].get("blocked", False):
        REGISTERED_USERS[user_id]["blocked"] = True
        REGISTERED_USERS[user_id]["blocked_at"] = datetime.now().isoformat()
    
    save_data()
    
    # Возвращаем пользователя к запросу оплаты по памяти (редактируем его последнее сообщение)
    user_id_str = str(user_id)
    
    # Ищем последнее сообщение пользователя, которое можно отредактировать
    # Пробуем использовать сохраненное сообщение о подтверждении или отправляем новое
    payment_request_text = (
        "⚠️ <b>Требуется подтверждение оплаты</b>\n\n"
        "Для продолжения использования бота необходимо подтвердить оплату "
        "недельного трафика согласно условиям, оговоренным в договоре "
        "при начале совместной работы.\n\n"
        "💰 <b>Реквизиты для оплаты</b>\n"
        "Для получения реквизитов и деталей оплаты обратитесь к администратору "
        "по ссылке: @Prd_ars\n\n"
        "📸 <b>После оплаты</b>\n"
        "После совершения оплаты отправьте скриншот подтверждения оплаты "
        "администратору по ссылке: @Prd_ars\n\n"
        "Пожалуйста, подтвердите факт оплаты:"
    )
    
    payment_keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Да, оплатил", callback_data=f"user_payment_yes_{user_id}"),
            InlineKeyboardButton(text="❌ Нет", callback_data=f"user_payment_no_{user_id}")
        ]
    ])
    
    # Пытаемся найти и отредактировать сообщение о запросе оплаты
    # Сначала пробуем использовать сохраненное в данных пользователя
    payment_msg_id = REGISTERED_USERS[user_id_str].get("payment_request_message_id")
    
    if not payment_msg_id:
        # Если нет в данных пользователя, пробуем из state
        state_data = await state.get_data()
        payment_msg_id = state_data.get("user_payment_message_id")
    
    if payment_msg_id:
        try:
            # Редактируем сохраненное сообщение запроса оплаты
            await bot.edit_message_text(
                chat_id=int(user_id),
                message_id=payment_msg_id,
                text=payment_request_text,
                reply_markup=payment_keyboard,
                parse_mode="HTML"
            )
            # Обновляем ID в state и в данных пользователя
            await state.update_data(user_payment_message_id=payment_msg_id)
            REGISTERED_USERS[user_id_str]["payment_request_message_id"] = payment_msg_id
            save_data()
        except Exception:
            # Если не удалось отредактировать, отправляем новое сообщение
            try:
                payment_msg = await bot.send_message(
                    chat_id=int(user_id),
                    text=payment_request_text,
                    reply_markup=payment_keyboard,
                    parse_mode="HTML"
                )
                await state.update_data(user_payment_message_id=payment_msg.message_id)
                REGISTERED_USERS[user_id_str]["payment_request_message_id"] = payment_msg.message_id
                save_data()
            except Exception:
                pass
    else:
        # Если нет сохраненного ID, отправляем новое сообщение
        try:
            payment_msg = await bot.send_message(
                chat_id=int(user_id),
                text=payment_request_text,
                reply_markup=payment_keyboard,
                parse_mode="HTML"
            )
            await state.update_data(user_payment_message_id=payment_msg.message_id)
            REGISTERED_USERS[user_id_str]["payment_request_message_id"] = payment_msg.message_id
            save_data()
        except Exception:
            pass
    
    # Возвращаем админа к списку уведомлений по памяти
    notifications_text, keyboard, total, total_pages = format_payment_notifications_page(page=1)
    
    if notifications_text:
        try:
            await callback.message.edit_text(
                f"💰 <b>Уведомления о платежах</b>\n\n"
                f"{notifications_text}\n\n"
                f"📊 Всего непрочитанных: {total}",
                reply_markup=keyboard,
                parse_mode="HTML"
            )
        except:
            await callback.message.answer(
                f"💰 <b>Уведомления о платежах</b>\n\n"
                f"{notifications_text}\n\n"
                f"📊 Всего непрочитанных: {total}",
                reply_markup=keyboard,
                parse_mode="HTML"
            )
    else:
        # Если уведомлений нет, возвращаемся в админ-меню
        try:
            await callback.message.edit_text(
                "👋 Добро пожаловать, Администратор!\n\n"
                "Выберите действие:",
                reply_markup=create_admin_menu()
            )
        except:
            await callback.message.answer(
                "👋 Добро пожаловать, Администратор!\n\n"
                "Выберите действие:",
                reply_markup=create_admin_menu()
            )
    
    await callback.answer("❌ Подтверждение отменено. Пользователю отправлен повторный запрос на оплату.")

# Обработка callback "admin_unblock_from_notif_*" - разблокировка из уведомлений
@dp.callback_query(lambda c: c.data and c.data.startswith("admin_unblock_from_notif_"))
async def admin_unblock_from_notification(callback: types.CallbackQuery, state: FSMContext):
    if not await is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет прав администратора!", show_alert=True)
        return
    
    # Извлекаем notification_id и user_id из callback_data
    # Формат: admin_unblock_from_notif_{notification_id}|{user_id}
    data_str = callback.data.replace("admin_unblock_from_notif_", "")
    if "|" not in data_str:
        await callback.answer("❌ Ошибка в данных", show_alert=True)
        return
    
    parts = data_str.split("|", 1)
    notification_id = int(parts[0])
    user_id = parts[1]
    
    # Выполняем разблокировку
    if await perform_user_unblock(user_id, callback, state, from_notifications=True):
        await callback.answer("✅ Пользователь разблокирован")
    else:
        await callback.answer("❌ Ошибка при разблокировке", show_alert=True)

# Обработка callback "admin_unblock_yes_*" - админ подтвердил разблокировку (старый способ, для совместимости)
@dp.callback_query(lambda c: c.data and c.data.startswith("admin_unblock_yes_"))
async def admin_unblock_confirmed(callback: types.CallbackQuery, state: FSMContext):
    if not await is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет прав администратора!", show_alert=True)
        return
    
    # Извлекаем ID пользователя
    user_id = callback.data.replace("admin_unblock_yes_", "")
    
    # Выполняем разблокировку
    if await perform_user_unblock(user_id, callback, state, from_notifications=False):
        await callback.answer("✅ Пользователь разблокирован")
    else:
        await callback.answer("❌ Ошибка при разблокировке", show_alert=True)

# Обработка callback "admin_unblock_no_*" - админ отклонил разблокировку
@dp.callback_query(lambda c: c.data and c.data.startswith("admin_unblock_no_"))
async def admin_unblock_denied(callback: types.CallbackQuery, state: FSMContext):
    if not await is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет прав администратора!", show_alert=True)
        return
    
    # Возвращаемся к списку уведомлений (так как это могло быть из старого сообщения)
    load_data()
    state_data = await state.get_data()
    
    # Пытаемся вернуться к уведомлениям
    notifications_text, keyboard, total, total_pages = format_payment_notifications_page(page=1)
    if notifications_text:
        try:
            await callback.message.edit_text(
                f"💰 <b>Уведомления о платежах</b>\n\n"
                f"{notifications_text}\n\n"
                f"📊 Всего непрочитанных: {total}",
                reply_markup=keyboard,
                parse_mode="HTML"
            )
        except:
            await callback.message.answer(
                f"💰 <b>Уведомления о платежах</b>\n\n"
                f"{notifications_text}\n\n"
                f"📊 Всего непрочитанных: {total}",
                reply_markup=keyboard,
                parse_mode="HTML"
            )
    else:
        # Если уведомлений нет, возвращаемся в админ-меню
        try:
            await callback.message.edit_text(
                "👋 Добро пожаловать, Администратор!\n\n"
                "Выберите действие:",
                reply_markup=create_admin_menu()
            )
        except:
            await callback.message.answer(
                "👋 Добро пожаловать, Администратор!\n\n"
                "Выберите действие:",
                reply_markup=create_admin_menu()
            )
    
    await callback.answer("❌ Разблокировка отклонена")

# ========== ОБРАБОТЧИКИ КАЛЬКУЛЯТОРА СУММЫ ==========

# Шаг 1: Обработка ввода суммы в сомах
@dp.message(CalculatorStates.waiting_for_amount_som)
async def process_amount_som(message: types.Message, state: FSMContext):
    # Проверка блокировки
    if not await is_admin(message.from_user.id):
        if await is_blocked(message.from_user.id):
            await message.answer("🚫 Ваш аккаунт заблокирован. Подтвердите оплату для разблокировки.")
            await state.clear()
            return
    
    try:
        amount_som = float(message.text.strip().replace(',', '.').replace(' ', ''))
        if amount_som <= 0:
            raise ValueError()
        
        await state.update_data(amount_som=amount_som)
        await state.set_state(CalculatorStates.waiting_for_date)
        
        # Получаем ID сообщения для редактирования
        state_data = await state.get_data()
        calc_message_id = state_data.get("calc_message_id")
        
        today = datetime.now().strftime("%d.%m.%Y")
        
        # Редактируем существующее сообщение вместо создания нового
        try:
            await message.bot.edit_message_text(
                chat_id=message.chat.id,
                message_id=calc_message_id,
                text=(
                    f"💼 Посчитать сумму\n\n"
                    f"✅ Сумма сохранена: <b>{amount_som:,.0f}</b> сом\n\n"
                    f"📅 Введите дату:\n\n"
                    f"<i>Формат: ДД.ММ.ГГГГ</i>\n"
                    f"<i>Пример: {today}</i>"
                ),
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="🔙 Назад", callback_data="calc_back_amount")]
                ]),
                parse_mode="HTML"
            )
        except:
            # Если не удалось отредактировать, отправляем новое
            sent_msg = await message.answer(
                f"✅ Сумма сохранена: <b>{amount_som:,.0f}</b> сом\n\n"
                f"📅 Введите дату:\n\n"
                f"<i>Формат: ДД.ММ.ГГГГ</i>\n"
                f"<i>Пример: {today}</i>",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="🔙 Назад", callback_data="calc_back_amount")]
                ]),
                parse_mode="HTML"
            )
            await state.update_data(calc_message_id=sent_msg.message_id)
        
        await message.delete()
    except (ValueError, AttributeError):
        sent_msg = await message.answer(
            "❌ Неверный формат! Введите число.\n\n"
            "<i>Например: 57250</i>",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔙 Назад", callback_data="calc_back_amount")]
            ]),
            parse_mode="HTML"
        )
        await message.delete()
        # Удаляем сообщение об ошибке через 3 секунды
        await asyncio.sleep(3)
        try:
            await sent_msg.delete()
        except:
            pass

# Шаг 2: Обработка ввода даты
@dp.message(CalculatorStates.waiting_for_date)
async def process_date(message: types.Message, state: FSMContext):
    date_str = message.text.strip()
    
    # Пробуем разные форматы даты
    formats = ["%d.%m.%Y", "%d/%m/%Y", "%d-%m-%Y", "%Y.%m.%d", "%Y/%m/%d", "%Y-%m-%d"]
    date_obj = None
    
    for fmt in formats:
        try:
            date_obj = datetime.strptime(date_str, fmt)
            break
        except ValueError:
            continue
    
    if date_obj is None:
        today = datetime.now().strftime("%d.%m.%Y")
        sent_msg = await message.answer(
            "❌ Неверный формат даты!\n\n"
            f"Введите дату в формате: <b>ДД.ММ.ГГГГ</b>\n"
            f"<i>Пример: {today}</i>",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔙 Назад", callback_data="calc_back_date")]
            ]),
            parse_mode="HTML"
        )
        await message.delete()
        await asyncio.sleep(3)
        try:
            await sent_msg.delete()
        except:
            pass
        return
    
    await state.update_data(date=date_obj.strftime("%d.%m.%Y"))
    await state.set_state(CalculatorStates.waiting_for_dollar_rate)
    
    # Получаем ID сообщения для редактирования
    state_data = await state.get_data()
    calc_message_id = state_data.get("calc_message_id")
    amount_som = state_data.get("amount_som", 0)
    
    # Проверяем режим редактирования
    state_data = await state.get_data()
    is_editing = state_data.get("is_editing", False)
    title, back_text, back_callback = get_calc_ui_elements(state_data)
    if not back_callback:
        back_callback = "calc_back_date"
    
    # Редактируем существующее сообщение
    try:
        await message.bot.edit_message_text(
            chat_id=message.chat.id,
            message_id=calc_message_id,
            text=(
                f"{title}"
                f"✅ Сумма сохранена: <b>{amount_som:,.0f}</b> сом\n\n"
                f"✅ Дата сохранена: <b>{date_obj.strftime('%d.%m.%Y')}</b>\n\n"
                f"💵 Введите курс доллара:\n\n"
                f"<i>Например: 87</i>"
            ),
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text=back_text, callback_data=back_callback)]
            ]),
            parse_mode="HTML"
        )
    except:
        # Если не удалось отредактировать, отправляем новое
        sent_msg = await message.answer(
            f"{title}"
            f"✅ Дата сохранена: <b>{date_obj.strftime('%d.%m.%Y')}</b>\n\n"
            f"💵 Введите курс доллара:\n\n"
            f"<i>Например: 87</i>",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text=back_text, callback_data=back_callback)]
            ]),
            parse_mode="HTML"
        )
        await state.update_data(calc_message_id=sent_msg.message_id)
    
    await message.delete()

# Шаг 3: Обработка ввода курса доллара
@dp.message(CalculatorStates.waiting_for_dollar_rate)
async def process_dollar_rate(message: types.Message, state: FSMContext):
    try:
        dollar_rate = float(message.text.strip().replace(',', '.').replace(' ', ''))
        if dollar_rate <= 0:
            raise ValueError()
        
        await state.update_data(dollar_rate=dollar_rate)
        await state.set_state(CalculatorStates.waiting_for_withdrawals_count)
        
        # Получаем ID сообщения и данные для отображения
        state_data = await state.get_data()
        calc_message_id = state_data.get("calc_message_id")
        amount_som = state_data.get("amount_som", 0)
        date = state_data.get("date", "")
        
        # Проверяем режим редактирования
        state_data_check = await state.get_data()
        is_editing = state_data_check.get("is_editing", False)
        title, back_text, back_callback = get_calc_ui_elements(state_data_check)
        if not back_callback:
            back_callback = "calc_back_rate"
        
        # Редактируем существующее сообщение
        try:
            await message.bot.edit_message_text(
                chat_id=message.chat.id,
                message_id=calc_message_id,
                text=(
                    f"{title}"
                    f"✅ Сумма сохранена: <b>{amount_som:,.0f}</b> сом\n\n"
                    f"✅ Дата сохранена: <b>{date}</b>\n\n"
                    f"✅ Курс сохранен: <b>{dollar_rate}</b>\n\n"
                    f"💰 Введите количество выводов за сегодня:\n\n"
                    f"<i>Например: 4</i>"
                ),
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text=back_text, callback_data=back_callback)]
                ]),
                parse_mode="HTML"
            )
        except:
            sent_msg = await message.answer(
                f"{title}"
                f"✅ Курс сохранен: <b>{dollar_rate}</b>\n\n"
                f"💰 Введите количество выводов за сегодня:\n\n"
                f"<i>Например: 4</i>",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text=back_text, callback_data=back_callback)]
                ]),
                parse_mode="HTML"
            )
            await state.update_data(calc_message_id=sent_msg.message_id)
        
        await message.delete()
    except (ValueError, AttributeError):
        sent_msg = await message.answer(
            "❌ Неверный формат! Введите число.\n\n"
            "<i>Например: 87</i>",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔙 Назад", callback_data="calc_back_rate")]
            ]),
            parse_mode="HTML"
        )
        await message.delete()
        await asyncio.sleep(3)
        try:
            await sent_msg.delete()
        except:
            pass

# Шаг 4: Обработка ввода количества выводов
@dp.message(CalculatorStates.waiting_for_withdrawals_count)
async def process_withdrawals_count(message: types.Message, state: FSMContext):
    try:
        withdrawals_count = int(message.text.strip())
        if withdrawals_count < 0:
            raise ValueError()
        
        await state.update_data(withdrawals_count=withdrawals_count)
        await state.set_state(CalculatorStates.waiting_for_previous_remainder_choice)
        
        # Получаем ID сообщения и данные для отображения
        state_data = await state.get_data()
        calc_message_id = state_data.get("calc_message_id")
        amount_som = state_data.get("amount_som", 0)
        date = state_data.get("date", "")
        dollar_rate = state_data.get("dollar_rate", 0)
        
        # Проверяем режим редактирования
        state_data_check = await state.get_data()
        is_editing = state_data_check.get("is_editing", False)
        title, back_text, back_callback = get_calc_ui_elements(state_data_check)
        if not back_callback:
            back_callback = "calc_back_withdrawals"
        
        # Редактируем существующее сообщение
        try:
            await message.bot.edit_message_text(
                chat_id=message.chat.id,
                message_id=calc_message_id,
                text=(
                    f"{title}"
                    f"✅ Сумма сохранена: <b>{amount_som:,.0f}</b> сом\n\n"
                    f"✅ Дата сохранена: <b>{date}</b>\n\n"
                    f"✅ Курс сохранен: <b>{dollar_rate}</b>\n\n"
                    f"✅ Количество выводов сохранено: <b>{withdrawals_count}</b>\n\n"
                    f"❓ Есть ли остаток с прошлого дня?"
                ),
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [
                        InlineKeyboardButton(text="✅ Да", callback_data="calc_remainder_yes"),
                        InlineKeyboardButton(text="❌ Нет", callback_data="calc_remainder_no")
                    ],
                    [InlineKeyboardButton(text=back_text, callback_data=back_callback)]
                ]),
                parse_mode="HTML"
            )
        except:
            sent_msg = await message.answer(
                f"{title}"
                f"✅ Количество выводов сохранено: <b>{withdrawals_count}</b>\n\n"
                f"❓ Есть ли остаток с прошлого дня?",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [
                        InlineKeyboardButton(text="✅ Да", callback_data="calc_remainder_yes"),
                        InlineKeyboardButton(text="❌ Нет", callback_data="calc_remainder_no")
                    ],
                    [InlineKeyboardButton(text=back_text, callback_data=back_callback)]
                ]),
                parse_mode="HTML"
            )
            await state.update_data(calc_message_id=sent_msg.message_id)
        
        await message.delete()
    except (ValueError, AttributeError):
        sent_msg = await message.answer(
            "❌ Неверный формат! Введите целое число.\n\n"
            "<i>Например: 4</i>",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔙 Назад", callback_data="calc_back_withdrawals")]
            ]),
            parse_mode="HTML"
        )
        await message.delete()
        await asyncio.sleep(3)
        try:
            await sent_msg.delete()
        except:
            pass

# Шаг 5: Обработка выбора "Нет" для остатка прошлого дня
@dp.callback_query(lambda c: c.data == "calc_remainder_no")
async def process_no_remainder(callback: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    
    amount_som = data.get("amount_som")
    date = data.get("date")
    dollar_rate = data.get("dollar_rate")
    withdrawals_count = data.get("withdrawals_count")
    
    # Расчет суммы в долларах (используем точное значение без округления для расчетов)
    amount_dollar = amount_som / dollar_rate
    
    # Официальные выводы
    official_withdrawals = withdrawals_count * 150
    remainder = amount_dollar - official_withdrawals
    
    # Расчет дополнительных выводов из остатка (используем точное вычисление для избежания ошибок округления)
    if remainder >= 150:
        additional_withdrawals = int(remainder // 150)
        additional_withdrawals_amount = additional_withdrawals * 150
        # Вычисляем остаток через вычитание для точности
        final_remainder = remainder - additional_withdrawals_amount
    else:
        additional_withdrawals = 0
        final_remainder = remainder
    
    # Округляем final_remainder до 2 знаков после запятой для корректного отображения
    final_remainder = round(final_remainder, 2)
    
    total_withdrawals_today = withdrawals_count + additional_withdrawals
    
    result_text = (
        f"📊 <b>Общая сумма за {date}:</b>\n\n"
        f"{amount_som:,.0f} сом.\n\n"
        f"Доллар показывает по {format_dollar_rate(dollar_rate)}, значит в долларах это будет: <b>{amount_dollar:.2f}$</b>\n"
        f"{'─' * 20}\n\n"
    )
    
    # Формируем информацию о выводе
    if withdrawals_count > 0:
        official_amount = withdrawals_count * 150
        result_text += (
            f"За сегодня {withdrawals_count} вывод{'а' if withdrawals_count in [2,3,4] else '' if withdrawals_count == 1 else 'ов'}, "
            f"каждый по 150$, итого: <b>{official_amount:.0f}$</b>\n"
            f"Остаток: <b>{remainder:.2f}$</b>.\n\n"
        )
    else:
        result_text += f"Выводов за сегодня нет.\nОстаток: <b>{remainder:.2f}$</b>.\n\n"
    
    if remainder >= 150:
        # Формируем список для разбивки (150, 150, ... остаток)
        breakdown_parts = [150] * additional_withdrawals + [final_remainder]
        breakdown_str = ", ".join([f"{p}" if isinstance(p, int) else f"{p:.2f}" for p in breakdown_parts])
        
        result_text += (
            f"Остаток {remainder:.2f}$ можно отделить как ({breakdown_str})\n\n"
            f"{additional_withdrawals_amount:.0f}$ равносильно {additional_withdrawals} вывод{'ам' if additional_withdrawals in [2,3,4] else 'у' if additional_withdrawals == 1 else 'ам'} "
            f"и остаток {final_remainder:.2f}$ переносим на следующий день.\n\n"
            f"<b>Общий вывод за сегодня: {total_withdrawals_today}.</b>"
        )
    elif remainder > 0:
        result_text += f"Остаток {remainder:.2f}$ переносим на следующий день )"
    else:
        result_text += f"Остатка нет."
    
    # Получаем ID сообщения для редактирования
    state_data = await state.get_data()
    calc_message_id = state_data.get("calc_message_id")
    is_editing = state_data.get("is_editing", False)
    edit_calc_index = state_data.get("edit_calc_index")
    
    # Сохраняем или обновляем результат расчета
    if is_editing and edit_calc_index is not None:
        # Обновляем существующий расчет
        update_calculation_full(callback.from_user.id, edit_calc_index, result_text, date, total_withdrawals_today)
        calc_index = edit_calc_index
    else:
        # Создаем новый расчет
        calc_index = save_calculation(callback.from_user.id, result_text, date, total_withdrawals_today)
    
    # Вычисляем страницу для отображения
    calculations = get_user_calculations(callback.from_user.id)
    if calculations:
        total = len(calculations)
        page = total - calc_index  # Инвертируем (последний = страница 1)
        page_text, keyboard, total = format_calculation_page(callback.from_user.id, page=page)
        
        # Редактируем существующее сообщение с результатом
        try:
            await callback.message.bot.edit_message_text(
                chat_id=callback.message.chat.id,
                message_id=calc_message_id,
                text=page_text,
                reply_markup=keyboard,
                parse_mode="HTML"
            )
        except:
            # Если не удалось отредактировать, редактируем текущее
            try:
                await callback.message.edit_text(
                    page_text,
                    reply_markup=keyboard,
                    parse_mode="HTML"
                )
            except:
                await callback.message.answer(
                    page_text,
                    reply_markup=keyboard,
                    parse_mode="HTML"
                )
    
    await state.clear()
    await callback.answer()

# Шаг 6: Обработка выбора "Да" для остатка прошлого дня
@dp.callback_query(lambda c: c.data == "calc_remainder_yes")
async def process_yes_remainder(callback: types.CallbackQuery, state: FSMContext):
    await state.set_state(CalculatorStates.waiting_for_previous_remainder_amount)
    
    # Получаем данные для отображения
    state_data = await state.get_data()
    amount_som = state_data.get("amount_som", 0)
    date = state_data.get("date", "")
    dollar_rate = state_data.get("dollar_rate", 0)
    withdrawals_count = state_data.get("withdrawals_count", 0)
    
    await callback.message.edit_text(
        f"💼 Посчитать сумму\n\n"
        f"✅ Сумма сохранена: <b>{amount_som:,.0f}</b> сом\n\n"
        f"✅ Дата сохранена: <b>{date}</b>\n\n"
        f"✅ Курс сохранен: <b>{dollar_rate}</b>\n\n"
        f"✅ Количество выводов сохранено: <b>{withdrawals_count}</b>\n\n"
        f"💰 Введите остаток с прошлого дня в <b>долларах</b>:\n\n"
        f"<i>Например: 58</i>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Назад", callback_data="calc_back_remainder_choice")]
        ]),
        parse_mode="HTML"
    )
    await callback.answer()

# Шаг 7: Обработка ввода остатка прошлого дня
@dp.message(CalculatorStates.waiting_for_previous_remainder_amount)
async def process_previous_remainder(message: types.Message, state: FSMContext):
    try:
        previous_remainder = float(message.text.strip().replace(',', '.').replace(' ', ''))
        if previous_remainder < 0:
            raise ValueError()
        
        data = await state.get_data()
        
        amount_som = data.get("amount_som")
        date = data.get("date")
        dollar_rate = data.get("dollar_rate")
        withdrawals_count = data.get("withdrawals_count")
        
        # Расчет суммы в долларах (используем точное значение без округления для расчетов)
        amount_dollar = amount_som / dollar_rate
        total_amount = amount_dollar + previous_remainder
        
        # Официальные выводы
        official_withdrawals = withdrawals_count * 150
        remainder_after_official = total_amount - official_withdrawals
        
        # Расчет дополнительных выводов из остатка (используем точное вычисление для избежания ошибок округления)
        if remainder_after_official >= 150:
            additional_withdrawals = int(remainder_after_official // 150)
            additional_withdrawals_amount = additional_withdrawals * 150
            # Вычисляем остаток через вычитание для точности
            final_remainder = remainder_after_official - additional_withdrawals_amount
        else:
            additional_withdrawals = 0
            final_remainder = remainder_after_official
        
        # Округляем final_remainder до 2 знаков после запятой для корректного отображения
        final_remainder = round(final_remainder, 2)
        
        total_withdrawals_today = withdrawals_count + additional_withdrawals
        
        result_text = (
            f"📊 <b>Общая сумма за {date}:</b>\n\n"
            f"{amount_som:,.0f} сом.\n\n"
            f"Доллар показывает по {format_dollar_rate(dollar_rate)}, значит в долларах это будет: <b>{amount_dollar:.2f}$</b>\n"
            f"+ вчерашний остаток <b>{previous_remainder:.2f}$</b>.\n\n"
            f"<b>Итого: {total_amount:.2f}$</b>\n"
            f"{'─' * 20}\n\n"
        )
        
        # Формируем информацию о выводе
        if withdrawals_count > 0:
            official_amount = withdrawals_count * 150
            result_text += (
                f"За сегодня {withdrawals_count} вывод{'а' if withdrawals_count in [2,3,4] else '' if withdrawals_count == 1 else 'ов'}, "
                f"каждый по 150$, итого: <b>{official_amount:.0f}$</b>\n"
                f"Остаток: <b>{remainder_after_official:.2f}$</b>.\n\n"
            )
        else:
            result_text += f"Выводов за сегодня нет.\nОстаток: <b>{remainder_after_official:.2f}$</b>.\n\n"
        
        if remainder_after_official >= 150:
            # Формируем список для разбивки (150, 150, ... остаток)
            breakdown_parts = [150] * additional_withdrawals + [final_remainder]
            breakdown_str = ", ".join([f"{p}" if isinstance(p, int) else f"{p:.2f}" for p in breakdown_parts])
            
            result_text += (
                f"Остаток {remainder_after_official:.2f}$ можно отделить как ({breakdown_str})\n\n"
                f"{additional_withdrawals_amount:.0f}$ равносильно {additional_withdrawals} вывод{'ам' if additional_withdrawals in [2,3,4] else 'у' if additional_withdrawals == 1 else 'ам'} "
                f"и остаток {final_remainder:.2f}$ переносим на следующий день.\n\n"
                f"<b>Общий вывод за сегодня: {total_withdrawals_today}.</b>"
            )
        elif remainder_after_official > 0:
            result_text += f"Остаток {final_remainder:.2f}$ переносим на следующий день )"
        else:
            result_text += f"Остатка нет."
        
        # Получаем ID сообщения для редактирования
        state_data = await state.get_data()
        calc_message_id = state_data.get("calc_message_id")
        is_editing = state_data.get("is_editing", False)
        edit_calc_index = state_data.get("edit_calc_index")
        
        # Сохраняем или обновляем результат расчета
        if is_editing and edit_calc_index is not None:
            # Обновляем существующий расчет
            update_calculation_full(message.from_user.id, edit_calc_index, result_text, date, total_withdrawals_today)
            calc_index = edit_calc_index
        else:
            # Создаем новый расчет
            calc_index = save_calculation(message.from_user.id, result_text, date, total_withdrawals_today)
        
        # Вычисляем страницу для отображения
        calculations = get_user_calculations(message.from_user.id)
        if calculations:
            total = len(calculations)
            page = total - calc_index  # Инвертируем (последний = страница 1)
            page_text, keyboard, total = format_calculation_page(message.from_user.id, page=page)
        
            # Редактируем существующее сообщение с результатом
            try:
                await message.bot.edit_message_text(
                    chat_id=message.chat.id,
                    message_id=calc_message_id,
                    text=page_text,
                    reply_markup=keyboard,
                    parse_mode="HTML"
                )
            except:
                # Если не удалось отредактировать, редактируем текущее
                try:
                    await message.edit_text(
                        page_text,
                        reply_markup=keyboard,
                        parse_mode="HTML"
                    )
                except:
                    await message.answer(
                        page_text,
                        reply_markup=keyboard,
                        parse_mode="HTML"
                    )
        
        await message.delete()
        await state.clear()
    except (ValueError, AttributeError):
        sent_msg = await message.answer(
            "❌ Неверный формат! Введите число.\n\n"
            "<i>Например: 58 или 58.5</i>",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔙 Назад", callback_data="calc_back_remainder_choice")]
            ]),
            parse_mode="HTML"
        )
        await message.delete()
        await asyncio.sleep(3)
        try:
            await sent_msg.delete()
        except:
            pass

# Обработчики кнопок "Назад" для калькулятора
@dp.callback_query(lambda c: c.data == "calc_back_amount")
async def calc_back_to_amount(callback: types.CallbackQuery, state: FSMContext):
    await state.set_state(CalculatorStates.waiting_for_amount_som)
    data = await state.get_data()
    calc_message_id = data.get("calc_message_id")
    
    # Проверяем режим редактирования
    is_editing = data.get("is_editing", False)
    title, back_text, back_callback = get_calc_ui_elements(data)
    if not back_callback:
        back_callback = "back_to_main"
        back_text = "🔙 Назад в меню"
    
    try:
        await callback.message.bot.edit_message_text(
            chat_id=callback.message.chat.id,
            message_id=calc_message_id,
            text=(
                f"{title}"
                "Введите общую сумму в <b>сомах</b>:\n\n"
                "<i>Например: 57250</i>"
            ),
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text=back_text, callback_data=back_callback)]
            ]),
            parse_mode="HTML"
        )
    except:
        await callback.message.edit_text(
            f"{title}"
            "Введите общую сумму в <b>сомах</b>:\n\n"
            "<i>Например: 57250</i>",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text=back_text, callback_data=back_callback)]
            ]),
            parse_mode="HTML"
        )
    await callback.answer()

@dp.callback_query(lambda c: c.data == "calc_back_date")
async def calc_back_to_date(callback: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    amount_som = data.get("amount_som", 0)
    calc_message_id = data.get("calc_message_id")
    await state.set_state(CalculatorStates.waiting_for_date)
    today = datetime.now().strftime("%d.%m.%Y")
    
    # Проверяем режим редактирования
    is_editing = data.get("is_editing", False)
    title, back_text, back_callback = get_calc_ui_elements(data)
    if not back_callback:
        back_callback = "calc_back_amount"
    
    try:
        await callback.message.bot.edit_message_text(
            chat_id=callback.message.chat.id,
            message_id=calc_message_id,
            text=(
                f"{title}"
                f"✅ Сумма сохранена: <b>{amount_som:,.0f}</b> сом\n\n"
                f"📅 Введите дату:\n\n"
                f"<i>Формат: ДД.ММ.ГГГГ</i>\n"
                f"<i>Пример: {today}</i>"
            ),
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text=back_text, callback_data=back_callback)]
            ]),
            parse_mode="HTML"
        )
    except:
        await callback.message.edit_text(
            f"{title}"
            f"✅ Сумма сохранена: <b>{amount_som:,.0f}</b> сом\n\n"
            f"📅 Введите дату:\n\n"
            f"<i>Формат: ДД.ММ.ГГГГ</i>\n"
            f"<i>Пример: {today}</i>",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text=back_text, callback_data=back_callback)]
            ]),
            parse_mode="HTML"
        )
    await callback.answer()

@dp.callback_query(lambda c: c.data == "calc_back_rate")
async def calc_back_to_rate(callback: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    amount_som = data.get("amount_som", 0)
    date = data.get("date", "")
    calc_message_id = data.get("calc_message_id")
    await state.set_state(CalculatorStates.waiting_for_dollar_rate)
    
    # Проверяем режим редактирования
    is_editing = data.get("is_editing", False)
    title, back_text, back_callback = get_calc_ui_elements(data)
    if not back_callback:
        back_callback = "calc_back_date"
    
    try:
        await callback.message.bot.edit_message_text(
            chat_id=callback.message.chat.id,
            message_id=calc_message_id,
            text=(
                f"{title}"
                f"✅ Сумма сохранена: <b>{amount_som:,.0f}</b> сом\n\n"
                f"✅ Дата сохранена: <b>{date}</b>\n\n"
                f"💵 Введите курс доллара:\n\n"
                f"<i>Например: 87</i>"
            ),
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text=back_text, callback_data=back_callback)]
            ]),
            parse_mode="HTML"
        )
    except:
        await callback.message.edit_text(
            f"{title}"
            f"✅ Дата сохранена: <b>{date}</b>\n\n"
            f"💵 Введите курс доллара:\n\n"
            f"<i>Например: 87</i>",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text=back_text, callback_data=back_callback)]
            ]),
            parse_mode="HTML"
        )
    await callback.answer()

@dp.callback_query(lambda c: c.data == "calc_back_withdrawals")
async def calc_back_to_withdrawals(callback: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    dollar_rate = data.get("dollar_rate", 0)
    amount_som = data.get("amount_som", 0)
    date = data.get("date", "")
    calc_message_id = data.get("calc_message_id")
    await state.set_state(CalculatorStates.waiting_for_withdrawals_count)
    
    # Проверяем режим редактирования
    is_editing = data.get("is_editing", False)
    title, back_text, back_callback = get_calc_ui_elements(data)
    if not back_callback:
        back_callback = "calc_back_rate"
    
    try:
        await callback.message.bot.edit_message_text(
            chat_id=callback.message.chat.id,
            message_id=calc_message_id,
            text=(
                f"{title}"
                f"✅ Сумма сохранена: <b>{amount_som:,.0f}</b> сом\n\n"
                f"✅ Дата сохранена: <b>{date}</b>\n\n"
                f"✅ Курс сохранен: <b>{dollar_rate}</b>\n\n"
                f"💰 Введите количество выводов за сегодня:\n\n"
                f"<i>Например: 4</i>"
            ),
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text=back_text, callback_data=back_callback)]
            ]),
            parse_mode="HTML"
        )
    except:
        await callback.message.edit_text(
            f"{title}"
            f"✅ Курс сохранен: <b>{dollar_rate}</b>\n\n"
            f"💰 Введите количество выводов за сегодня:\n\n"
            f"<i>Например: 4</i>",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text=back_text, callback_data=back_callback)]
            ]),
            parse_mode="HTML"
        )
    await callback.answer()

@dp.callback_query(lambda c: c.data == "calc_back_remainder_choice")
async def calc_back_to_remainder_choice(callback: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    withdrawals_count = data.get("withdrawals_count", 0)
    amount_som = data.get("amount_som", 0)
    date = data.get("date", "")
    dollar_rate = data.get("dollar_rate", 0)
    calc_message_id = data.get("calc_message_id")
    await state.set_state(CalculatorStates.waiting_for_previous_remainder_choice)
    
    # Проверяем режим редактирования
    is_editing = data.get("is_editing", False)
    title, back_text, back_callback = get_calc_ui_elements(data)
    if not back_callback:
        back_callback = "calc_back_withdrawals"
    
    try:
        await callback.message.bot.edit_message_text(
            chat_id=callback.message.chat.id,
            message_id=calc_message_id,
            text=(
                f"{title}"
                f"✅ Сумма сохранена: <b>{amount_som:,.0f}</b> сом\n\n"
                f"✅ Дата сохранена: <b>{date}</b>\n\n"
                f"✅ Курс сохранен: <b>{dollar_rate}</b>\n\n"
                f"✅ Количество выводов сохранено: <b>{withdrawals_count}</b>\n\n"
                f"❓ Есть ли остаток с прошлого дня?"
            ),
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [
                    InlineKeyboardButton(text="✅ Да", callback_data="calc_remainder_yes"),
                    InlineKeyboardButton(text="❌ Нет", callback_data="calc_remainder_no")
                ],
                [InlineKeyboardButton(text=back_text, callback_data=back_callback)]
            ]),
            parse_mode="HTML"
        )
    except:
        await callback.message.edit_text(
            f"{title}"
            f"✅ Количество выводов сохранено: <b>{withdrawals_count}</b>\n\n"
            f"❓ Есть ли остаток с прошлого дня?",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [
                    InlineKeyboardButton(text="✅ Да", callback_data="calc_remainder_yes"),
                    InlineKeyboardButton(text="❌ Нет", callback_data="calc_remainder_no")
                ],
                [InlineKeyboardButton(text=back_text, callback_data=back_callback)]
            ]),
            parse_mode="HTML"
        )
    await callback.answer()

# Обработка создания нового расчета
@dp.callback_query(lambda c: c.data == "calc_new")
async def calc_new(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await state.set_state(CalculatorStates.waiting_for_amount_som)
    
    await callback.message.edit_text(
        "💼 Посчитать сумму\n\n"
        "Введите общую сумму в <b>сомах</b>:\n\n"
        "<i>Например: 57250</i>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Назад в меню", callback_data="back_to_main")]
        ]),
        parse_mode="HTML"
    )
    await state.update_data(calc_message_id=callback.message.message_id)
    await callback.answer()

# Обработка копирования текста расчета (копируем текущий расчет)
@dp.callback_query(lambda c: c.data and c.data.startswith("calc_copy_"))
async def calc_copy_text(callback: types.CallbackQuery):
    try:
        calc_index = int(callback.data.split("_")[-1])
        calculations = get_user_calculations(callback.from_user.id)
        
        if calculations and 0 <= calc_index < len(calculations):
            # Получаем чистый текст без HTML тегов
            calc_text = calculations[calc_index]["text"]
            clean_text = strip_html(calc_text)
            
            # Отправляем текст в формате <pre>, который в мобильных приложениях
            # Telegram можно скопировать одним тапом (как при выборе Copy)
            # Используем только чистый текст без дополнительных элементов
            copy_message = await callback.message.answer(
                f"<pre>{escape(clean_text)}</pre>",
                parse_mode="HTML"
            )
            
            # Показываем минимальное уведомление
            await callback.answer("✅ Тапните на текст для копирования", show_alert=False)
            
            # Автоматически удаляем сообщение через 3 секунды, чтобы не засорять чат
            await asyncio.sleep(3)
            try:
                await copy_message.delete()
            except:
                pass
        else:
            await callback.answer("❌ Расчет не найден", show_alert=True)
    except Exception as e:
        await callback.answer(f"❌ Ошибка при копировании: {str(e)}", show_alert=True)

# Обработка редактирования расчета
@dp.callback_query(lambda c: c.data and c.data.startswith("calc_edit_") and c.data != "calc_edit_confirm" and c.data != "calc_edit_cancel")
async def calc_edit(callback: types.CallbackQuery, state: FSMContext):
    try:
        calc_index = int(callback.data.split("_")[-1])
        calculations = get_user_calculations(callback.from_user.id)
        
        if calculations and 0 <= calc_index < len(calculations):
            # Вычисляем текущую страницу (последний = страница 1)
            total = len(calculations)
            current_page = total - calc_index
            
            # Сохраняем индекс расчета и текущую страницу в состоянии
            await state.update_data(
                edit_calc_index=calc_index,
                calc_edit_page=current_page
            )
            await state.set_state(CalculatorStates.waiting_for_edit_confirmation)
            
            # Показываем текущий текст расчета
            current_text = strip_html(calculations[calc_index]["text"])
            
            await callback.message.edit_text(
                "✏️ <b>Редактирование расчета</b>\n\n"
                "Вы уверены, что хотите отредактировать этот расчет?\n\n"
                "После редактирования старый текст будет заменен новым.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [
                        InlineKeyboardButton(text="✅ Да", callback_data="calc_edit_confirm"),
                        InlineKeyboardButton(text="❌ Нет", callback_data="calc_edit_cancel")
                    ]
                ]),
                parse_mode="HTML"
            )
            await callback.answer()
        else:
            await callback.answer("❌ Расчет не найден", show_alert=True)
    except Exception as e:
        await callback.answer(f"❌ Ошибка при редактировании: {str(e)}", show_alert=True)

# Обработка подтверждения редактирования
@dp.callback_query(lambda c: c.data == "calc_edit_confirm")
async def calc_edit_confirm(callback: types.CallbackQuery, state: FSMContext):
    # Начинаем процесс редактирования с ввода суммы (как при создании нового)
    await state.set_state(CalculatorStates.waiting_for_amount_som)
    
    state_data = await state.get_data()
    calc_index = state_data.get("edit_calc_index")
    calculations = get_user_calculations(callback.from_user.id)
    
    if calc_index is not None and calculations and 0 <= calc_index < len(calculations):
        # Сохраняем индекс для обновления (а не создания нового)
        await state.update_data(
            edit_calc_index=calc_index,
            is_editing=True  # Флаг что мы редактируем, а не создаем новый
        )
        
        await callback.message.edit_text(
            "✏️ <b>Редактирование расчета</b>\n\n"
            "Введите общую сумму в <b>сомах</b>:\n\n"
            "<i>Например: 57250</i>",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔙 Отмена", callback_data="calc_edit_cancel")]
            ]),
            parse_mode="HTML"
        )
        await state.update_data(calc_message_id=callback.message.message_id)
        await callback.answer()
    else:
        await callback.answer("❌ Ошибка: расчет не найден", show_alert=True)
        await state.clear()

# Обработка отмены редактирования
@dp.callback_query(lambda c: c.data == "calc_edit_cancel")
async def calc_edit_cancel(callback: types.CallbackQuery, state: FSMContext):
    try:
        # Получаем сохраненную страницу перед очисткой state
        state_data = await state.get_data()
        saved_page = state_data.get("calc_edit_page", 1)
        
        # Очищаем состояние
        await state.clear()
        
        # Возвращаемся на сохраненную страницу
        calculations = get_user_calculations(callback.from_user.id)
        
        if calculations:
            # Проверяем, что страница существует
            if saved_page < 1 or saved_page > len(calculations):
                saved_page = 1
            
            page_text, keyboard, total = format_calculation_page(callback.from_user.id, page=saved_page)
            
            try:
                await callback.message.edit_text(
                    page_text,
                    reply_markup=keyboard,
                    parse_mode="HTML"
                )
            except Exception as edit_error:
                # Обрабатываем ошибку "message is not modified"
                error_str = str(edit_error).lower()
                if "message is not modified" not in error_str and "bad request" not in error_str:
                    try:
                        await callback.message.answer(
                            page_text,
                            reply_markup=keyboard,
                            parse_mode="HTML"
                        )
                    except:
                        pass
        else:
            await callback.message.edit_text(
                "💼 Посчитать сумму\n\n"
                "Введите общую сумму в <b>сомах</b>:\n\n"
                "<i>Например: 57250</i>",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="🔙 Назад в меню", callback_data="back_to_main")]
                ]),
                parse_mode="HTML"
            )
        
        await callback.answer("❌ Редактирование отменено", show_alert=False)
    except Exception as e:
        await callback.answer(f"❌ Ошибка: {str(e)}", show_alert=True)

# Обработка ввода нового текста для редактирования
@dp.message(CalculatorStates.waiting_for_edit_text)
async def process_edit_text(message: types.Message, state: FSMContext):
    try:
        state_data = await state.get_data()
        calc_index = state_data.get("edit_calc_index")
        
        if calc_index is not None:
            new_text = message.text
            
            # Обновляем расчет по индексу
            if update_calculation(message.from_user.id, calc_index, new_text):
                await message.answer(
                    "✅ Расчет успешно отредактирован!",
                    parse_mode="HTML"
                )
                
                # Вычисляем страницу для отображения (последний = страница 1)
                calculations = get_user_calculations(message.from_user.id)
                if calculations:
                    total = len(calculations)
                    page = total - calc_index  # Инвертируем
                    
                    page_text, keyboard, total = format_calculation_page(message.from_user.id, page=page)
                    
                    try:
                        # Пытаемся отредактировать предыдущее сообщение
                        await message.bot.edit_message_text(
                            chat_id=message.chat.id,
                            message_id=message.message_id - 1,
                            text=page_text,
                            reply_markup=keyboard,
                            parse_mode="HTML"
                        )
                    except:
                        # Если не получилось, отправляем новое сообщение
                        await message.answer(
                            page_text,
                            reply_markup=keyboard,
                            parse_mode="HTML"
                        )
            else:
                await message.answer("❌ Ошибка при обновлении расчета")
        
        await message.delete()
        await state.clear()
    except Exception as e:
        await message.answer(f"❌ Ошибка: {str(e)}")
        await state.clear()

# Обработка навигации по страницам
@dp.callback_query(lambda c: c.data and (c.data.startswith("calc_page_") or c.data.startswith("calc_page_current_")))
async def calc_page_navigation(callback: types.CallbackQuery):
    try:
        # Определяем текущую страницу из сообщения
        calculations = get_user_calculations(callback.from_user.id)
        if not calculations:
            await callback.answer("❌ Расчеты не найдены", show_alert=True)
            return
        
        # Извлекаем индекс из callback_data
        if callback.data.startswith("calc_page_current_"):
            # Если кликнули на текущую страницу
            calc_index = int(callback.data.split("_")[-1])
            total = len(calculations)
            page = total - calc_index
            
            await callback.answer(f"📍 Вы уже находитесь на странице {page}", show_alert=True)
            return
        
        calc_index = int(callback.data.split("_")[-1])
        
        if 0 <= calc_index < len(calculations):
            total = len(calculations)
            # Вычисляем номер страницы (последний = страница 1)
            page = total - calc_index
            
            page_text, keyboard, total = format_calculation_page(callback.from_user.id, page=page)
            # Убираем кнопку "Создать новый расчет" из клавиатуры, так как она уже есть в create_calculation_keyboard
            
            await callback.message.edit_text(
                page_text,
                reply_markup=keyboard,
                parse_mode="HTML"
            )
            await callback.answer()
        else:
            await callback.answer("❌ Страница не найдена", show_alert=True)
    except Exception as e:
        await callback.answer(f"❌ Ошибка: {str(e)}", show_alert=True)

# Обработка удаления расчета
@dp.callback_query(lambda c: c.data and c.data.startswith("calc_delete_") and not c.data.startswith("calc_delete_confirm") and not c.data.startswith("calc_delete_cancel"))
async def calc_delete(callback: types.CallbackQuery, state: FSMContext):
    try:
        calc_index = int(callback.data.split("_")[-1])
        calculations = get_user_calculations(callback.from_user.id)
        
        if calculations and 0 <= calc_index < len(calculations):
            # Сохраняем индекс для удаления
            await state.update_data(delete_calc_index=calc_index)
            await state.set_state(CalculatorStates.waiting_for_edit_confirmation)  # Используем то же состояние
            
            await callback.message.edit_text(
                "🗑️ <b>Удаление расчета</b>\n\n"
                "Вы уверены, что хотите удалить этот расчет?\n\n"
                "⚠️ Это действие нельзя отменить!",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [
                        InlineKeyboardButton(text="✅ Да, удалить", callback_data="calc_delete_confirm"),
                        InlineKeyboardButton(text="❌ Нет", callback_data="calc_delete_cancel")
                    ]
                ]),
                parse_mode="HTML"
            )
            await callback.answer()
        else:
            await callback.answer("❌ Расчет не найден", show_alert=True)
    except Exception as e:
        await callback.answer(f"❌ Ошибка: {str(e)}", show_alert=True)

# Обработка подтверждения удаления
@dp.callback_query(lambda c: c.data == "calc_delete_confirm")
async def calc_delete_confirm(callback: types.CallbackQuery, state: FSMContext):
    try:
        state_data = await state.get_data()
        calc_index = state_data.get("delete_calc_index")
        
        if calc_index is None:
            await callback.answer("❌ Ошибка: индекс расчета не найден в памяти. Попробуйте еще раз.", show_alert=True)
            await state.clear()
            return
        
        global CALCULATIONS
        load_data()
        
        user_id_str = str(callback.from_user.id)
        
        # Проверяем, что расчет существует
        if user_id_str not in CALCULATIONS:
            await callback.answer("❌ Расчеты не найдены", show_alert=True)
            await state.clear()
            return
        
        # Получаем видимые расчеты для проверки индекса
        visible_calculations = get_user_calculations(callback.from_user.id, include_hidden=False)
        
        if calc_index < 0 or calc_index >= len(visible_calculations):
            await callback.answer("❌ Ошибка: расчет с таким индексом не найден", show_alert=True)
            await state.clear()
            return
        
        # Получаем расчет из видимых для поиска во всех расчетах
        target_calc = visible_calculations[calc_index]
        target_date = target_calc.get("date")
        target_text = target_calc.get("text")
        
        # Ищем этот расчет во всех расчетах (включая скрытые) и помечаем как скрытый
        all_calculations = CALCULATIONS[user_id_str]
        found = False
        for calc in all_calculations:
            if (calc.get("date") == target_date and 
                calc.get("text") == target_text and 
                not calc.get("hidden", False)):
                calc["hidden"] = True
                calc["hidden_at"] = datetime.now().isoformat()
                found = True
                break
        
        if not found:
            await callback.answer("❌ Ошибка: расчет не найден", show_alert=True)
            await state.clear()
            return
        
        save_data()
        
        await callback.answer("✅ Расчет удален")
        
        # Показываем страницу 1 (последний расчет) или новый расчет, если список пуст
        calculations = get_user_calculations(callback.from_user.id)
        
        if calculations:
            page_text, keyboard, total = format_calculation_page(callback.from_user.id, page=1)
            
            await callback.message.edit_text(
                page_text,
                reply_markup=keyboard,
                parse_mode="HTML"
            )
        else:
            # Если нет расчетов, показываем форму создания нового
            await callback.message.edit_text(
                "💼 Посчитать сумму\n\n"
                "Введите общую сумму в <b>сомах</b>:\n\n"
                "<i>Например: 57250</i>",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="🔙 Назад в меню", callback_data="back_to_main")]
                ]),
                parse_mode="HTML"
            )
        
        await state.clear()
    except Exception as e:
        await callback.answer(f"❌ Ошибка: {str(e)}", show_alert=True)
        await state.clear()

# Обработка отмены удаления
@dp.callback_query(lambda c: c.data == "calc_delete_cancel")
async def calc_delete_cancel(callback: types.CallbackQuery, state: FSMContext):
    # Получаем данные до очистки состояния
    state_data = await state.get_data()
    calc_index = state_data.get("delete_calc_index")
    await state.clear()
    
    # Возвращаемся к текущей странице
    
    calculations = get_user_calculations(callback.from_user.id)
    
    if calculations and calc_index is not None and 0 <= calc_index < len(calculations):
        total = len(calculations)
        page = total - calc_index
        
        page_text, keyboard, total = format_calculation_page(callback.from_user.id, page=page)
        
        await callback.message.edit_text(
            page_text,
            reply_markup=keyboard,
            parse_mode="HTML"
        )
    else:
        # Если не удалось определить страницу, показываем страницу 1
        if calculations:
            page_text, keyboard, total = format_calculation_page(callback.from_user.id, page=1)
            
            await callback.message.edit_text(
                page_text,
                reply_markup=keyboard,
                parse_mode="HTML"
            )
    
    await callback.answer()

# Обработка навигации по страницам объявлений о выплатах
@dp.callback_query(lambda c: c.data and (c.data.startswith("wd_page_") or c.data.startswith("wd_page_current_")))
async def wd_page_navigation(callback: types.CallbackQuery, state: FSMContext):
    try:
        # Проверяем флаг для показа alert об успешном сохранении
        state_data = await state.get_data()
        show_alert = state_data.get("show_success_alert", False)
        if show_alert:
            await state.update_data(show_success_alert=False)  # Сбрасываем флаг
        
        announcements = get_user_withdrawals_announcements(callback.from_user.id)
        if not announcements:
            if show_alert:
                await callback.answer("✅ Количество выводов успешно изменено!", show_alert=True)
            else:
                await callback.answer("❌ Объявления не найдены", show_alert=True)
            return
        
        if callback.data.startswith("wd_page_current_"):
            announcement_index = int(callback.data.split("_")[-1])
            total = len(announcements)
            page = total - announcement_index
            if show_alert:
                await callback.answer("✅ Количество выводов успешно изменено!", show_alert=True)
            else:
                await callback.answer(f"📍 Вы уже находитесь на странице {page}", show_alert=True)
            return
        
        announcement_index = int(callback.data.split("_")[-1])
        
        if 0 <= announcement_index < len(announcements):
            total = len(announcements)
            page = total - announcement_index
            
            # Сохраняем текущую страницу в state
            await state.update_data(last_withdrawal_page=page)
            
            # При навигации не показываем правила (они уже были показаны при первом входе)
            page_text, keyboard, total = format_withdrawal_announcement_page(callback.from_user.id, page=page, include_rules=False)
            
            await callback.message.edit_text(
                page_text,
                reply_markup=keyboard,
                parse_mode="HTML"
            )
            
            # Показываем alert, если было сохранение
            if show_alert:
                await callback.answer("✅ Количество выводов успешно изменено!", show_alert=True)
            else:
                await callback.answer()
        else:
            if show_alert:
                await callback.answer("✅ Количество выводов успешно изменено!", show_alert=True)
            else:
                await callback.answer("❌ Страница не найдена", show_alert=True)
    except Exception as e:
        await callback.answer(f"❌ Ошибка: {str(e)}", show_alert=True)

# Обработка кнопки "Изменить (удалить) выводы" - открывает страницы отдельных выводов
@dp.callback_query(lambda c: c.data == "wd_edit_items")
async def wd_edit_items_open(callback: types.CallbackQuery, state: FSMContext):
    """Открывает страницы отдельных выводов для редактирования или удаления"""
    try:
        # Получаем все отдельные выводы
        all_items = get_all_withdrawal_items(callback.from_user.id)
        
        if not all_items:
            await callback.answer("❌ Нет выводов для редактирования", show_alert=True)
            return
        
        # Сохраняем ID сообщения с объявлением для возврата
        state_data = await state.get_data()
        announcement_message_id = state_data.get("withdrawal_announcement_message_id")
        await state.update_data(
            wd_announcement_message_id=announcement_message_id,
            last_withdrawal_item_page=1
        )
        
        # Показываем страницу 1 (последний вывод)
        page_text, keyboard, total = format_withdrawal_item_page(callback.from_user.id, page=1)
        
        await callback.message.edit_text(
            page_text,
            reply_markup=keyboard,
            parse_mode="HTML"
        )
        await callback.answer()
    except Exception as e:
        await callback.answer(f"❌ Ошибка: {str(e)}", show_alert=True)

# Обработка редактирования выводов в объявлении - подтверждение (старая логика редактирования общего количества)
@dp.callback_query(lambda c: c.data and c.data.startswith("wd_edit_") and not c.data.startswith("wd_edit_confirm") and c.data != "wd_edit_cancel" and c.data != "wd_edit_items")
async def wd_edit_withdrawals_confirm(callback: types.CallbackQuery, state: FSMContext):
    try:
        # Проверяем флаг для показа alert об успешном сохранении
        state_data = await state.get_data()
        show_alert = state_data.get("show_success_alert", False)
        if show_alert:
            await state.update_data(show_success_alert=False)  # Сбрасываем флаг
            await callback.answer("✅ Количество выводов успешно изменено!", show_alert=True)
            return
        
        announcement_index = int(callback.data.split("_")[-1])
        announcements = get_user_withdrawals_announcements(callback.from_user.id)
        
        if announcements and 0 <= announcement_index < len(announcements):
            announcement = announcements[announcement_index]
            current_total = announcement.get("total_withdrawals", 0)
            
            # Вычисляем номер страницы (последний = страница 1)
            total = len(announcements)
            page = total - announcement_index
            
            # Сохраняем индекс объявления, текущую страницу и ID исходного сообщения
            await state.update_data(
                wd_edit_index=announcement_index,
                wd_edit_page=page,
                wd_original_message_id=callback.message.message_id,  # Сохраняем ID исходного сообщения с объявлением
                last_withdrawal_page=page  # Сохраняем текущую страницу для навигации
            )
            
            # Показываем подтверждение (редактируем текущее сообщение)
            await callback.message.edit_text(
                "⚠️ <b>Подтверждение изменения</b>\n\n"
                f"Текущее количество выводов: <b>{current_total}</b>\n\n"
                "Вы уверены, что хотите изменить количество выводов?",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [
                        InlineKeyboardButton(text="✅ Да", callback_data=f"wd_edit_confirm_{announcement_index}"),
                        InlineKeyboardButton(text="❌ Нет", callback_data="wd_edit_cancel")
                    ]
                ]),
                parse_mode="HTML"
            )
            await callback.answer()
        else:
            await callback.answer("❌ Объявление не найдено", show_alert=True)
    except Exception as e:
        await callback.answer(f"❌ Ошибка: {str(e)}", show_alert=True)

# Обработка подтвержденного редактирования выводов
@dp.callback_query(lambda c: c.data and c.data.startswith("wd_edit_confirm_"))
async def wd_edit_withdrawals(callback: types.CallbackQuery, state: FSMContext):
    try:
        announcement_index = int(callback.data.split("_")[-1])
        announcements = get_user_withdrawals_announcements(callback.from_user.id)
        
        if announcements and 0 <= announcement_index < len(announcements):
            announcement = announcements[announcement_index]
            current_total = announcement.get("total_withdrawals", 0)
            
            # Сохраняем текущую страницу, если она еще не сохранена
            state_data = await state.get_data()
            if "wd_edit_page" not in state_data:
                total = len(announcements)
                page = total - announcement_index
                await state.update_data(wd_edit_page=page, last_withdrawal_page=page)
            
            await state.set_state(CalculatorStates.waiting_for_edit_withdrawals)
            
            # Сохраняем ID сообщения для ввода, чтобы потом его удалить
            await state.update_data(wd_input_message_id=callback.message.message_id)
            
            await callback.message.edit_text(
                "✏️ <b>Изменение выводов</b>\n\n"
                f"Текущее количество выводов: <b>{current_total}</b>\n\n"
                "Введите новое количество выводов:",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="❌ Отмена", callback_data="wd_edit_cancel")]
                ]),
                parse_mode="HTML"
            )
            await callback.answer()
        else:
            await callback.answer("❌ Объявление не найдено", show_alert=True)
    except Exception as e:
        await callback.answer(f"❌ Ошибка: {str(e)}", show_alert=True)

# Обработка отмены редактирования выводов
@dp.callback_query(lambda c: c.data == "wd_edit_cancel")
async def wd_edit_cancel(callback: types.CallbackQuery, state: FSMContext):
    try:
        # Получаем сохраненные данные до очистки state
        state_data = await state.get_data()
        saved_page = state_data.get("wd_edit_page")
        
        # Если страница не сохранена, берем текущую из навигации или 1
        if saved_page is None:
            saved_page = state_data.get("last_withdrawal_page", 1)
        
        # Если страница все еще None или 0, устанавливаем 1
        if not saved_page or saved_page < 1:
            saved_page = 1
        
        original_message_id = state_data.get("wd_original_message_id")
        
        # Перезагружаем данные и восстанавливаем страницу
        announcements = get_user_withdrawals_announcements(callback.from_user.id)
        
        if announcements:
            # Возвращаемся на сохраненную страницу с обновленной информацией (без правил, т.к. они уже были показаны)
            page_text, keyboard, total = format_withdrawal_announcement_page(callback.from_user.id, page=saved_page, include_rules=False)
            
            # Сохраняем страницу для будущей навигации и очищаем данные редактирования
            await state.update_data(
                last_withdrawal_page=saved_page,
                wd_edit_index=None,
                wd_edit_page=None,
                wd_original_message_id=None,
                wd_input_message_id=None
            )
            
            # Если есть ID исходного сообщения, редактируем его, иначе текущее
            if original_message_id:
                try:
                    await callback.bot.edit_message_text(
                        chat_id=callback.from_user.id,
                        message_id=original_message_id,
                        text=page_text,
                        reply_markup=keyboard,
                        parse_mode="HTML"
                    )
                    # Если текущее сообщение не исходное, удаляем его
                    if callback.message.message_id != original_message_id:
                        try:
                            await callback.message.delete()
                        except:
                            pass
                except Exception:
                    # Если не удалось отредактировать исходное, пробуем редактировать текущее
                    try:
                        await callback.message.edit_text(
                            page_text,
                            reply_markup=keyboard,
                            parse_mode="HTML"
                        )
                    except Exception:
                        # Если и текущее не получилось, отправляем новое сообщение
                        await callback.message.answer(
                            page_text,
                            reply_markup=keyboard,
                            parse_mode="HTML"
                        )
            else:
                try:
                    await callback.message.edit_text(
                        page_text,
                        reply_markup=keyboard,
                        parse_mode="HTML"
                    )
                except Exception:
                    # Если не получилось отредактировать, отправляем новое сообщение
                    await callback.message.answer(
                        page_text,
                        reply_markup=keyboard,
                        parse_mode="HTML"
                    )
        else:
            # Очищаем данные редактирования
            await state.update_data(
                wd_edit_index=None,
                wd_edit_page=None,
                wd_original_message_id=None,
                wd_input_message_id=None
            )
            
            try:
                await callback.message.edit_text(
                    "📅 <b>Выводы по дням</b>\n\n"
                    "ℹ️ У вас пока нет объявлений о выплатах.",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_main")]
                    ]),
                    parse_mode="HTML"
                )
            except Exception:
                # Если не получилось отредактировать, отправляем новое сообщение
                await callback.message.answer(
                    "📅 <b>Выводы по дням</b>\n\n"
                    "ℹ️ У вас пока нет объявлений о выплатах.",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_main")]
                    ]),
                    parse_mode="HTML"
                )
        
        await callback.answer("❌ Изменение отменено")
    except Exception as e:
        await callback.answer(f"❌ Ошибка: {str(e)}", show_alert=True)

# Обработка ввода нового количества выводов
@dp.message(CalculatorStates.waiting_for_edit_withdrawals)
async def process_edit_withdrawals(message: types.Message, state: FSMContext):
    try:
        new_total = int(message.text.strip())
        if new_total < 0:
            raise ValueError()
        
        state_data = await state.get_data()
        announcement_index = state_data.get("wd_edit_index")
        saved_page = state_data.get("wd_edit_page", 1)
        original_message_id = state_data.get("wd_original_message_id")
        input_message_id = state_data.get("wd_input_message_id")
        
        if announcement_index is not None:
            # Обновляем объявление с новым количеством выводов
            if update_withdrawal_announcement(message.from_user.id, announcement_index, new_total):
                # Перезагружаем данные, чтобы получить обновленное объявление
                load_data()
                announcements = get_user_withdrawals_announcements(message.from_user.id)
                
                if announcements:
                    # Получаем обновленную информацию для той же страницы (без правил, т.к. они уже были показаны)
                    page_text, keyboard, total = format_withdrawal_announcement_page(message.from_user.id, page=saved_page, include_rules=False)
                    
                    # Удаляем сообщения пользователя и сообщение с формой ввода
                    try:
                        await message.delete()
                    except:
                        pass
                    
                    if input_message_id:
                        try:
                            await message.bot.delete_message(chat_id=message.chat.id, message_id=input_message_id)
                        except:
                            pass
                    
                    # Редактируем исходное сообщение с объявлением обновленными данными
                    if original_message_id:
                        try:
                            await message.bot.edit_message_text(
                                chat_id=message.chat.id,
                                message_id=original_message_id,
                                text=page_text,
                                reply_markup=keyboard,
                                parse_mode="HTML"
                            )
                            # Сохраняем флаг для показа alert при следующем взаимодействии и страницу для навигации
                            await state.update_data(
                                show_success_alert=True,
                                last_withdrawal_page=saved_page
                            )
                        except Exception as e:
                            # Если не удалось отредактировать исходное сообщение, отправляем новое
                            await message.answer(
                                page_text,
                                reply_markup=keyboard,
                                parse_mode="HTML"
                            )
                    else:
                        # Если нет ID исходного сообщения, отправляем новое
                        await message.answer(
                            page_text,
                            reply_markup=keyboard,
                            parse_mode="HTML"
                        )
                else:
                    await message.answer("❌ Объявления не найдены")
            else:
                await message.answer("❌ Ошибка при обновлении объявления")
        
        await state.clear()
    except (ValueError, AttributeError):
        sent_msg = await message.answer(
            "❌ Неверный формат! Введите целое число.\n\n"
            "<i>Например: 4</i>",
            parse_mode="HTML"
        )
        await message.delete()
        await asyncio.sleep(3)
        try:
            await sent_msg.delete()
        except:
            pass
    except Exception as e:
        await message.answer(f"❌ Ошибка: {str(e)}")
        await state.clear()

# ========== ОБРАБОТЧИКИ ОТДЕЛЬНЫХ ВЫВОДОВ ==========

# Обработка навигации по страницам отдельных выводов
@dp.callback_query(lambda c: c.data and (c.data.startswith("wd_item_page_") or c.data.startswith("wd_item_page_current_")))
async def wd_item_page_navigation(callback: types.CallbackQuery, state: FSMContext):
    try:
        all_items = get_all_withdrawal_items(callback.from_user.id)
        if not all_items:
            await callback.answer("❌ Выводы не найдены", show_alert=True)
            return
        
        if callback.data.startswith("wd_item_page_current_"):
            item_index = int(callback.data.split("_")[-1])
            total = len(all_items)
            page = total - item_index
            await callback.answer(f"📍 Вы уже находитесь на странице {page}", show_alert=True)
            return
        
        item_index_global = int(callback.data.split("_")[-1])
        
        if 0 <= item_index_global < len(all_items):
            total = len(all_items)
            page = total - item_index_global
            
            # Сохраняем текущую страницу в state
            await state.update_data(last_withdrawal_item_page=page)
            
            page_text, keyboard, total = format_withdrawal_item_page(callback.from_user.id, page=page)
            
            try:
                await callback.message.edit_text(
                    page_text,
                    reply_markup=keyboard,
                    parse_mode="HTML"
                )
            except Exception as edit_error:
                # Обрабатываем ошибку "message is not modified"
                error_str = str(edit_error).lower()
                if "message is not modified" in error_str or "bad request" in error_str:
                    # Просто отвечаем на callback, если сообщение не изменилось
                    pass
                else:
                    # Если другая ошибка, пробуем отправить новое сообщение
                    try:
                        await callback.message.answer(
                            page_text,
                            reply_markup=keyboard,
                            parse_mode="HTML"
                        )
                    except:
                        pass
            
            await callback.answer()
        else:
            await callback.answer("❌ Страница не найдена", show_alert=True)
    except Exception as e:
        await callback.answer(f"❌ Ошибка: {str(e)}", show_alert=True)

# Обработка редактирования отдельного вывода - подтверждение
@dp.callback_query(lambda c: c.data and c.data.startswith("wd_item_edit_") and not c.data.startswith("wd_item_edit_confirm") and c.data != "wd_item_edit_cancel")
async def wd_item_edit_confirm(callback: types.CallbackQuery, state: FSMContext):
    try:
        item_index_global = int(callback.data.split("_")[-1])
        all_items = get_all_withdrawal_items(callback.from_user.id)
        
        if all_items and 0 <= item_index_global < len(all_items):
            item = all_items[item_index_global]
            current_withdrawals = item.get("withdrawals", 0)
            
            # Вычисляем номер страницы
            total = len(all_items)
            page = total - item_index_global
            
            # Сохраняем индекс вывода и страницу
            await state.update_data(
                wd_item_edit_index=item_index_global,
                wd_item_edit_page=page,
                wd_item_original_message_id=callback.message.message_id,
                last_withdrawal_item_page=page
            )
            
            await state.set_state(CalculatorStates.waiting_for_edit_item_withdrawals)
            
            # Показываем подтверждение
            await callback.message.edit_text(
                "⚠️ <b>Подтверждение изменения</b>\n\n"
                f"Текущее количество выводов: <b>{current_withdrawals}</b>\n\n"
                "Вы уверены, что хотите изменить количество выводов?",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [
                        InlineKeyboardButton(text="✅ Да", callback_data=f"wd_item_edit_confirm_{item_index_global}"),
                        InlineKeyboardButton(text="❌ Нет", callback_data="wd_item_edit_cancel")
                    ]
                ]),
                parse_mode="HTML"
            )
            await callback.answer()
        else:
            await callback.answer("❌ Вывод не найден", show_alert=True)
    except Exception as e:
        await callback.answer(f"❌ Ошибка: {str(e)}", show_alert=True)

# Обработка подтвержденного редактирования отдельного вывода
@dp.callback_query(lambda c: c.data and c.data.startswith("wd_item_edit_confirm_"))
async def wd_item_edit_confirmed(callback: types.CallbackQuery, state: FSMContext):
    try:
        item_index_global = int(callback.data.split("_")[-1])
        all_items = get_all_withdrawal_items(callback.from_user.id)
        
        if all_items and 0 <= item_index_global < len(all_items):
            item = all_items[item_index_global]
            current_withdrawals = item.get("withdrawals", 0)
            
            # Сохраняем данные
            state_data = await state.get_data()
            if "wd_item_edit_page" not in state_data:
                total = len(all_items)
                page = total - item_index_global
                await state.update_data(wd_item_edit_page=page, last_withdrawal_item_page=page)
            
            await state.set_state(CalculatorStates.waiting_for_edit_item_withdrawals)
            
            # Сохраняем ID сообщения для ввода
            await state.update_data(wd_item_input_message_id=callback.message.message_id)
            
            await callback.message.edit_text(
                "✏️ <b>Изменение выводов</b>\n\n"
                f"Текущее количество выводов: <b>{current_withdrawals}</b>\n\n"
                "Введите новое количество выводов:",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="❌ Отмена", callback_data="wd_item_edit_cancel")]
                ]),
                parse_mode="HTML"
            )
            await callback.answer()
        else:
            await callback.answer("❌ Вывод не найден", show_alert=True)
    except Exception as e:
        await callback.answer(f"❌ Ошибка: {str(e)}", show_alert=True)

# Обработка отмены редактирования отдельного вывода
@dp.callback_query(lambda c: c.data == "wd_item_edit_cancel")
async def wd_item_edit_cancel(callback: types.CallbackQuery, state: FSMContext):
    try:
        state_data = await state.get_data()
        saved_page = state_data.get("wd_item_edit_page")
        
        # Если страница не сохранена, берем текущую из навигации или 1
        if saved_page is None or saved_page < 1:
            saved_page = state_data.get("last_withdrawal_item_page", 1)
        
        # Если страница все еще None или 0, устанавливаем 1
        if not saved_page or saved_page < 1:
            saved_page = 1
        
        original_message_id = state_data.get("wd_item_original_message_id")
        
        # Очищаем данные редактирования, но сохраняем страницу
        await state.update_data(
            wd_item_edit_index=None,
            wd_item_edit_page=None,
            wd_item_original_message_id=None,
            wd_item_input_message_id=None,
            last_withdrawal_item_page=saved_page
        )
        
        # Возвращаемся на сохраненную страницу вывода
        all_items = get_all_withdrawal_items(callback.from_user.id)
        
        if all_items:
            page_text, keyboard, total = format_withdrawal_item_page(callback.from_user.id, page=saved_page)
            
            try:
                await callback.message.edit_text(
                    page_text,
                    reply_markup=keyboard,
                    parse_mode="HTML"
                )
            except Exception as edit_error:
                # Обрабатываем ошибку "message is not modified"
                error_str = str(edit_error).lower()
                if "message is not modified" not in error_str and "bad request" not in error_str:
                    try:
                        await callback.message.answer(
                            page_text,
                            reply_markup=keyboard,
                            parse_mode="HTML"
                        )
                    except:
                        pass
        
        await callback.answer("❌ Изменение отменено", show_alert=False)
    except Exception as e:
        await callback.answer(f"❌ Ошибка: {str(e)}", show_alert=True)

# Обработка ввода нового количества выводов для отдельного вывода
@dp.message(CalculatorStates.waiting_for_edit_item_withdrawals)
async def process_edit_item_withdrawals(message: types.Message, state: FSMContext):
    try:
        new_withdrawals = int(message.text.strip())
        if new_withdrawals < 0:
            raise ValueError()
        
        state_data = await state.get_data()
        item_index_global = state_data.get("wd_item_edit_index")
        saved_page = state_data.get("wd_item_edit_page", 1)
        original_message_id = state_data.get("wd_item_original_message_id")
        input_message_id = state_data.get("wd_item_input_message_id")
        
        if item_index_global is not None:
            # Обновляем вывод
            if update_withdrawal_item(message.from_user.id, item_index_global, new_withdrawals):
                # Перезагружаем данные
                load_data()
                all_items = get_all_withdrawal_items(message.from_user.id)
                
                if all_items:
                    # Получаем обновленную информацию для той же страницы
                    page_text, keyboard, total = format_withdrawal_item_page(message.from_user.id, page=saved_page)
                    
                    # Удаляем сообщение пользователя и форму ввода
                    try:
                        await message.delete()
                    except:
                        pass
                    
                    if input_message_id:
                        try:
                            await message.bot.delete_message(chat_id=message.chat.id, message_id=input_message_id)
                        except:
                            pass
                    
                    # Сохраняем данные для показа alert после возврата
                    await state.update_data(
                        show_save_alert=True,
                        last_withdrawal_item_page=saved_page
                    )
                    
                    # Редактируем исходное сообщение с выводом обновленными данными
                    if original_message_id:
                        try:
                            await message.bot.edit_message_text(
                                chat_id=message.chat.id,
                                message_id=original_message_id,
                                text=page_text,
                                reply_markup=keyboard,
                                parse_mode="HTML"
                            )
                            # Показываем временное сообщение об успехе сверху
                            temp_msg = await message.answer("✅ Изменения сохранены!")
                            # Удаляем сообщение через 2 секунды
                            await asyncio.sleep(2)
                            try:
                                await temp_msg.delete()
                            except:
                                pass
                        except Exception as e:
                            # Если не удалось отредактировать, отправляем новое
                            await message.answer(
                                page_text,
                                reply_markup=keyboard,
                                parse_mode="HTML"
                            )
                            # Показываем временное сообщение об успехе
                            temp_msg = await message.answer("✅ Изменения сохранены!")
                            await asyncio.sleep(2)
                            try:
                                await temp_msg.delete()
                            except:
                                pass
                    else:
                        await message.answer(
                            page_text,
                            reply_markup=keyboard,
                            parse_mode="HTML"
                        )
                        # Показываем временное сообщение об успехе
                        temp_msg = await message.answer("✅ Изменения сохранены!")
                        await asyncio.sleep(2)
                        try:
                            await temp_msg.delete()
                        except:
                            pass
                else:
                    await message.answer("❌ Выводы не найдены")
            else:
                await message.answer("❌ Ошибка при обновлении вывода")
        
        await state.clear()
    except (ValueError, AttributeError):
        sent_msg = await message.answer(
            "❌ Неверный формат! Введите целое число.\n\n"
            "<i>Например: 4</i>",
            parse_mode="HTML"
        )
        await message.delete()
        await asyncio.sleep(3)
        try:
            await sent_msg.delete()
        except:
            pass
    except Exception as e:
        await message.answer(f"❌ Ошибка: {str(e)}")
        await state.clear()

# Обработка удаления отдельного вывода - подтверждение
@dp.callback_query(lambda c: c.data and c.data.startswith("wd_item_delete_") and not c.data.startswith("wd_item_delete_confirm") and c.data != "wd_item_delete_cancel")
async def wd_item_delete_confirm(callback: types.CallbackQuery, state: FSMContext):
    try:
        item_index_global = int(callback.data.split("_")[-1])
        all_items = get_all_withdrawal_items(callback.from_user.id)
        
        if all_items and 0 <= item_index_global < len(all_items):
            item = all_items[item_index_global]
            item_date = item.get("date", "")
            current_withdrawals = item.get("withdrawals", 0)
            weekday_names = ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"]
            weekday_name = weekday_names[item.get("weekday", 0)]
            
            # Вычисляем номер страницы
            total = len(all_items)
            page = total - item_index_global
            
            # Сохраняем индекс вывода и страницу
            await state.update_data(
                wd_item_delete_index=item_index_global,
                wd_item_delete_page=page,
                wd_item_delete_original_message_id=callback.message.message_id,
                last_withdrawal_item_page=page
            )
            
            # Показываем подтверждение удаления
            await callback.message.edit_text(
                "⚠️ <b>Подтверждение удаления</b>\n\n"
                f"Вы уверены, что хотите удалить вывод?\n\n"
                f"📅 <b>Дата:</b> {item_date} ({weekday_name})\n"
                f"💰 <b>Количество выводов:</b> {current_withdrawals}\n\n"
                f"⚠️ После удаления этот вывод будет <b>полностью удален</b> из всех разделов.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [
                        InlineKeyboardButton(text="✅ Да", callback_data=f"wd_item_delete_confirm_{item_index_global}"),
                        InlineKeyboardButton(text="❌ Нет", callback_data="wd_item_delete_cancel")
                    ]
                ]),
                parse_mode="HTML"
            )
            await callback.answer()
        else:
            await callback.answer("❌ Вывод не найден", show_alert=True)
    except Exception as e:
        await callback.answer(f"❌ Ошибка: {str(e)}", show_alert=True)

# Обработка подтвержденного удаления отдельного вывода
@dp.callback_query(lambda c: c.data and c.data.startswith("wd_item_delete_confirm_"))
async def wd_item_delete_confirmed(callback: types.CallbackQuery, state: FSMContext):
    try:
        item_index_global = int(callback.data.split("_")[-1])
        all_items = get_all_withdrawal_items(callback.from_user.id)
        
        if all_items and 0 <= item_index_global < len(all_items):
            item = all_items[item_index_global]
            item_date = item.get("date", "")
            
            # Полностью удаляем соответствующий расчет из базы данных
            user_id_str = str(callback.from_user.id)
            global CALCULATIONS
            load_data()
            
            if user_id_str in CALCULATIONS:
                found = False
                calc_index = None
                # Ищем расчет по дате (включая скрытые, так как они могут быть в "Выводы по дням")
                for i, calc in enumerate(CALCULATIONS[user_id_str]):
                    if calc.get("date") == item_date:
                        calc_index = i
                        found = True
                        break
                
                if found and calc_index is not None:
                    # Полностью удаляем расчет из базы данных (так как он удаляется из "Выводы по дням")
                    CALCULATIONS[user_id_str].pop(calc_index)
                    save_data()
                    # Обновляем объявления
                    create_or_update_withdrawals_announcements(callback.from_user.id)
                    save_data()
                    
                    await callback.answer("✅ Вывод удален")
                    
                    # Автоматически возвращаемся к экрану объявления (как при клике на "Выводы по дням")
                    # Получаем сохраненную страницу объявления
                    state_data = await state.get_data()
                    last_announcement_page = state_data.get("last_withdrawal_page", 1)
                    
                    # Обновляем объявления заново
                    load_data()
                    announcements = create_or_update_withdrawals_announcements(callback.from_user.id)
                    
                    if not announcements:
                        # Если нет объявлений, показываем пустое сообщение с правилами
                        rules_text = format_payout_rules()
                        no_calculations_text = rules_text + "\n\nℹ️ У вас пока нет сохраненных расчетов."
                        
                        await callback.message.edit_text(
                            no_calculations_text,
                            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                                [InlineKeyboardButton(text="🔙 На главный меню", callback_data="back_to_main")]
                            ]),
                            parse_mode="HTML"
                        )
                        await state.update_data(
                            withdrawal_announcement_message_id=callback.message.message_id,
                            last_withdrawal_page=1,
                            in_withdrawals_section=True
                        )
                    else:
                        # Показываем объявление с правилами
                        page_text, keyboard, total = format_withdrawal_announcement_page(
                            callback.from_user.id, 
                            page=last_announcement_page, 
                            include_rules=True
                        )
                        
                        # Если сохраненная страница больше общего количества, используем страницу 1
                        if last_announcement_page > total:
                            page_text, keyboard, total = format_withdrawal_announcement_page(
                                callback.from_user.id, 
                                page=1, 
                                include_rules=True
                            )
                            last_announcement_page = 1
                        
                        await callback.message.edit_text(
                            page_text,
                            reply_markup=keyboard,
                            parse_mode="HTML"
                        )
                        await state.update_data(
                            last_withdrawal_page=last_announcement_page,
                            withdrawal_announcement_message_id=callback.message.message_id,
                            in_withdrawals_section=True
                        )
                else:
                    await callback.answer("❌ Расчет не найден", show_alert=True)
            else:
                await callback.answer("❌ Расчеты не найдены", show_alert=True)
        else:
            await callback.answer("❌ Вывод не найден", show_alert=True)
        
        await state.clear()
    except Exception as e:
        await callback.answer(f"❌ Ошибка: {str(e)}", show_alert=True)
        await state.clear()

# Обработка отмены удаления отдельного вывода
@dp.callback_query(lambda c: c.data == "wd_item_delete_cancel")
async def wd_item_delete_cancel(callback: types.CallbackQuery, state: FSMContext):
    try:
        state_data = await state.get_data()
        saved_page = state_data.get("wd_item_delete_page")
        
        # Если страница не сохранена, берем текущую из навигации или 1
        if saved_page is None or saved_page < 1:
            saved_page = state_data.get("last_withdrawal_item_page", 1)
        
        # Если страница все еще None или 0, устанавливаем 1
        if not saved_page or saved_page < 1:
            saved_page = 1
        
        # Очищаем данные удаления, но сохраняем страницу
        await state.update_data(
            wd_item_delete_index=None,
            wd_item_delete_page=None,
            wd_item_delete_original_message_id=None,
            last_withdrawal_item_page=saved_page
        )
        
        # Возвращаемся на сохраненную страницу вывода
        all_items = get_all_withdrawal_items(callback.from_user.id)
        
        if all_items:
            page_text, keyboard, total = format_withdrawal_item_page(callback.from_user.id, page=saved_page)
            
            try:
                await callback.message.edit_text(
                    page_text,
                    reply_markup=keyboard,
                    parse_mode="HTML"
                )
            except Exception as edit_error:
                # Обрабатываем ошибку "message is not modified"
                error_str = str(edit_error).lower()
                if "message is not modified" not in error_str and "bad request" not in error_str:
                    try:
                        await callback.message.answer(
                            page_text,
                            reply_markup=keyboard,
                            parse_mode="HTML"
                        )
                    except:
                        pass
        
        await callback.answer("❌ Удаление отменено", show_alert=False)
    except Exception as e:
        await callback.answer(f"❌ Ошибка: {str(e)}", show_alert=True)

# Обработка возврата к объявлению
@dp.callback_query(lambda c: c.data == "wd_back_to_announcement")
async def wd_back_to_announcement(callback: types.CallbackQuery, state: FSMContext):
    """Возвращает к объявлению о выплате"""
    try:
        # Получаем сохраненный ID сообщения с объявлением
        state_data = await state.get_data()
        announcement_message_id = state_data.get("wd_announcement_message_id")
        last_announcement_page = state_data.get("last_withdrawal_page", 1)
        
        # Создаем или обновляем объявления
        announcements = create_or_update_withdrawals_announcements(callback.from_user.id)
        
        if not announcements:
            # Если нет объявлений, возвращаемся к главному меню
            await callback.message.edit_text(
                "📅 <b>Выводы по дням</b>\n\n"
                "ℹ️ У вас пока нет объявлений о выплатах.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="🔙 На главный меню", callback_data="back_to_main")]
                ]),
                parse_mode="HTML"
            )
            await callback.answer()
            return
        
        # Показываем объявление
        page_text, keyboard, total = format_withdrawal_announcement_page(
            callback.from_user.id, 
            page=last_announcement_page, 
            include_rules=True
        )
        
        # Если сохраненная страница больше общего количества, используем страницу 1
        if last_announcement_page > total:
            page_text, keyboard, total = format_withdrawal_announcement_page(
                callback.from_user.id, 
                page=1, 
                include_rules=True
            )
            last_announcement_page = 1
        
        try:
            await callback.message.edit_text(
                page_text,
                reply_markup=keyboard,
                parse_mode="HTML"
            )
        except Exception as edit_error:
            # Обрабатываем ошибку "message is not modified"
            error_str = str(edit_error).lower()
            if "message is not modified" not in error_str and "bad request" not in error_str:
                # Если другая ошибка, пробуем отправить новое сообщение
                try:
                    await callback.message.answer(
                        page_text,
                        reply_markup=keyboard,
                        parse_mode="HTML"
                    )
                except:
                    pass
        
        await state.update_data(
            last_withdrawal_page=last_announcement_page,
            withdrawal_announcement_message_id=callback.message.message_id
        )
        
        await callback.answer()
    except Exception as e:
        await callback.answer(f"❌ Ошибка: {str(e)}", show_alert=True)

# Запуск бота
async def main():
    print("\n" + "=" * 50)
    print("🚀 Запуск функции main()...")
    print("=" * 50)
    
    # Перезагружаем конфиг перед запуском (на случай если переменные окружения изменились)
    print("🔄 Перезагрузка конфигурации перед запуском...")
    load_config()
    
    # Проверяем все переменные окружения
    print("\n📊 Проверка переменных окружения:")
    bot_token_env = os.getenv("BOT_TOKEN", "НЕ УСТАНОВЛЕНА")
    admin_id_env = os.getenv("ADMIN_ID", "НЕ УСТАНОВЛЕНА")
    print(f"   BOT_TOKEN из env: {bot_token_env[:20] if len(str(bot_token_env)) > 20 else bot_token_env}...")
    print(f"   ADMIN_ID из env: {admin_id_env}")
    print(f"   BOT_TOKEN в коде: {BOT_TOKEN[:20] if BOT_TOKEN else 'ПУСТО'}...")
    print(f"   ADMIN_ID в коде: {ADMIN_ID}")
    print("=" * 50)
    
    if not BOT_TOKEN:
        print("❌ ОШИБКА: Токен бота не найден!")
        print("   Добавьте BOT_TOKEN в переменные окружения или в config.json")
        import sys
        sys.exit(1)
    
    if ADMIN_ID is None:
        print("⚠️ ПРЕДУПРЕЖДЕНИЕ: ID администратора не установлен.")
        print("   Добавьте ADMIN_ID в переменные окружения или в config.json")
        print("   БЕЗ ADMIN_ID администратор не сможет войти без кода!")
    else:
        print(f"✅ Admin ID установлен: {ADMIN_ID}")
    
    print("🤖 Бот Bayzen запущен!")
    print(f"✅ Токен загружен: {BOT_TOKEN[:10]}...")
    if ADMIN_ID:
        print(f"✅ Admin ID: {ADMIN_ID}")
    print("=" * 50 + "\n")
    
    try:
        await dp.start_polling(bot, skip_updates=True)
    except KeyboardInterrupt:
        print("\n\n⏹️ Бот остановлен пользователем")
    except Exception as e:
        print(f"\n\n❌ Ошибка при работе бота: {e}")
        import traceback
        traceback.print_exc()
        raise
    finally:
        await bot.session.close()
        print("👋 Сессия бота закрыта")

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\n⏹️ Программа остановлена")
    except Exception as e:
        print(f"\n\n❌ Критическая ошибка: {e}")

