import telebot
from telebot import types
import sqlite3
import os
import datetime
import random
import schedule
import time
import threading
from dotenv import load_dotenv
import pytz

# --- НАСТРОЙКИ ---
load_dotenv()
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

if not TOKEN or ':' not in TOKEN:
    raise ValueError("❌ ОШИБКА: Токен не найден или невалиден! Проверь файл .env")

bot = telebot.TeleBot(TOKEN)
DB_NAME = "coachbot.db"

# --- БАЗА ДАННЫХ ---
def init_db():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('''CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY, first_name TEXT, timezone TEXT DEFAULT 'UTC',
        streak_days INTEGER DEFAULT 0, last_activity_date TEXT, injury_status INTEGER DEFAULT 0
    )''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS trainings (
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, type TEXT, note TEXT, date_timestamp REAL,
        FOREIGN KEY(user_id) REFERENCES users(user_id)
    )''')
    conn.commit()
    conn.close()

def get_or_create_user(user_id, first_name):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM users WHERE user_id = ?', (user_id,))
    user = cursor.fetchone()
    if not user:
        cursor.execute('INSERT INTO users (user_id, first_name, timezone) VALUES (?, ?, ?)', (user_id, first_name, 'UTC'))
        conn.commit()
        return {'user_id': user_id, 'first_name': first_name, 'timezone': 'UTC'}
    return {'user_id': user[0], 'first_name': user[1], 'timezone': user[2]}

def update_timezone(user_id, tz_name):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('UPDATE users SET timezone = ? WHERE user_id = ?', (tz_name, user_id))
    conn.commit()
    conn.close()

def add_training(user_id, training_type, note):
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute('INSERT INTO trainings (user_id, type, note, date_timestamp) VALUES (?, ?, ?, ?)',
                   (user_id, training_type, note, datetime.datetime.now().timestamp()))
    conn.commit()
    conn.close()

# --- ДАННЫЕ ---
SCHEDULE = {
    "Monday": {"name": "Выходной / Легкая активность", "plan": "Прогулка 20–30 мин. Растяжка по желанию."},
    "Tuesday": {"name": "Восстановление + Левая нога", "plan": "Вело 15–20 мин. Растяжка. Техника: 100 пасов левой ногой."},
    "Wednesday": {"name": "Командная тренировка", "plan": "Утром: вело 15 мин. Перед игрой: банан + творог. После: протеин."},
    "Thursday": {"name": "Силовая низ + кор", "plan": "Приседания 4x12. Мост 4x15. Румынская тяга 4x12. Планка 3x45 сек."},
    "Friday": {"name": "RSA + Удары", "plan": "Челнок 8 повторов. Удары с места и шага. Диагонали в цель."},
    "Saturday": {"name": "Восстановление", "plan": "Вело 20 мин. Растяжка. Прогулка 30–40 мин."},
    "Sunday": {"name": "Отдых", "plan": "Прогулка. Растяжка по желанию."}
}

RECOVERY_CHECKLIST = ["Протеин 30г + банан.", "Контрастный душ для ног.", "Ноги на стену 10 мин.", "Магний 400 мг."]
MORNING_PROTOCOL = ["Вода: 400–500 мл с лимоном.", "Суставная гимнастика 5–7 мин.", "Еда: Овсянка 80г + протеин.", "Цитата дня: Я выбираю расти сегодня."]
QUOTES = ["Великие игроки не рождаются — они строятся.", "Твоя левая нога не слабая, она просто редко получала мяч."]

def get_local_time(user_tz):
    try: return datetime.datetime.now(pytz.timezone(user_tz))
    except: return datetime.datetime.now()

# --- АВТОМАТИЗАЦИЯ ---
def morning_job():
    print(f"[{datetime.datetime.now()}] Планировщик сработал! (Демо-режим)")

def run_scheduler():
    schedule.every().day.at("08:00").do(morning_job)
    while True:
        schedule.run_pending()
        time.sleep(1)

# --- ОБРАБОТЧИКИ ---
@bot.message_handler(commands=['start'])
def start(message):
    user = get_or_create_user(message.chat.id, message.from_user.first_name)
    markup = types.ReplyKeyboardMarkup(row_width=2, resize_keyboard=True)
    buttons = ["Сегодня", "Завтра", "Доброе утро", "Восстановление", "Статистика", "Цитата"]
    markup.add(*buttons)
    
    text = (f"Привет, чемпион {user['first_name']}! 👋\n\n"
            f"Твой часовой пояс: <b>{user['timezone']}</b>.\n"
            f"Если неверно — напиши название города (например, Moscow).\n\n"
            "Выбери действие:")
    bot.send_message(message.chat.id, text, reply_markup=markup, parse_mode='HTML')

