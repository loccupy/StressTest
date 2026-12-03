import logging
from datetime import datetime

from notifiers import get_notifier

from libs.connecting import Configuration

logger = logging.getLogger(__name__)


def write_error(trace_text):
    """Пишет ошибку теста (запись/сохранение/расхождение) в отдельный файл.

    Имя файла ошибок образуется из Configuration.filename (того же, что и файл теста,
    с тем же временем старта) добавлением суффикса _errors перед расширением.
    Каждая запись — время появления ошибки и её trace, отделены друг от друга
    пустой строкой (список).
    """
    try:
        # Тот же файл теста + суффикс _errors: пример test_03.12.26_15.30.45_errors.txt
        if Configuration.filename.lower().endswith('.txt'):
            errors_filename = Configuration.filename[:-4] + '_errors' + '.txt'
        else:
            errors_filename = Configuration.filename + '_errors.txt'

        now_str = datetime.now().replace(microsecond=0)
        with open(errors_filename, "a", errors="ignore", encoding='utf-8') as file:
            file.write(f"[{now_str}]\n{trace_text}\n\n")
    except Exception as e:
        logger.exception("Не получилось записать файл ошибок (%s)", e.args)
        print(f"Не получилось записать файл ошибок, ошибка {e.args}")


def message_in_out(string):
    try:
        telegram = get_notifier('telegram')
        telegram.notify(message=string,
                        token='7938367301:AAFXCHUuNB3VCuB1Xl7BAISUY7kLpMXAp7o',
                        chat_id=218940403)
    except Exception as e:
        logger.exception("Отправка в telegram не удалась (%s)", e.args)
        print(f"Невозможно отправить сообщение в телегу, ошибка {e.args}")


def write_file(string):
    try:
        print(string)
        with open(Configuration.filename, "a", errors="ignore", encoding='utf-8') as file:
            file.write(string)
    except Exception as e:
        logger.exception("Не получилось вывести сообщение/записать в log файл (%s)", e.args)
        print(f"Не получилось вывести сообщение в терминал или записать в log файл, ошибка {e.args}")
