import datetime
from time import sleep, monotonic

from libs.read_log import (read_time_correction_log, read_self_diagnostic_logs,
                           read_on_off_log, read_voltage_of_any_phase_for_ozz, check_free_stack_space)
from libs.set_parameters import set_limiters, verify_limiters, set_data, verify_data
from libs.write_file import write_file, message_in_out


def _header(title):
    """Возвращает строку-заголовок с выравниванием по центру, обрамлённую символами '_'."""
    width = 59
    text_width = width - 1  # минус пробел в начале
    left = (text_width - len(title)) // 2
    right = text_width - left - len(title)
    return f' {"_" * left}{title}{"_" * right}\n'


def _interruptible_sleep(seconds, should_stop):
    """Спит пошагово, возвращая True, если сон прерван остановкой теста."""
    deadline = monotonic() + seconds
    while True:
        remaining = deadline - monotonic()
        if remaining <= 0:
            return False
        if should_stop():
            return True
        sleep(min(0.5, remaining))


def write_and_verify_limiters(reader):
    """Операции с записью в счётчик и проверкой записи.

    Выполняет три операции, отделённые от чтения журналов (здесь идёт единственная
    запись в прибор):
      1) после выключения/включения реле заново считывает лимитеры и сверяет их с
         значениями, записанными в прошлом цикле, — проверка сохранности после
         power-cycle: verify_limiters(reader, phase="after_cycle"). Делается ДО set_limiters, иначе _store.recorded уже
         перезапишется текущими значениями и сравнивать будет не с чем;
      2) записывает лимитеры (set_limiters);
      3) сверяет только что записанное read-back: verify_limiters(reader, phase="readback").

    Возвращает тройку строк для лога:
    (сохранность_после_выкл_вкл, результат_записи, результат_сверки_записи).
    """
    limiters_after_cycle = verify_limiters(reader, phase="after_cycle")
    limiters = set_limiters(reader)
    limiters_verify = verify_limiters(reader, phase="readback")
    return limiters_after_cycle, limiters, limiters_verify


def write_and_verify_data(reader):
    """Операции с записью данных (передаточных коэффициентов) и проверкой записи.

    Аналог write_and_verify_limiters, но для GXDLMSData:
      1) verify_data(reader, phase="after_cycle") — сохранность прошлого цикла (до set_data);
      2) set_data(reader) — запись новых значений;
      3) verify_data(reader, phase="readback") — сверка только что записанного.

    Возвращает тройку строк для лога:
    (сохранность_после_выкл_вкл, результат_записи, результат_сверки_записи).
    """
    data_after_cycle = verify_data(reader, phase="after_cycle")
    data = set_data(reader)
    data_verify = verify_data(reader, phase="readback")
    return data_after_cycle, data, data_verify


def read_and_write_logs(reader, counter_number, count, sleep_time_after_disconnect,
                        sleep_time_after_reconnect):
    """Считывает все логи со счетчика, записывает их в файл и возвращает время успешного чтения."""
    time_correction_log = read_time_correction_log(reader)
    self_diagnostic_logs = read_self_diagnostic_logs(reader)
    check_phase_for_ozz = read_voltage_of_any_phase_for_ozz(reader)
    on_off_logs = read_on_off_log(reader)
    free_stack_space = check_free_stack_space(reader)
    limiters_after_cycle, limiters, limiters_verify = write_and_verify_limiters(reader)
    data_after_cycle, data, data_verify = write_and_verify_data(reader)
    time_for_success = str(datetime.datetime.now().replace(microsecond=0))

    write_file(build_log_text(counter_number, time_for_success, count,
                              sleep_time_after_disconnect, sleep_time_after_reconnect,
                              self_diagnostic_logs, check_phase_for_ozz,
                              on_off_logs, time_correction_log, free_stack_space,
                              limiters_after_cycle, limiters, limiters_verify,
                              data_after_cycle, data, data_verify))
    return time_for_success


