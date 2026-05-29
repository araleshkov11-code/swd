import logging
import sqlite3
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes

# ===== НАСТРОЙКИ =====
TOKEN = "8221772368:AAF2O-mCR1t1DFBRbfDdWr1EDYBxAyOTPEY"
GROUP_ID = -1004278974821 # ID группы (целое число, для супергрупп с минусом)
# =====================

# Логирование
logging.basicConfig(format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO)
logger = logging.getLogger(__name__)

# База данных для хранения связи "тема → пользователь"
DB_NAME = "feedback_bot.db"

def init_db():
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS user_topics (
            user_id INTEGER PRIMARY KEY,
            topic_id INTEGER NOT NULL,
            topic_name TEXT
        )
    """)
    c.execute("CREATE INDEX IF NOT EXISTS idx_topic_id ON user_topics(topic_id)")
    conn.commit()
    conn.close()

def get_user_by_topic(topic_id: int):
    """Возвращает user_id по topic_id из БД"""
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT user_id FROM user_topics WHERE topic_id = ?", (topic_id,))
    row = c.fetchone()
    conn.close()
    return row[0] if row else None

def get_topic_by_user(user_id: int):
    """Возвращает topic_id по user_id из БД"""
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("SELECT topic_id FROM user_topics WHERE user_id = ?", (user_id,))
    row = c.fetchone()
    conn.close()
    return row[0] if row else None

def save_topic(user_id: int, topic_id: int, topic_name: str):
    """Сохраняет связь пользователь → тема"""
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO user_topics (user_id, topic_id, topic_name) VALUES (?, ?, ?)",
              (user_id, topic_id, topic_name))
    conn.commit()
    conn.close()

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Приветственное сообщение для пользователя"""
    await update.message.reply_text(
        "приветствую👋 это бот для связи с админом канала @findyou_kotlas❤️ \n"
        "напишите свое сообщение сюда и я отвечу вам в ближайшее время👇 ."
    )

async def handle_user_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Пересылает сообщение от пользователя в соответствующую тему группы"""
    user_id = update.effective_user.id
    message = update.message

    # Проверяем, есть ли уже тема для этого пользователя
    topic_id = get_topic_by_user(user_id)
    if topic_id is None:
        # Создаём новую тему в группе
        try:
            user = update.effective_user
            first = user.first_name or ""
            last = user.last_name or ""
            full_name = f"{first} {last}".strip()
            if not full_name:
                   full_name = "Без имени"
            if user.username:
               topic_name = f"{full_name} (@{user.username})"
            else:
                topic_name = f"{full_name} (id:{user_id})"

            topic = await context.bot.create_forum_topic(chat_id=GROUP_ID, name=topic_name)
            topic_id = topic.message_thread_id
            save_topic(user_id, topic_id, topic_name)
    # Копируем сообщение пользователя в его тему в группе
    try:
        await context.bot.copy_message(
            chat_id=GROUP_ID,
            from_chat_id=user_id,
            message_id=message.message_id,
            message_thread_id=topic_id) 
        
    except Exception as e:
        logger.error(f"Ошибка при пересылке сообщения в тему {topic_id}: {e}")

async def handle_group_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Пересылает ответ администратора из темы обратно пользователю"""
    message = update.effective_message
    # Работаем только с сообщениями в темах
    if message.message_thread_id is None:
        return
    # Игнорируем сообщения от бота
    if message.from_user.id == context.bot.id:
        return

    topic_id = message.message_thread_id
    user_id = get_user_by_topic(topic_id)
    if user_id is None:
        # Неизвестная тема – игнорируем
        return

    # Копируем сообщение администратора пользователю
    try:
        await context.bot.copy_message(
            chat_id=user_id,
            from_chat_id=GROUP_ID,
            message_id=message.message_id,
            message_thread_id=topic_id  # на самом деле не требуется, но оставляем для ясности
        )
        logger.info(f"Ответ администратора переслан пользователю {user_id}")
    except Exception as e:
        logger.error(f"Не удалось переслать ответ пользователю {user_id}: {e}")

def main():
    init_db()
    app = Application.builder().token(TOKEN).build()

    # Обработчики
    app.add_handler(CommandHandler("start", start))
    # Все сообщения от пользователей (кроме команд)
    app.add_handler(MessageHandler(filters.ALL & ~filters.COMMAND & filters.ChatType.PRIVATE, handle_user_message))
    # Сообщения в группе (ответы администратора)
    app.add_handler(MessageHandler(filters.ALL & filters.ChatType.GROUPS, handle_group_message))

    logger.info("Бот запущен")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
