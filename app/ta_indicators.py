"""
Модуль для расчета технических индикаторов.

Этот модуль использует библиотеку pandas-ta для расчета различных
технических индикаторов: RSI, MACD, ATR, Pivot Points.
"""

import pandas as pd
import pandas_ta as ta
from typing import List, Dict, Any, Optional
from dataclasses import asdict

from app.schemas.kline import Kline


class TechnicalIndicators:
    """
    Класс для расчета технических индикаторов с использованием pandas-ta.
    
    Поддерживает расчет следующих индикаторов:
    - RSI (Relative Strength Index)
    - MACD (Moving Average Convergence Divergence)
    - ATR (Average True Range)
    - Pivot Points (на основе дневных свечей)
    """
    
    def __init__(self, candles_1m: List[Kline], candles_1d: Optional[List[Kline]] = None):
        """
        Инициализирует класс с данными свечей.
        
        Args:
            candles_1m: Список минутных свечей для расчета основных индикаторов
            candles_1d: Список дневных свечей для расчета Pivot Points (опционально)
        """
        # Преобразуем минутные свечи в DataFrame
        self.df_1m = pd.DataFrame([asdict(k) for k in candles_1m])
        
        if not self.df_1m.empty:
            # pandas-ta требует индекс datetime для некоторых функций
            # В Kline поле называется 'time' (timestamp в миллисекундах)
            if 'time' in self.df_1m.columns:
                self.df_1m['datetime'] = pd.to_datetime(self.df_1m['time'], unit='ms')
                self.df_1m.set_index('datetime', inplace=True)
                self.df_1m.sort_index(inplace=True)
            
            # Убеждаемся, что типы данных правильные
            numeric_columns = ['close', 'high', 'low', 'open', 'volume']
            for col in numeric_columns:
                if col in self.df_1m.columns:
                    self.df_1m[col] = self.df_1m[col].astype(float)

        # Преобразуем дневные свечи в DataFrame (если предоставлены)
        self.df_1d = pd.DataFrame([asdict(k) for k in candles_1d]) if candles_1d else None
        
        if self.df_1d is not None and not self.df_1d.empty:
            if 'time' in self.df_1d.columns:
                self.df_1d['datetime'] = pd.to_datetime(self.df_1d['time'], unit='ms')
                self.df_1d.set_index('datetime', inplace=True)
                self.df_1d.sort_index(inplace=True)

            numeric_columns = ['close', 'high', 'low', 'open']
            for col in numeric_columns:
                if col in self.df_1d.columns:
                    self.df_1d[col] = self.df_1d[col].astype(float)
        
    def calculate_pivot_points(self) -> Optional[Dict[str, float]]:
        """
        Рассчитывает Pivot Points на основе дневных свечей (классический метод).
        
        Pivot Points используются для определения уровней поддержки и сопротивления.
        
        Returns:
            Словарь с уровнями pivot, r1, r2, r3, s1, s2, s3 или None если нет данных
        """
        if self.df_1d is None or len(self.df_1d) == 0:
            return None
            
        # Берем последнюю дневную свечу
        last = self.df_1d.iloc[-1]
        high = last['high']
        low = last['low']
        close = last['close']
        
        # Классический расчет Pivot Point
        pivot = (high + low + close) / 3
        
        return {
            'pivot': pivot,
            'r1': 2 * pivot - low,  # Сопротивление 1
            'r2': pivot + (high - low),  # Сопротивление 2
            'r3': high + 2 * (pivot - low),  # Сопротивление 3
            's1': 2 * pivot - high,  # Поддержка 1
            's2': pivot - (high - low),  # Поддержка 2
            's3': low - 2 * (high - pivot)  # Поддержка 3
        }
    
    def calculate_atr(self, period: int = 14) -> pd.DataFrame:
        """
        Рассчитывает ATR (Average True Range) - индикатор волатильности.
        
        Args:
            period: Период для расчета ATR (по умолчанию 14)
            
        Returns:
            DataFrame с колонкой 'atr' или пустой DataFrame если нет данных
        """
        if self.df_1m.empty:
            return pd.DataFrame()
            
        atr = self.df_1m.ta.atr(length=period)
        return pd.DataFrame({'atr': atr})
    
    def calculate_macd(
        self, 
        fast: int = 12, 
        slow: int = 26, 
        signal: int = 9
    ) -> pd.DataFrame:
        """
        Рассчитывает MACD (Moving Average Convergence Divergence).
        
        MACD состоит из трех компонентов:
        - MACD линия (разница между быстрой и медленной EMA)
        - Signal линия (EMA от MACD линии)
        - Histogram (разница между MACD и Signal)
        
        Args:
            fast: Период быстрой EMA (по умолчанию 12)
            slow: Период медленной EMA (по умолчанию 26)
            signal: Период сигнальной линии (по умолчанию 9)
            
        Returns:
            DataFrame с колонками 'macd', 'macd_signal', 'macd_histogram'
            или пустой DataFrame если нет данных
        """
        if self.df_1m.empty:
            return pd.DataFrame()

        macd = self.df_1m.ta.macd(fast=fast, slow=slow, signal=signal)
        if macd is None:
            return pd.DataFrame()
             
        # pandas-ta возвращает колонки с именами MACD_12_26_9, MACDh_12_26_9, MACDs_12_26_9
        # Переименовываем их в более удобный формат
        macd_col = f'MACD_{fast}_{slow}_{signal}'
        hist_col = f'MACDh_{fast}_{slow}_{signal}'
        signal_col = f'MACDs_{fast}_{slow}_{signal}'
        
        result = pd.DataFrame()
        if macd_col in macd.columns:
            result['macd'] = macd[macd_col]
            result['macd_histogram'] = macd[hist_col]
            result['macd_signal'] = macd[signal_col]
            
        return result
    
    def calculate_rsi(self, period: int = 14) -> pd.Series:
        """
        Рассчитывает RSI (Relative Strength Index) - индикатор силы тренда.
        
        RSI находится в диапазоне от 0 до 100:
        - > 70: перекупленность (возможна коррекция вниз)
        - < 30: перепроданность (возможен отскок вверх)
        
        Args:
            period: Период для расчета RSI (по умолчанию 14)
            
        Returns:
            Series с значениями RSI или пустой Series если нет данных
        """
        if self.df_1m.empty:
            return pd.Series()
            
        return self.df_1m.ta.rsi(length=period)

    def calculate_all(self) -> Dict[str, Any]:
        """
        Рассчитывает все доступные технические индикаторы.
        
        Returns:
            Словарь со всеми рассчитанными индикаторами:
            - pivot_points: Pivot Points (может быть None)
            - atr: DataFrame с ATR
            - macd: DataFrame с MACD
            - rsi: Series с RSI
        """
        return {
            'pivot_points': self.calculate_pivot_points(),
            'atr': self.calculate_atr(),
            'macd': self.calculate_macd(),
            'rsi': self.calculate_rsi(),
        }