def build_log_text(counter_number, time_for_success, count, sleep_time_after_disconnect,
                   sleep_time_after_reconnect, self_diagnostic_logs, check_phase_for_ozz,
                   on_off_logs, time_correction_log, free_stack_space,
                   limiters_after_cycle, limiters, limiters_verify,
                   data_after_cycle, data, data_verify):
    """Собирает текст лога успешного соединения со всеми считанными данными."""
    return (f'>> Соединение с ведомым счетчиком № {counter_number} установлено!!! \n'
            f' Реальное время: {time_for_success} >> Итерация выкл/вкл №{count}\n'
            f' Время ожидания после дисконнекта >> {sleep_time_after_disconnect}\n'
            f' Время ожидания после реконнекта >> {sleep_time_after_reconnect}\n\n'
            # f'{_header("SELF_DIAGNOSTIC_LOGS")}'
            # f'{self_diagnostic_logs}\n\n'
            # f'{_header("CHECK VOLTAGE PHASE C")}'
            # f'{check_phase_for_ozz}\n\n'
            # f'{_header("ON/OFF_ACTIVITIES")}'
            # f'{on_off_logs}\n\n'
            # f'{_header("TIME CORRECTION LOG")}'
            # f'{time_correction_log}\n\n'
            f'{_header("FREE STACK SPACE")}'
            f'{free_stack_space}\n\n'
            f'{_header("LIMITERS_AFTER_ON_OFF")}'
            f'{limiters_after_cycle}\n\n'
            f'{_header("SET_LIMITERS")}'
            f'{limiters}\n\n'
            f'{_header("VERIFY_LIMITERS")}'
            f'{limiters_verify}\n\n'
            f'{_header("DATA_AFTER_ON_OFF")}'
            f'{data_after_cycle}\n\n'
            f'{_header("SET_DATA")}'
            f'{data}\n\n'
            f'{_header("VERIFY_DATA")}'
            f'{data_verify}\n\n'
            f'{'*' * 59}\n\n\n')


def loop_after_exception(count, connect, counter_number, device_type,
                         sleep_time_after_disconnect, sleep_time_after_reconnect,
                         should_stop=None):
    """Повторяет подключение до 11 раз после неудачи, логируя попытки на 5-й и 10-й.

    should_stop — вызываемая функция, возвращающая True, когда нужно остановить тест.
    """
    if should_stop is None:
        should_stop = lambda: False
    i = 1
    res = connect
    setting = res[1]
    reader = res[0]
    while i < 12:
        if should_stop():
            break
        try:
            if not setting.media.isOpen():
                setting.media.open()
            reader.initializeConnection()
            assert reader.deviceType == device_type
            if _interruptible_sleep(10, should_stop):
                setting.media.close()
                break
            time_for_success = read_and_write_logs(reader, counter_number, count,
                                                   sleep_time_after_disconnect,
                                                   sleep_time_after_reconnect)

            message_in_out(
                f'>> Удачное соединение после {i}-го неудачного. Реальное время: {time_for_success}')

            reader.disconnect()
            setting.media.close()
            break
        except Exception as e:
            setting.media.close()
            i += 1
            if i == 5:
                time_5 = str(datetime.datetime.now().replace(microsecond=0))
                error_5 = e.args

                write_file(f'>> Долгий старт ИПУ!\n Неудачное соединение №{i} со счетчиком № {counter_number}\n'
                           f' С ошибкой {error_5} \n'
                           f' Реальное время: {time_5} >> Итерация выкл/вкл №{count}\n\n')

                message_in_out(
                    f'Долгий старт ИПУ\n Ошибка >> {error_5} в {time_5}\n Итерация выкл/вкл №{count}')

            elif i == 10:
                time_10 = str(datetime.datetime.now().replace(microsecond=0))
                error_10 = e.args

                write_file(f'>> Зависание ИПУ\n Неудачное соединение №{i} со счетчиком № {counter_number}\n'
                           f' C ошибкой >> {error_10}\n'
                           f' Реальное время: {time_10} >> Итерация вкл/выкл №{count}\n'
                           f' Будет произведена еще одна попытка подключения, в случае неудачи - переход на цикл '
                           f'выкл/вкл \n\n')

                message_in_out(
                    f'Зависание ИПУ\n Ошибка >> {error_10} в {time_10}\n Итерация выкл/вкл №{count}')
            continue
    return i


