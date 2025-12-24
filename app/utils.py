"""
Утилиты для работы с данными и форматирования сообщений.

Этот модуль содержит вспомогательные функции для:
- Нормализации данных свечей (klines)
- Генерации форматированных сообщений для Telegram
"""

from typing import List, Dict, Any, Optional
from app.schemas.kline import Kline
from app.schemas.signal import Signal


def normalize_klines(raw_klines: List[Dict[str, Any]]) -> List[Kline]:
    """
    Преобразует сырые данные свечей от биржи в список объектов Kline.
    
    Args:
        raw_klines: Список словарей с данными свечей от биржи
        
    Returns:
        Список объектов Kline
        
    Example:
        >>> raw = [{"s": "BTCUSDT", "o": "50000", "h": "51000", ...}]
        >>> klines = normalize_klines(raw)
    """
    normalized = []
    
    for kline_data in raw_klines:
        try:
            kline = Kline(
                symbol=kline_data.get("s", ""),
                open=float(kline_data.get("o", 0)),
                high=float(kline_data.get("h", 0)),
                low=float(kline_data.get("l", 0)),
                close=float(kline_data.get("c", 0)),
                volume=float(kline_data.get("v", 0)),
                time=kline_data.get("t"),
                is_closed=kline_data.get("x", False)
            )
            normalized.append(kline)
        except (ValueError, KeyError, TypeError) as e:
            # Пропускаем некорректные данные
            continue
    
    return normalized


def generate_message(
    signal: Signal,
    ta_analysis: Optional[str] = None,
    signal_strength: Optional[str] = None,
    indicators_snapshot: Optional[Dict[str, Any]] = None,
    kline: Optional[Kline] = None
) -> str:
    """
    Генерирует форматированное сообщение для Telegram с информацией о сигнале.
    
    Args:
        signal: Объект сигнала (pump или dump)
        ta_analysis: Текст анализа технических индикаторов
        signal_strength: Сила сигнала (например, "Слабый", "Средний", "Сильный")
        indicators_snapshot: Снимок значений индикаторов
        kline: Последняя свеча
        
    Returns:
        Отформатированная строка сообщения в HTML формате
    """
    # Определяем эмодзи и цвет в зависимости от типа сигнала
    if signal.signal_type == "pump":
        emoji = "🚀"
        signal_type_ru = "ПАМП"
        color = "#00FF00"  # Зеленый
    else:
        emoji = "📉"
        signal_type_ru = "ДАМП"
        color = "#FF0000"  # Красный
    
    # Начало сообщения
    message_parts = [
        f"<b>{emoji} {signal_type_ru} ОБНАРУЖЕН!</b>",
        "",
        f"<b>Символ:</b> <code>{signal.symbol}</code>",
        f"<b>Изменение:</b> <b style='color:{color}'>{signal.percent:.2f}%</b>",
    ]
    
    # Добавляем информацию о текущей цене
    if kline:
        message_parts.extend([
            "",
            f"<b>Текущая цена:</b> <code>${kline.close:.8f}</code>",
            f"<b>Объем:</b> <code>{kline.volume:.2f}</code>",
        ])
    
    # Добавляем анализ технических индикаторов
    if ta_analysis:
        message_parts.extend([
            "",
            "<b>📊 Технический анализ:</b>",
            ta_analysis,
        ])
    
    # Добавляем силу сигнала
    if signal_strength:
        message_parts.extend([
            "",
            f"<b>Сила сигнала:</b> {signal_strength}",
        ])
    
    # Добавляем снимок индикаторов
    if indicators_snapshot:
        message_parts.extend([
            "",
            "<b>📈 Индикаторы:</b>",
        ])
        
        # RSI
        if "rsi" in indicators_snapshot:
            rsi = indicators_snapshot["rsi"]
            if hasattr(rsi, 'iloc'):
                rsi_value = rsi.iloc[-1] if len(rsi) > 0 else None
            else:
                rsi_value = rsi if isinstance(rsi, (int, float)) else None
            
            if rsi_value is not None:
                rsi_status = "🔴 Перекуплен" if rsi_value > 70 else "🟢 Перепродан" if rsi_value < 30 else "🟡 Нейтрально"
                message_parts.append(f"RSI: <code>{rsi_value:.2f}</code> {rsi_status}")
        
        # MACD
        if "macd" in indicators_snapshot and not indicators_snapshot["macd"].empty:
            macd_df = indicators_snapshot["macd"]
            if len(macd_df) > 0:
                last_macd = macd_df.iloc[-1]
                macd_line = last_macd.get("macd", 0)
                signal_line = last_macd.get("macd_signal", 0)
                histogram = last_macd.get("macd_histogram", 0)
                
                macd_signal = "🟢 Бычий" if histogram > 0 else "🔴 Медвежий"
                message_parts.append(
                    f"MACD: <code>{macd_line:.6f}</code> | "
                    f"Signal: <code>{signal_line:.6f}</code> | "
                    f"Hist: <code>{histogram:.6f}</code> {macd_signal}"
                )
        
        # ATR
        if "atr" in indicators_snapshot and not indicators_snapshot["atr"].empty:
            atr_df = indicators_snapshot["atr"]
            if len(atr_df) > 0:
                atr_value = atr_df.iloc[-1].get("atr", 0)
                message_parts.append(f"ATR: <code>{atr_value:.8f}</code>")
        
        # Pivot Points
        if "pivot_points" in indicators_snapshot and indicators_snapshot["pivot_points"]:
            pp = indicators_snapshot["pivot_points"]
            message_parts.append(
                f"Pivot: <code>{pp.get('pivot', 0):.8f}</code> | "
                f"R1: <code>{pp.get('r1', 0):.8f}</code> | "
                f"S1: <code>{pp.get('s1', 0):.8f}</code>"
            )
    
    # Добавляем предупреждение
    message_parts.extend([
        "",
        "<i>⚠️ Это не финансовая рекомендация. Торгуйте на свой риск.</i>",
    ])
    
    return "\n".join(message_parts)

