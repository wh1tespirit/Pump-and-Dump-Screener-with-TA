"""
Модели базы данных для хранения настроек и статистики сигналов.

Этот модуль содержит SQLAlchemy модели для:
- Settings: настройки скринера
- SignalsCount: статистика по сигналам
"""

from sqlalchemy import Column, Integer, String, Float, DateTime
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """
    Базовый класс для всех моделей SQLAlchemy.
    """
    pass


class Settings(Base):
    """
    Модель для хранения настроек скринера.
    
    Attributes:
        id: Уникальный идентификатор записи
        interval: Интервал свечей для анализа (в минутах)
        pump_percent: Минимальный процент роста для обнаружения памп-сигнала
        dump_percent: Минимальный процент падения для обнаружения дамп-сигнала
        timeout: Таймаут между сигналами по одному активу (в секундах)
        workers_count: Количество воркеров для обработки данных
        chunk_size: Размер чанка тикеров для подписки
        volume_multiplier: Множитель объема для фильтрации сигналов
    """
    __tablename__ = 'settings'

    id = Column(Integer, primary_key=True, index=True)
    interval = Column(Integer, default=5, comment="Интервал свечей для анализа (минуты)")
    pump_percent = Column(Float, default=5.0, comment="Минимальный процент роста для памп-сигнала")
    dump_percent = Column(Float, default=5.0, comment="Минимальный процент падения для дамп-сигнала")
    timeout = Column(Integer, default=180, comment="Таймаут между сигналами (секунды)")
    workers_count = Column(Integer, default=1, comment="Количество воркеров")
    chunk_size = Column(Integer, default=1, comment="Размер чанка тикеров")
    volume_multiplier = Column(Float, default=5.0, comment="Множитель объема для фильтрации")


class SignalsCount(Base):
    """
    Модель для хранения статистики по сигналам.
    
    Attributes:
        id: Уникальный идентификатор записи
        date: Дата записи
        symbol: Торговая пара
        pump_signals: Количество памп-сигналов за период
        dump_signals: Количество дамп-сигналов за период
        last_signal_time: Время последнего сигнала
    """
    __tablename__ = 'signals_count'

    id = Column(Integer, primary_key=True, index=True)
    date = Column(DateTime, unique=True, index=True, comment="Дата записи")
    symbol = Column(String, unique=True, index=True, comment="Торговая пара")
    pump_signals = Column(Integer, default=0, comment="Количество памп-сигналов")
    dump_signals = Column(Integer, default=0, comment="Количество дамп-сигналов")
    last_signal_time = Column(DateTime, comment="Время последнего сигнала")