def slave_counter_loop(connect, i, count, sleep_time_after_disconnect,
                       sleep_time_after_reconnect, counter_number, device_type):
    """Выполняет чтение логов с ведомого счетчика; при i==12 ждёт 10 сек перед подключением."""
    res = connect
    setting = res[1]
    reader = res[0]
    try:
        if not setting.media.isOpen():
            setting.media.open()
        reader.initializeConnection()

        if i == 12:
            sleep(10)
            assert reader.deviceType == device_type
            read_and_write_logs(reader, counter_number, count,
                                                   sleep_time_after_disconnect,
                                                   sleep_time_after_reconnect)
            i = 0
            reader.disconnect()
            setting.media.close()
        else:
            if reader.deviceType != device_type:
                write_file(f'>> ТИП СЧЕТЧИКА НЕ СООТВЕТСТВУЕТ\n'
                           f'___________________________________________________________\n\n')
                reader.close()
                raise Exception("ТИП СЧЕТЧИКА НЕ СООТВЕТСТВУЕТ")

            read_and_write_logs(reader, counter_number, count,
                                sleep_time_after_disconnect, sleep_time_after_reconnect)

            reader.disconnect()
            setting.media.close()
            return i
    except Exception:
        setting.media.close()
        raise


def main_loop(connect, i, count, sleep_time_after_disconnect, sleep_time_after_reconnect, counter_number, device_type,
              should_stop=None):
    """Точка входа цикла теста: вызывает slave_counter_loop, при ошибке запускает loop_after_exception."""
    try:
        i = slave_counter_loop(connect, i, count, sleep_time_after_disconnect, sleep_time_after_reconnect,
                               counter_number,
                               device_type)
    except Exception as e:
        error_1 = e.args

        time_1 = str(datetime.datetime.now().replace(microsecond=0))
        write_file(f'ALARM! ALARM! ALARM! ALARM! ALARM! ALARM! ALARM! ALARM! ALARM! ALARM! ALARM! ALARM!'
                   f' ALARM! ALARM! ALARM! ALARM! ALARM! ALARM! ALARM! ALARM! ALARM! ALARM! ALARM! ALARM!'
                   f' ALARM! ALARM! ALARM! ALARM! ALARM! ALARM! ALARM! ALARM! ALARM! ALARM! \n'
                   f'>> Соединение с ведомым счетчиком № {counter_number} не установлено!!!\n'
                   f' Ошибка >> {error_1}. Попытка подключения № 1  \n'
                   f' Реальное время: {time_1} >> Итерация выкл/вкл №{count}\n'
                   f' Время ожидания после дисконнекта >> {sleep_time_after_disconnect}\n'
                   f' Время ожидания после реконнекта >> {sleep_time_after_reconnect}\n\n')

        if error_1 == ('ТИП СЧЕТЧИКА НЕ СООТВЕТСТВУЕТ',):
            raise Exception(f'ТИП СЧЕТЧИКА <<{counter_number}>> НЕ СООТВЕТСТВУЕТ. ОСТАНОВКА ТЕСТА!')

        message_in_out(
            f'Соединение не установлено!Ошибка >> {error_1}\n Реальное время: {time_1}\n Итерация выкл/вкл №{count}')

        i = loop_after_exception(count, connect, counter_number, device_type,
                                 sleep_time_after_disconnect, sleep_time_after_reconnect,
                                 should_stop=should_stop)
    return i