@bot.message_handler(func=lambda m: m.text and any(word in m.text.lower() for word in ['москва', 'moscow']))
def set_tz(message):
    tz_map = {'москва': 'Europe/Moscow', 'moscow': 'Europe/Moscow'}
    city = message.text.lower()
    new_tz = tz_map.get(city, 'UTC')
    update_timezone(message.chat.id, new_tz)
    bot.reply_to(message, f"✅ Часовой пояс обновлен на {new_tz}!")

@bot.message_handler(func=lambda m: m.text == "Доброе утро")
def morning(message):
    bot.send_message(message.chat.id, "🌞 Доброе утро!\n\n" + "\n".join(MORNING_PROTOCOL))

@bot.message_handler(func=lambda m: m.text == "Восстановление")
def recovery(message):
    resp = "🧘 Чек-лист восстановления:\n" + "\n".join([f"{i+1}. {x}" for i, x in enumerate(RECOVERY_CHECKLIST)])
    bot.send_message(message.chat.id, resp)

@bot.message_handler(func=lambda m: m.text in ["Сегодня", "Завтра"])
def plan_handler(message):
    user = get_or_create_user(message.chat.id, "")
    local_now = get_local_time(user['timezone'])
    target_date = local_now if message.text == "Сегодня" else local_now + datetime.timedelta(days=1)
    day_name = target_date.strftime("%A")
    info = SCHEDULE.get(day_name, SCHEDULE["Monday"])
    bot.send_message(message.chat.id, f"🗓 {message.text}: {info['name']}\n\n{info['plan']}")

@bot.message_handler(func=lambda m: m.text == "Статистика")
def stats(message):
    conn = sqlite3.connect(DB_NAME)
    cur = conn.cursor()
    today_start = datetime.datetime.combine(datetime.date.today(), datetime.datetime.min.time()).timestamp()
    cur.execute('SELECT COUNT(*) FROM trainings WHERE user_id=? AND date_timestamp>=?', (message.chat.id, today_start))
    today = cur.fetchone()[0]
    cur.execute('SELECT COUNT(*) FROM trainings WHERE user_id=?', (message.chat.id,))
    total = cur.fetchone()[0]
    conn.close()
    bot.send_message(message.chat.id, f"📊 Статистика:\nВсего: {total}\nСегодня: {today}")

@bot.message_handler(func=lambda m: m.text == "Цитата")
def quote(message):
    bot.send_message(message.chat.id, f"💬 {random.choice(QUOTES)}")

@bot.message_handler(func=lambda m: m.text == "Записать тренировку")
def ask_train(message):
    msg = bot.send_message(message.chat.id, "📝 Напиши кратко, что делал (например: 'Приседания 3х12'):")
    bot.register_next_step_handler(msg, save_train)

def save_train(message):
    if not message.text:
        bot.reply_to(message, "Пожалуйста, напиши текстом.")
        return
    add_training(message.chat.id, "Пользовательская", message.text)
    bot.reply_to(message, "✅ Тренировка сохранена! 💪")

@bot.message_handler(content_types=['photo', 'voice'])
def handle_media(message):
    bot.reply_to(message, "📸 Фото/голос принят! Но для записи в статистику сначала напиши текстом, что делал.")

@bot.message_handler(func=lambda m: any(x in m.text.lower() for x in ["срыв", "устал", "не могу"]))
def crisis(message):
    bot.send_message(message.chat.id, "🫡 Я с тобой! Выпей воды, сделай 10 вдохов. Вернись к плану завтра. Ты справишься!")
    add_training(message.chat.id, "Кризис", message.text)

@bot.message_handler(func=lambda m: True)
def echo(message):
    bot.reply_to(message, "Нажми /start или выбери кнопку из меню.")

# --- ЗАПУСК ---
if __name__ == "__main__":
    init_db()
    print("🤖 Бот-Тренер запущен...")
    
    t = threading.Thread(target=run_scheduler)
    t.daemon = True
    t.start()
    
    try:
        bot.polling(none_stop=True, interval=1)
    except Exception as e:
        print(f"Ошибка бота: {e}")
