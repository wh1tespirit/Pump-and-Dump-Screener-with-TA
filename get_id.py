"""
Утилита для получения Chat ID в Telegram.

Этот скрипт запускает простого Telegram бота, который отвечает
на команду /start и отправляет пользователю его Chat ID.
Используется для настройки переменной CHAT_ID в .env файле.
"""

import os
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes
from dotenv import load_dotenv

# Загружаем переменные окружения из .env файла
load_dotenv()

# Получаем токен бота из переменных окружения
BOT_TOKEN = os.getenv("BOT_TOKEN")

if not BOT_TOKEN:
    raise ValueError(
        "BOT_TOKEN не найден в переменных окружения. "
        "Пожалуйста, создайте .env файл и добавьте BOT_TOKEN=<ваш_токен>"
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Обработчик команды /start.
    
    Отправляет пользователю его Chat ID, который нужно добавить
    в переменную CHAT_ID в .env файле.
    
    Args:
        update: Объект обновления от Telegram
        context: Контекст обработчика
    """
    chat_id = update.effective_chat.id
    await update.message.reply_text(
        f"Ваш Chat ID: <code>{chat_id}</code>\n\n"
        f"Добавьте эту строку в ваш .env файл:\n"
        f"<code>CHAT_ID={chat_id}</code>",
        parse_mode="HTML"
    )


if __name__ == "__main__":
    """
    Запускает Telegram бота для получения Chat ID.
    """
    print("Запуск бота для получения Chat ID...")
    print("Отправьте команду /start боту, чтобы получить ваш Chat ID")
    
    app = ApplicationBuilder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    
    print("Бот запущен. Ожидание команд...")
    app.run_polling()

