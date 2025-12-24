"""
Главный модуль приложения.

Этот модуль является точкой входа приложения и отвечает за:
- Инициализацию скринера
- Обработку сигналов завершения
- Корректное завершение работы приложения
"""

import asyncio
import sys
import signal
from app.storage.configuration import logger
from app.screener import Screener


# Глобальный экземпляр скринера
screener = Screener()

# Событие для сигнала завершения работы
shutdown_event = asyncio.Event()


def signal_handler():
    """
    Обработчик сигналов для корректного завершения работы.
    
    Устанавливает событие shutdown_event, которое прерывает
    основной цикл работы приложения.
    """
    logger.info("Получен сигнал завершения (SIGINT/SIGTERM)")
    shutdown_event.set()


async def main() -> None:
    """
    Главная функция приложения.
    
    Запускает скринер и обрабатывает сигналы завершения работы.
    Обеспечивает корректное завершение всех компонентов приложения.
    """
    # Регистрируем обработчики сигналов (только для Unix-систем)
    loop = asyncio.get_running_loop()
    
    if sys.platform != 'win32':
        # На Unix-системах регистрируем обработчики сигналов
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(sig, signal_handler)
        logger.info("Обработчики сигналов зарегистрированы")
    else:
        # На Windows используем Ctrl+C (KeyboardInterrupt)
        logger.info("Запуск на Windows. Используйте Ctrl+C для остановки.")

    run_task = None  # Инициализируем для доступности вне try
    
    try:
        # Запускаем скринер в отдельной задаче
        logger.info("Запуск скринера...")
        run_task = asyncio.create_task(screener.run())

        # Ждем сигнала завершения
        # На Windows Ctrl+C вызывает KeyboardInterrupt здесь
        await shutdown_event.wait()

    except asyncio.CancelledError:
        logger.info("Главная задача отменена")
    except Exception as e:
        logger.critical(f"Критическая ошибка приложения: {e}", exc_info=True)
        raise
    finally:
        # Последовательность корректного завершения
        if run_task and not run_task.done():
            logger.debug("Отмена задачи screener.run()...")
            run_task.cancel()
            try:
                await run_task
            except asyncio.CancelledError:
                logger.info("Задача screener.run() успешно отменена")
            except Exception as e:
                logger.error(f"Ошибка при ожидании отмены задачи: {e}")

        logger.debug("Инициирование остановки скринера...")
        await screener.stop()
        logger.info("Завершение работы приложения выполнено успешно.")


if __name__ == "__main__":
    """
    Точка входа приложения.
    
    Запускает асинхронную функцию main() и обрабатывает исключения.
    """
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        # Корректная обработка Ctrl+C
        logger.info("Получен сигнал KeyboardInterrupt, завершение работы...")
    except Exception as e:
        logger.critical(f"Критическая ошибка приложения: {e}", exc_info=True)
        raise
