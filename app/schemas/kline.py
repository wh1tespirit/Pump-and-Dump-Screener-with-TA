"""
Схемы данных для свечей (candlesticks).

Этот модуль содержит dataclass для представления данных свечей,
полученных с биржи.
"""

from dataclasses import dataclass
from typing import Optional


@dataclass
class Kline:
    """
    Представление свечи (candlestick) с биржи.
    
    Attributes:
        symbol: Торговая пара (например, "BTCUSDT")
        open: Цена открытия свечи
        high: Максимальная цена за период свечи
        low: Минимальная цена за период свечи
        close: Цена закрытия свечи
        volume: Объем торгов за период
        time: Временная метка свечи в миллисекундах
        is_closed: Флаг, указывающий, закрыта ли свеча
    """
    symbol: str
    open: float
    high: float
    low: float
    close: float
    volume: float
    time: Optional[int] = None
    is_closed: Optional[bool] = None
