"""
Модуль конфигурации приложения.

Этот модуль содержит все настройки приложения:
- Параметры скринера (интервалы, проценты, таймауты)
- Настройки логирования
- Параметры подключения к Telegram и базе данных
- Пути к файлам и директориям
"""

__all__ = ["config", "logger"]

import sys
from dataclasses import dataclass, field
from os import getenv
from typing import Literal, Optional

import dotenv
from loguru import logger

# Загружаем переменные окружения из .env файла
dotenv.load_dotenv()


@dataclass
class Paths:
    """
    Конфигурация путей к файлам и директориям.
    
    Attributes:
        LOGS_FOLDER_PATH: Путь к директории с логами
    """
    LOGS_FOLDER_PATH: str = "logs"


@dataclass
class Configuration:
    """
    Основной класс конфигурации приложения.
    
    Содержит все настройки для работы скринера:
    - Параметры обнаружения сигналов
    - Настройки производительности
    - Параметры подключений (Telegram, БД)
    """
    
    # ========== Параметры обнаружения сигналов ==========
    # Интервал свечей для анализа (в минутах)
    INTERVAL: int = 5
    
    # Минимальный процент роста для обнаружения памп-сигнала
    PUMP_PERCENT: float = 0.05
    
    # Минимальный процент падения для обнаружения дамп-сигнала
    DUMP_PERCENT: float = 0.05
    
    # Таймаут между сигналами по одному активу (в секундах)
    TIMEOUT: int = 180
    
    # ========== Параметры производительности ==========
    # Размер чанка тикеров для подписки на WebSocket
    CHUNK_SIZE: int = 50
    
    # Множитель объема для фильтрации пампов
    VOLUME_MULTIPLIER: float = 1.0
    
    # Размер кэша свечей для хранения (количество свечей)
    STORAGE_CACHE_SIZE: int = 300
    
    # ========== Настройки логирования ==========
    # Уровень логирования для вывода в консоль
    STD_LOGGER_LEVEL: Literal["DEBUG", "INFO", "ERROR"] | int = "INFO"
    
    # Конфигурация путей
    paths: Paths = field(default_factory=Paths)
    
    # ========== Параметры Telegram ==========
    # Токен бота от @BotFather
    BOT_TOKEN: Optional[str] = field(default_factory=lambda: getenv("BOT_TOKEN"))
    
    # Chat ID для отправки уведомлений
    CHAT_ID: Optional[str] = field(default_factory=lambda: getenv("CHAT_ID"))
    
    # ========== Параметры базы данных ==========
    # URL подключения к базе данных
    DATABASE_URL: Optional[str] = field(default_factory=lambda: getenv("DATABASE_URL"))
    
    # ========== Дополнительные настройки ==========
    # Черный список тикеров (не анализируются)
    BLACKLIST: list[str] = field(default_factory=list)



# Создаем глобальный экземпляр конфигурации
config = Configuration()

# Настройка логирования
logger.remove()

# Добавляем файловые обработчики для разных уровней логирования
for level in ["ERROR", "INFO", "DEBUG"]:
    logger.add(
        f'{config.paths.LOGS_FOLDER_PATH}/{level.lower()}.log',
        level=level,
        format=(
            "<white>{time: %d.%m %H:%M:%S.%f}</white> | "
            "<level>{level}</level> | "
            "{name}:{function}:{line} | "
            "<bold>{message}</bold>"
        ),
        rotation="5 MB",  # Ротация при достижении 5 МБ
        compression='zip',  # Сжатие старых логов
        encoding='utf-8'
    )

# Добавляем обработчик для вывода в консоль
logger.add(
    sys.stderr,
    level=config.STD_LOGGER_LEVEL,
    format=(
        "<white>{time: %d.%m %H:%M:%S}</white> | "
        "<level>{level}</level> | "
        "<bold>{message}</bold>"
    ),
    colorize=True
)
