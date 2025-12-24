"""
Модуль для работы с базой данных.

Этот модуль настраивает асинхронное подключение к базе данных
и предоставляет сессию для работы с ORM SQLAlchemy.
"""

from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from app.storage.configuration import config
from app.db.model import Base, Settings, SignalsCount

# URL подключения к базе данных из конфигурации
DATABASE_URL = config.DATABASE_URL

# Создаем асинхронный движок базы данных
engine = create_async_engine(
    DATABASE_URL,
    echo=False,  # Установите True для отладки SQL запросов
    future=True
)

# Создаем фабрику сессий
async_session = async_sessionmaker(
    engine, 
    expire_on_commit=False,
    class_=AsyncSession
)


async def async_main():
    """
    Создает все таблицы в базе данных.
    
    Выполняет миграцию схемы базы данных, создавая все таблицы,
    определенные в моделях (Settings, SignalsCount).
    """
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


