# ⚡ Быстрый старт за 5 минут

## Что нужно сделать в BotFather (шаг за шагом)

### 1️⃣ Найти BotFather
- Откройте Telegram
- В поиске введите: **@BotFather**
- Нажмите на первого бота (синяя галочка ✅ - это официальный)
- Нажмите **START**

### 2️⃣ Создать нового бота
- Отправьте команду: **`/newbot`**
- Или нажмите кнопку **"New Bot"** под сообщением

### 3️⃣ Ввести имя бота
BotFather спросит: "Alright, a new bot. How are we going to call it? Please choose a name for your bot."

**Ответьте:** `Bayzen` (или любое другое имя по вашему вкусу)

### 4️⃣ Ввести username
BotFather спросит: "Good. Now let's choose a username for your bot. It must end in `bot`. Like this, for example: TetrisBot or tetris_bot."

**Ответьте:** `bayzen_bot` (или `bayzenbot` - важно чтобы заканчивалось на "bot")

⚠️ Если username занят, попробуйте другой: `bayzen123_bot`, `my_bayzen_bot`, и т.д.

### 5️⃣ Получить токен
BotFather пришлет сообщение примерно такое:

```
Done! Congratulations on your new bot. You will find it at t.me/bayzen_bot. You can now add a description, about section and profile picture for your bot, see /help for a list of commands. By the way, when you've finished creating your cool bot, ping our Bot Support if you want a better username for it. Just make sure the bot is fully operational before you do this.

Use this token to access the HTTP API:
1234567890:ABCdefGHIjklMNOpqrsTUVwxyz123456789

Keep your token secure and store it safely, it can be used by anyone to control your bot.
```

**Скопируйте токен!** (это длинная строка с буквами и цифрами)

---

## Что делать дальше?

### 📝 Шаг 1: Вставить токен в config.json
Откройте файл `config.json` и замените пустую строку на ваш токен:

**Было:**
```json
{
  "bot_token": "",
  "admin_id": null
}
```

**Стало:**
```json
{
  "bot_token": "1234567890:ABCdefGHIjklMNOpqrsTUVwxyz123456789",
  "admin_id": null
}
```

### 👤 Шаг 2: Узнать свой Telegram ID
1. Найдите бота **@userinfobot** в Telegram
2. Отправьте `/start`
3. Он покажет ваш ID (например: `123456789`)
4. Скопируйте этот номер

### ⚙️ Шаг 3: Вставить ID в config.json
Откройте `config.json` и добавьте ваш ID:

```json
{
  "bot_token": "1234567890:ABCdefGHIjklMNOpqrsTUVwxyz123456789",
  "admin_id": 123456789
}
```

### 🚀 Шаг 4: Запустить бота
Откройте командную строку (PowerShell) в папке с ботом и выполните:

```powershell
pip install -r requirements.txt
python bot.py
```

Если все хорошо, увидите:
```
🤖 Бот Bayzen запущен!
```

### ✅ Шаг 5: Проверить работу
1. В Telegram найдите вашего бота (поищите `Bayzen` или перейдите по ссылке из BotFather)
2. Нажмите **START**
3. Должно появиться меню администратора!

---

## 🎉 Готово!

Теперь ваш бот работает! Вы можете:
- Генерировать коды доступа
- Добавлять пользователей
- Использовать все функции бота

---

## ❓ Проблемы?

### BotFather не отвечает
- Убедитесь, что нашли официального @BotFather (с синей галочкой)
- Попробуйте перезапустить Telegram

### Username уже занят
- Придумайте другой username, заканчивающийся на "bot"
- Например: `bayzen123_bot`, `my_bayzen_bot`

### Python не найден
- Установите Python с python.org
- При установке отметьте "Add Python to PATH"

### Ошибка при запуске бота
- Проверьте правильность токена в `config.json`
- Убедитесь, что выполнили `pip install -r requirements.txt`

## 📞 Нужна помощь?

Посмотрите подробную инструкцию: [SETUP_GUIDE.md](SETUP_GUIDE.md)

