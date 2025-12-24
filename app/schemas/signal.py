"""
Схемы данных для торговых сигналов.

Этот модуль содержит dataclass для представления торговых сигналов
(пампов и дампов), обнаруженных скринером.
"""

from dataclasses import dataclass
from typing import Literal


@dataclass
class Signal:
    """
    Представление торгового сигнала (памп или дамп).
    
    Attributes:
        signal_type: Тип сигнала - 'pump' (памп) или 'dump' (дамп)
        symbol: Торговая пара, по которой обнаружен сигнал
        percent: Процент изменения цены
    """
    signal_type: Literal['pump', 'dump']
    symbol: str
    percent: float
