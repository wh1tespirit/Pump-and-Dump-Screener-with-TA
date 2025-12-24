"""
Модуль парсера для работы с WebSocket API биржи Bybit.

Этот модуль обеспечивает подписку на поток свечей через WebSocket
и передачу данных в очередь для дальнейшей обработки.
"""

import asyncio
from typing import List, Optional
from unicex import Exchange, IUniWebsocketManager, KlineDict, get_uni_websocket_manager
from unicex.enums import Timeframe
from app.schemas.kline import Kline
from app.storage.configuration import logger


class BybitParser:
    """
    Парсер для получения данных свечей с биржи Bybit через WebSocket.
    
    Класс управляет несколькими WebSocket соединениями для подписки
    на поток свечей различных торговых пар.
    """
    
    def __init__(self, queue: asyncio.Queue):
        """
        Инициализирует парсер.
        
        Args:
            queue: Асинхронная очередь для передачи полученных свечей
        """
        self.queue = queue
        self._logger = logger
        self._ws_list: List[IUniWebsocketManager] = []
        self._ws_tasks: List[asyncio.Task] = []
    
    async def start(self, batched_tickers: List[List[str]]):
        """
        Запускает WebSocket соединения для подписки на свечи.
        
        Args:
            batched_tickers: Список списков тикеров, разделенных на чанки
        """
        try:
            # Инициализируем WebSocket соединения
            await self.init_sockets(batched_tickers)
            self._logger.info(f"Инициализировано {len(self._ws_list)} WebSocket соединений")

            # Запускаем каждое соединение в отдельной задаче
            for i, ws in enumerate(self._ws_list):
                task = asyncio.create_task(ws.start())
                self._ws_tasks.append(task)
                self._logger.debug(f"Запущено WebSocket соединение #{i+1}")
                # Небольшая задержка между запусками для избежания перегрузки
                await asyncio.sleep(1)
                
            self._logger.info(f"Всего запущено {len(self._ws_tasks)} задач WebSocket")
            
        except Exception as e:
            self._logger.error(f"Ошибка при запуске парсера: {e}", exc_info=True)
            raise

    async def stop(self):
        """
        Останавливает все WebSocket соединения и задачи.
        
        Выполняет корректное завершение работы:
        - Отменяет все задачи WebSocket
        - Останавливает все соединения
        - Очищает списки
        """
        self._logger.info("Остановка парсера...")
        
        # Отменяем все задачи WebSocket
        tasks_to_wait: List[asyncio.Task] = []

        if self._ws_tasks:
            for task in self._ws_tasks:
                if not task.done():
                    task.cancel()
                    tasks_to_wait.append(task)
                
        if tasks_to_wait:
            results = await asyncio.gather(*tasks_to_wait, return_exceptions=True)
            for task_result in results:
                if isinstance(task_result, asyncio.CancelledError):
                    continue
                if isinstance(task_result, Exception):
                    self._logger.warning(
                        f"Исключение при отмене задачи WebSocket: {task_result}"
                    )

        # Останавливаем все WebSocket соединения
        stop_tasks = []

        if self._ws_list:
            for i, ws in enumerate(self._ws_list):
                task = asyncio.create_task(ws.stop())
                stop_tasks.append(task)
                self._logger.debug(f"Остановка WebSocket соединения #{i+1}")
                await asyncio.sleep(0.5)  # Небольшая задержка между остановками
        
        if stop_tasks:
            results = await asyncio.gather(*stop_tasks, return_exceptions=True)
            for task_result in results:
                if isinstance(task_result, asyncio.CancelledError):
                    continue
                if isinstance(task_result, Exception):
                    self._logger.warning(
                        f"Исключение при остановке WebSocket: {task_result}"
                    )
        
        # Очищаем списки
        self._ws_list.clear()
        self._ws_tasks.clear()
        self._logger.info("Парсер остановлен")
    
    async def init_sockets(self, batched_tickers: List[List[str]]):
        """
        Инициализирует WebSocket соединения для каждого чанка тикеров.
        
        Args:
            batched_tickers: Список списков тикеров, разделенных на чанки
        """
        for i, chunk in enumerate(batched_tickers):
            ws_manager = get_uni_websocket_manager(Exchange.BYBIT)()
            ws = ws_manager.futures_klines(
                callback=self.handle_response,
                timeframe=Timeframe.MIN_1,
                symbols=chunk
            )
            self._ws_list.append(ws)
            self._logger.debug(
                f"Инициализирован WebSocket для чанка #{i+1} "
                f"({len(chunk)} тикеров)"
            )
    
    async def handle_response(self, data: KlineDict):
        """
        Обрабатывает полученные данные свечи от WebSocket.
        
        Преобразует сырые данные в объект Kline и помещает его в очередь
        для дальнейшей обработки воркерами.
        
        Args:
            data: Словарь с данными свечи от биржи
        """
        try:
            kline = Kline(
                symbol=data["s"],
                open=float(data["o"]),
                high=float(data["h"]),
                low=float(data["l"]),
                close=float(data["c"]),
                volume=float(data["v"]),
                time=data.get("t"),
                is_closed=data.get("x", False)
            )
            await self.queue.put(kline)
        except (KeyError, ValueError, TypeError) as e:
            self._logger.warning(f"Ошибка обработки данных свечи: {e}, данные: {data}")
