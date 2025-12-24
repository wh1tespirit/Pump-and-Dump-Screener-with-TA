"""
Модуль для отправки уведомлений в Telegram.

Этот модуль предоставляет функциональность для отправки сообщений
о торговых сигналах в Telegram через Bot API.
"""

import requests
from typing import Optional
from app.storage.configuration import config, logger


def send_telegram_message(message: str) -> bool:
    """
    Отправляет сообщение в Telegram чат.
    
    Args:
        message: Текст сообщения для отправки
        
    Returns:
        True если сообщение успешно отправлено, False в противном случае
        
    Raises:
        ValueError: Если BOT_TOKEN или CHAT_ID не настроены
    """
    if not config.BOT_TOKEN:
        logger.error("BOT_TOKEN не настроен в конфигурации")
        return False
        
    if not config.CHAT_ID:
        logger.error("CHAT_ID не настроен в конфигурации")
        return False
    
    url = f"https://api.telegram.org/bot{config.BOT_TOKEN}/sendMessage"
    
    payload = {
        "chat_id": config.CHAT_ID,
        "text": message,
        "parse_mode": "HTML"  # Поддержка HTML форматирования
    }
    
    try:
        response = requests.post(url, json=payload, timeout=10)
        response.raise_for_status()
        
        result = response.json()
        if result.get("ok"):
            logger.debug(f"Сообщение успешно отправлено в Telegram")
            return True
        else:
            logger.warning(f"Ошибка отправки сообщения: {result.get('description', 'Unknown error')}")
            return False
            
    except requests.exceptions.RequestException as e:
        logger.error(f"Ошибка при отправке сообщения в Telegram: {e}")
        return False
    except Exception as e:
        logger.error(f"Неожиданная ошибка при отправке сообщения: {e}", exc_info=True)
        return False

