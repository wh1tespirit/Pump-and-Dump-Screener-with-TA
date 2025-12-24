"""
Модуль скринера для обнаружения пампов и дампов на бирже.

Этот модуль содержит основной класс Screener, который:
- Подписывается на поток свечей с биржи Bybit
- Анализирует изменения цен для обнаружения пампов/дампов
- Выполняет технический анализ с использованием индикаторов
- Отправляет уведомления в Telegram при обнаружении сигналов
"""

import asyncio
import time
from typing import Any, Optional, Dict, List

from app.parsers.bybit import BybitParser
from app.schemas.kline import Kline
from app.schemas.signal import Signal
from app.storage.configuration import logger, config
from app.ta_indicators import TechnicalIndicators
from app.telegram_notifier import send_telegram_message
from app.utils import generate_message, normalize_klines
from unicex import Exchange, IUniClient, Timeframe, get_uni_client
from unicex.utils import batched_list


class Screener:
    """
    Основной класс для скрининга торговых сигналов.
    
    Скринер анализирует поток свечей с биржи, определяет значительные
    изменения цен (пампы и дампы) и выполняет технический анализ
    для оценки силы сигнала.
    """
    
    def __init__(self):
        """
        Инициализирует скринер с настройками из конфигурации.
        """
        # Загружаем настройки из конфигурации
        self._interval: int = config.INTERVAL
        self._pump_percent: float = config.PUMP_PERCENT
        self._dump_percent: float = config.DUMP_PERCENT
        self._timeout: int = config.TIMEOUT
        self._chunk_size: int = config.CHUNK_SIZE
        self._volume_multiplier: float = config.VOLUME_MULTIPLIER
        self._storage_cache_size: int = config.STORAGE_CACHE_SIZE
        
        # Очередь для передачи данных от парсера к воркерам
        self._queue = asyncio.Queue()
        
        # Инициализация парсера Bybit
        self.parser = BybitParser(queue=self._queue)
        
        # Клиент для работы с биржей Bybit
        self._client: Optional[IUniClient] = None
        
        # Логгер для вывода информации
        self._logger = logger
        
        # Лок для синхронизации доступа к хранилищу
        self._lock = asyncio.Lock()
        
        # Хранилище данных по свечам для расчета индикаторов
        self._storage: Dict[str, List[Kline]] = {}
        
        # Активное хранилище, используемое воркерами для отслеживания пампов/дампов
        self._active_storage: Dict[str, List[Kline]] = {}
        
        # Таймауты по активам (чтобы не спамить сигналами)
        self._timeouts: Dict[str, float] = {}
        
        # Список задач воркеров
        self._workers: List[asyncio.Task] = []
        
        # Количество воркеров
        self._workers_count: Optional[int] = None

    
    async def _get_batched_tickers(self) -> List[List[str]]:
        """
        Получает тикеры с биржи и делит их на чанки для подписки.
        
        Returns:
            Список списков тикеров, разделенных на чанки
        """
        tickers = await self._client.futures_tickers()
        self._logger.info(f"Получено тикеров: {len(tickers)}")
        return batched_list(tickers, n=self._chunk_size)

    async def sync_settings(self):
        """
        Синхронизирует настройки из конфигурации.
        """
        self._interval = config.INTERVAL
        self._pump_percent = config.PUMP_PERCENT
        self._dump_percent = config.DUMP_PERCENT
        self._timeout = config.TIMEOUT
        self._chunk_size = config.CHUNK_SIZE
        self._volume_multiplier = config.VOLUME_MULTIPLIER
        self._storage_cache_size = config.STORAGE_CACHE_SIZE
        self._logger.debug("Настройки синхронизированы из конфигурации")

    async def run(self):
        """
        Запускает скринер и все его компоненты.
        
        Инициализирует клиент биржи, получает список тикеров,
        запускает воркеров для обработки данных и парсер для подписки на свечи.
        """
        try:
            # Инициализируем клиент биржи
            self._client = await get_uni_client(Exchange.BYBIT).create()
            self._logger.info("Клиент биржи Bybit инициализирован")
            
            # Получаем тикеры и делим на чанки
            batched_tickers = await self._get_batched_tickers()
            self._workers_count = len(batched_tickers) if len(batched_tickers) > 0 else 0

            # Запускаем воркеров
            if self._workers_count > 0:
                self._logger.info(f"Запуск скринера с {self._workers_count} воркерами...")

                # Создаем задачи для воркеров
                self._workers = [
                    asyncio.create_task(self._worker(i)) 
                    for i in range(self._workers_count)
                ]
                self._logger.info(f"Запущено {len(self._workers)} задач воркеров")
                
                # Запускаем парсер для подписки на свечи
                await self.parser.start(batched_tickers)
                self._logger.info("Парсер запущен, подписка на свечи активна")
            else:
                self._logger.warning("Нет доступных тикеров для запуска скринера")

        except Exception as e:
            self._logger.error(f"Ошибка при запуске скринера: {e}", exc_info=True)
            raise
    
    async def stop(self):
        """
        Останавливает скринер и все его компоненты.
        
        Выполняет корректное завершение работы:
        - Останавливает парсер
        - Отменяет все задачи воркеров
        - Ожидает обработки оставшихся элементов в очереди
        - Закрывает соединение с биржей
        """
        self._logger.info("Остановка скринера...")
        
        # Останавливаем парсер
        await self.parser.stop()
        self._logger.info("Парсер остановлен")
        
        if self._workers:
            # Отменяем все активные воркеры
            cancelled_count = 0
            for worker in self._workers:
                if not worker.done():
                    worker.cancel()
                    cancelled_count += 1
        
            self._logger.info(f"Отменено {cancelled_count} активных воркеров")
        
            # Ждем завершения всех воркеров
            await asyncio.gather(*self._workers, return_exceptions=True)
            self._logger.info("Все воркеры завершены")
        
        # Ждем обработки оставшихся элементов в очереди
        queue_size = self._queue.qsize()
        if queue_size > 0:
            self._logger.info(f"Ожидание обработки {queue_size} элементов в очереди...")
            try:
                await asyncio.wait_for(self._queue.join(), timeout=5.0)
                self._logger.info("Очередь успешно обработана")
            except asyncio.TimeoutError:
                remaining = self._queue.qsize()
                self._logger.warning(f"Таймаут обработки очереди, осталось {remaining} элементов")
        
        # Закрываем клиент
        if self._client:
            try:
                await self._client.close_connection()
                self._logger.info("Соединение с биржей закрыто")
            except Exception as e:
                self._logger.error(f"Ошибка при закрытии соединения: {e}")

        # Очищаем списки
        self._workers.clear()
        self._logger.info("Скринер успешно остановлен")
    
    async def _worker(self, worker_id: int):
        """
        Воркер для обработки данных из очереди.
        
        Берет свечи из очереди, анализирует их на наличие пампов/дампов,
        выполняет технический анализ и отправляет уведомления в Telegram.
        
        Args:
            worker_id: Уникальный идентификатор воркера
        """
        self._logger.info(f"Воркер-{worker_id} запущен")
        
        while True:
            try:
                # Получаем свечу из очереди
                kline: Kline = await self._queue.get()
                
                try:
                    # Обрабатываем свечу и проверяем на наличие сигнала
                    signal = await self.process_kline(kline)
                    
                    if signal:
                        self._logger.debug(
                            f"Обнаружен сигнал {signal.signal_type} по {signal.symbol}: {signal.percent:.2f}%"
                        )
                        
                        # Выполняем детальный технический анализ
                        analysis = await self.process_signal(kline, signal)
                        
                        if analysis:
                            # Генерируем сообщение для Telegram
                            message_text = generate_message(
                                signal=signal,
                                ta_analysis=analysis["ta_analysis"],
                                signal_strength=analysis["signal_strength"],
                                indicators_snapshot=analysis["raw_indicators"],
                                kline=kline,
                            )
                            
                            # Отправляем сообщение в Telegram (синхронная функция в отдельном потоке)
                            sent = await asyncio.to_thread(send_telegram_message, message_text)

                            if sent:
                                self._logger.info(
                                    f"Сигнал {signal.signal_type} по {signal.symbol} успешно отправлен в Telegram"
                                )
                            else:
                                self._logger.warning(
                                    f"Не удалось отправить сигнал {signal.signal_type} по {signal.symbol}"
                                )
                        else:
                            self._logger.debug(
                                f"Анализ сигнала {signal.signal_type} по {signal.symbol} не выполнен"
                            )
                            
                except Exception as e:
                    self._logger.error(
                        f"Ошибка воркера-{worker_id} при обработке свечи: {e}", 
                        exc_info=True
                    )
                finally:
                    # Помечаем задачу как выполненную
                    self._queue.task_done()
                    
            except asyncio.CancelledError:
                self._logger.info(f"Воркер-{worker_id} отменен")
                break
            except Exception as e:
                self._logger.error(f"Критическая ошибка воркера-{worker_id}: {e}", exc_info=True)

    async def process_kline(self, kline: Kline) -> Optional[Signal]:
        """
        Обрабатывает полученную свечу и определяет наличие сигнала памп/дамп.
        
        Алгоритм:
        1. Сохраняет закрытые свечи в хранилище
        2. Проверяет таймаут для символа (чтобы не спамить)
        3. Вычисляет минимальную и максимальную цены за интервал
        4. Определяет процент изменения цены
        5. Сравнивает с пороговыми значениями
        
        Args:
            kline: Объект свечи для обработки
            
        Returns:
            Объект Signal если обнаружен памп/дамп, иначе None
        """
        # Обновляем хранилище только для закрытых свечей
        if kline.is_closed:
            async with self._lock:
                if kline.symbol not in self._storage:
                    self._storage[kline.symbol] = []
                
                # Добавляем свечу в хранилище
                self._storage[kline.symbol].append(kline)
                
                # Ограничиваем размер хранилища
                self._storage[kline.symbol] = self._storage[kline.symbol][-self._storage_cache_size:]
                
                # Обновляем активное хранилище (последние N свечей)
                self._active_storage[kline.symbol] = self._storage[kline.symbol][-self._interval:]

        # Проверяем наличие достаточного количества данных для анализа
        if kline.symbol not in self._active_storage:
            return None
        
        active_klines = self._active_storage[kline.symbol]
        if len(active_klines) < self._interval:
            return None

        # Проверяем таймаут (чтобы не отправлять сигналы слишком часто)
        current_time = time.time()
        if (kline.symbol in self._timeouts and 
            self._timeouts[kline.symbol] + self._timeout > current_time):
            return None

        # Вычисляем минимальную и максимальную цены за интервал
        min_price = min(k.low for k in active_klines)
        max_price = max(k.high for k in active_klines)

        # Вычисляем изменение цены в долях (для сравнения с конфигурацией)
        pump_ratio = (kline.close / min_price - 1)  # Доля изменения
        dump_ratio = (max_price / kline.close - 1)  # Доля изменения
        
        # Вычисляем проценты для отображения и Signal
        pump_percents = pump_ratio * 100
        dump_percents = dump_ratio * 100

        # Проверяем наличие памп-сигнала (сравниваем доли с долями)
        if pump_ratio >= self._pump_percent:
            self._timeouts[kline.symbol] = current_time
            self._logger.info(
                f"🚀 ПАМП обнаружен: {kline.symbol} - {pump_percents:.2f}% "
                f"(мин: {min_price:.8f}, текущая: {kline.close:.8f})"
            )
            return Signal(
                signal_type='pump',
                symbol=kline.symbol,
                percent=pump_percents
            )
        
        # Проверяем наличие дамп-сигнала (сравниваем доли с долями)
        elif dump_ratio >= self._dump_percent:
            self._timeouts[kline.symbol] = current_time
            self._logger.info(
                f"📉 ДАМП обнаружен: {kline.symbol} - {dump_percents:.2f}% "
                f"(макс: {max_price:.8f}, текущая: {kline.close:.8f})"
            )
            return Signal(
                signal_type='dump',
                symbol=kline.symbol,
                percent=dump_percents
            )
        
        return None


    async def process_signal(self, kline: Kline, signal: Signal) -> Optional[Dict[str, Any]]:
        """
        Выполняет детальный анализ технических индикаторов по сигналу.
        
        Получает исторические данные, рассчитывает индикаторы (RSI, MACD, ATR, Pivot Points)
        и определяет силу сигнала на основе анализа индикаторов.
        
        Args:
            kline: Последняя свеча
            signal: Обнаруженный сигнал (памп или дамп)
            
        Returns:
            Словарь с результатами анализа:
            - ta_analysis: Текстовый анализ технических индикаторов
            - signal_strength: Сила сигнала (Слабый/Средний/Сильный)
            - raw_indicators: Сырые данные индикаторов
        """
        if not self._client:
            self._logger.warning("Клиент биржи не инициализирован, пропуск анализа сигнала")
            return None

        # 1. Получаем минутные свечи для расчета индикаторов
        # Нужно достаточно истории для стабилизации индикаторов (RSI, MACD)
        limit = 300
        
        # Сначала проверяем кэш
        candles_1m = self._storage.get(kline.symbol, []).copy()
        
        # Если в кэше недостаточно данных, запрашиваем с биржи
        if len(candles_1m) < limit:
            try:
                fetched_candles = await self._client.futures_klines(
                    symbol=kline.symbol,
                    interval=Timeframe.MIN_1,
                    limit=limit
                )
                candles_1m = normalize_klines(fetched_candles)
                self._logger.debug(
                    f"Получено {len(candles_1m)} минутных свечей для {kline.symbol}"
                )
            except Exception as e:
                self._logger.error(
                    f"Ошибка получения минутных свечей для {kline.symbol}: {e}"
                )
                return None

        # Проверяем минимальный порог данных
        if len(candles_1m) < 50:
            self._logger.debug(
                f"Недостаточно минутных свечей для {kline.symbol}: {len(candles_1m)}"
            )
            return None

        # 2. Получаем дневные свечи для расчета Pivot Points
        candles_1d = []
        try:
            candles_1d_raw = await self._client.futures_klines(
                symbol=kline.symbol,
                interval=Timeframe.DAY_1,
                limit=10  # Достаточно для расчета pivot points
            )
            candles_1d = normalize_klines(candles_1d_raw)
        except Exception as e:
            self._logger.warning(
                f"Ошибка получения дневных свечей для {kline.symbol}: {e}. "
                "Продолжаем без pivot points"
            )

        # 3. Рассчитываем технические индикаторы
        try:
            ti = TechnicalIndicators(
                candles_1m=candles_1m,
                candles_1d=candles_1d
            )
            indicators = ti.calculate_all()
        except Exception as e:
            self._logger.error(
                f"Ошибка расчета индикаторов для {kline.symbol}: {e}", 
                exc_info=True
            )
            return None
        
        # 4. Анализируем индикаторы и определяем силу сигнала
        # Передаем текущую цену для анализа pivot points
        current_price = kline.close
        ta_analysis, signal_strength = self._analyze_indicators(
            indicators, 
            signal, 
            current_price
        )
        
        # 5. Формируем результат
        return {
            "ta_analysis": ta_analysis,
            "signal_strength": signal_strength,
            "raw_indicators": indicators
        }
    
    def _analyze_indicators(
        self, 
        indicators: Dict[str, Any], 
        signal: Signal,
        current_price: float
    ) -> tuple[str, str]:
        """
        Анализирует технические индикаторы и определяет силу сигнала.
        
        Args:
            indicators: Словарь с рассчитанными индикаторами
            signal: Обнаруженный сигнал
            current_price: Текущая цена актива (для анализа pivot points)
            
        Returns:
            Кортеж (текстовый анализ, сила сигнала)
        """
        analysis_parts = []
        strength_score = 0
        
        # Анализ RSI
        rsi = indicators.get("rsi")
        if rsi is not None and hasattr(rsi, 'iloc') and len(rsi) > 0:
            rsi_value = rsi.iloc[-1]
            
            if signal.signal_type == "pump":
                if rsi_value > 75:
                    analysis_parts.append(f"RSI сильно перекуплен ({rsi_value:.2f}) - высокая вероятность коррекции")
                    strength_score -= 2
                elif rsi_value > 70:
                    analysis_parts.append(f"RSI перекуплен ({rsi_value:.2f}) - возможна коррекция")
                    strength_score -= 1
                elif rsi_value < 40:
                    analysis_parts.append(f"RSI в зоне роста ({rsi_value:.2f}) - хороший потенциал")
                    strength_score += 1
                else:
                    analysis_parts.append(f"RSI умеренный ({rsi_value:.2f})")
            else:  # dump
                if rsi_value < 25:
                    analysis_parts.append(f"RSI сильно перепродан ({rsi_value:.2f}) - высокая вероятность отскока")
                    strength_score -= 2
                elif rsi_value < 30:
                    analysis_parts.append(f"RSI перепродан ({rsi_value:.2f}) - возможен отскок")
                    strength_score -= 1
                elif rsi_value > 60:
                    analysis_parts.append(f"RSI в зоне падения ({rsi_value:.2f}) - хороший потенциал")
                    strength_score += 1
                else:
                    analysis_parts.append(f"RSI умеренный ({rsi_value:.2f})")
        
        # Анализ MACD
        macd_df = indicators.get("macd")
        if macd_df is not None and not macd_df.empty and len(macd_df) > 0:
            last_macd = macd_df.iloc[-1]
            histogram = last_macd.get("macd_histogram", 0)
            
            if signal.signal_type == "pump":
                if histogram > 0:
                    analysis_parts.append("MACD показывает бычий тренд")
                    strength_score += 1
                else:
                    analysis_parts.append("MACD показывает медвежий тренд")
                    strength_score -= 1
            else:  # dump
                if histogram < 0:
                    analysis_parts.append("MACD показывает медвежий тренд")
                    strength_score += 1
                else:
                    analysis_parts.append("MACD показывает бычий тренд")
                    strength_score -= 1
        
        # Анализ ATR (волатильность)
        atr_df = indicators.get("atr")
        if atr_df is not None and not atr_df.empty and len(atr_df) > 0:
            atr_value = atr_df.iloc[-1].get("atr", 0)
            if atr_value > 0 and current_price > 0:
                # Рассчитываем относительный ATR (ATR в процентах от цены)
                relative_atr = atr_value / current_price
                atr_threshold = 0.001  # Порог 0.1% для высокой волатильности
                
                if relative_atr >= atr_threshold:
                    analysis_parts.append(
                        f"Высокая волатильность (ATR: {relative_atr*100:.2f}% от цены)"
                    )
                else:
                    analysis_parts.append(
                        f"Низкая волатильность (ATR: {relative_atr*100:.2f}% от цены)"
                    )
        
        # Анализ Pivot Points
        pivot_points = indicators.get("pivot_points")
        if pivot_points and current_price > 0:
            pivot = pivot_points.get("pivot", 0)
            r1 = pivot_points.get("r1", 0)
            s1 = pivot_points.get("s1", 0)
            
            # Определяем положение цены относительно pivot
            if current_price > pivot:
                pivot_position = "над pivot"
                if signal.signal_type == "pump":
                    analysis_parts.append(
                        f"Цена {pivot_position} ({current_price:.8f} > {pivot:.8f}) - бычий сигнал"
                    )
                    strength_score += 1
                else:
                    analysis_parts.append(
                        f"Цена {pivot_position} ({current_price:.8f} > {pivot:.8f}) - возможна коррекция"
                    )
            else:
                pivot_position = "под pivot"
                if signal.signal_type == "dump":
                    analysis_parts.append(
                        f"Цена {pivot_position} ({current_price:.8f} < {pivot:.8f}) - медвежий сигнал"
                    )
                    strength_score += 1
                else:
                    analysis_parts.append(
                        f"Цена {pivot_position} ({current_price:.8f} < {pivot:.8f}) - возможен отскок"
                    )
            
            # Добавляем информацию об уровнях
            if signal.signal_type == "pump":
                analysis_parts.append(f"Уровни: Pivot {pivot:.8f}, R1 {r1:.8f}")
            else:
                analysis_parts.append(f"Уровни: Pivot {pivot:.8f}, S1 {s1:.8f}")
        
        # Определяем силу сигнала на основе score
        if strength_score >= 1:
            signal_strength = "🟢 Сильный"
        elif strength_score == 0:
            signal_strength = "🟡 Средний"
        else:
            signal_strength = "🔴 Слабый"
        
        # Формируем текстовый анализ
        if analysis_parts:
            ta_analysis = "\n".join(analysis_parts)
        else:
            ta_analysis = "Недостаточно данных для полного анализа"
        
        return ta_analysis, signal_strength

 