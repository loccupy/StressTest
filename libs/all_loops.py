import datetime
from time import sleep

from libs.connecting import Configuration
from libs.read_log import (read_time_correction_log, read_self_diagnostic_logs,
                           read_on_off_log, read_voltage_of_any_phase_for_ozz, check_free_stack_space)
from libs.set_parameters import (set_limiters, verify_limiters, set_data, verify_data,
                                 set_profile_generic, verify_profile_generic,
                                 set_activity_calendar, verify_activity_calendar)
from libs.utils import interruptible_sleep
from libs.write_file import write_file, message_in_out


def _header(title):
    """Возвращает строку-заголовок с выравниванием по центру, обрамлённую символами '_'."""
    width = 59
    text_width = width - 1  # минус пробел в начале
    left = (text_width - len(title)) // 2
    right = text_width - left - len(title)
    return f' {"_" * left}{title}{"_" * right}\n'


def write_and_verify_limiters(reader, counter=None):
    """Операции с записью лимитеров в счётчик и проверкой записи.

    Выполняет три операции, отделённые от чтения журналов (данные пишутся отдельно
    функцией write_and_verify_data):
      1) после выключения/включения реле заново считывает лимитеры и сверяет их с
         значениями этого же счётчика, записанными в прошлом цикле, — проверка
         сохранности после power-cycle: verify_limiters(reader, phase="after_cycle").
         Делается ДО set_limiters, иначе «план» уже перезапишется текущими значениями
         и сравнивать будет не с чем;
      2) записывает лимитеры (set_limiters);
      3) сверяет только что записанное read-back: verify_limiters(reader, phase="readback").

    counter — имя ведомого счётчика («ПЕРВЫЙ»…«ШЕСТОЙ»): передаётся дальше, чтобы
    «план» и фактические показания для каждой из двух фаз сверки хранились в
    отдельной ячейке СВОЕГО счётчика и не подмешивались к следующему ведомому.

    Возвращает тройку строк для лога:
    (сохранность_после_выкл_вкл, результат_записи, результат_сверки_записи).
    """
    limiters_after_cycle = verify_limiters(reader, phase="after_cycle", counter=counter)
    limiters = set_limiters(reader, counter)
    limiters_verify = verify_limiters(reader, phase="readback", counter=counter)
    return limiters_after_cycle, limiters, limiters_verify


def write_and_verify_data(reader, counter=None):
    """Операции с записью данных (передаточных коэффициентов) и проверкой записи.

    Аналог write_and_verify_limiters, но для GXDLMSData:
      1) verify_data(reader, phase="after_cycle") — сохранность прошлого цикла (до set_data);
      2) set_data(reader) — запись новых значений;
      3) verify_data(reader, phase="readback") — сверка только что записанного.

    counter — имя ведомого счётчика: передаётся дальше для хранения сверяемых
    значений в отдельной ячейке СВОЕГО счётчика.

    Возвращает тройку строк для лога:
    (сохранность_после_выкл_вкл, результат_записи, результат_сверки_записи).
    """
    data_after_cycle = verify_data(reader, phase="after_cycle", counter=counter)
    data = set_data(reader, counter)
    data_verify = verify_data(reader, phase="readback", counter=counter)
    return data_after_cycle, data, data_verify


def write_and_verify_profile_generic(reader, counter=None):
    """Операции с записью captureObjects профиля и проверкой записи.

    Аналог write_and_verify_limiters/write_and_verify_data, но для
    GXDLMSProfileGeneric (атрибут 3):
      1) verify_profile_generic(reader, phase="after_cycle") — сохранность прошлого
         цикла (до set_profile_generic);
      2) set_profile_generic(reader) — запись случайных captureObjects;
      3) verify_profile_generic(reader, phase="readback") — сверка только что записанного.

    counter — имя ведомого счётчика: передаётся дальше для хранения сверяемых
    значений в отдельной ячейке СВОЕГО счётчика.

    Возвращает тройку строк для лога:
    (сохранность_после_выкл_вкл, результат_записи, результат_сверки_записи).
    """
    profile_after_cycle = verify_profile_generic(reader, phase="after_cycle", counter=counter)
    profile = set_profile_generic(reader, counter)
    profile_verify = verify_profile_generic(reader, phase="readback", counter=counter)
    return profile_after_cycle, profile, profile_verify


def write_and_verify_activity_calendar(reader, counter=None):
    """Операции с записью тарифного расписания (Activity Calendar) и проверкой.

    Аналог write_and_verify_profile_generic, но для GXDLMSActivityCalendar:
      1) verify_activity_calendar(reader, phase="after_cycle") — сохранность прошлого
         цикла (до set_activity_calendar);
      2) set_activity_calendar(reader) — пассивный календарь -> активация -> ещё
         один пассивный календарь;
      3) verify_activity_calendar(reader, phase="readback") — сверка только что записанного.

    counter — имя ведомого счётчика: передаётся дальше для хранения сверяемых
    значений в отдельной ячейке СВОЕГО счётчика.

    Возвращает тройку строк для лога:
    (сохранность_после_выкл_вкл, результат_записи, результат_сверки_записи).
    """
    calendar_after_cycle = verify_activity_calendar(reader, phase="after_cycle", counter=counter)
    calendar = set_activity_calendar(reader, counter)
    calendar_verify = verify_activity_calendar(reader, phase="readback", counter=counter)
    return calendar_after_cycle, calendar, calendar_verify


def read_and_write_logs(reader, counter_number, count, sleep_time_after_disconnect,
                        sleep_time_after_reconnect):
    """Считывает все логи со счетчика, записывает их в файл и возвращает время успешного чтения."""
    time_correction_log = read_time_correction_log(reader)
    self_diagnostic_logs = read_self_diagnostic_logs(reader)
    check_phase_for_ozz = read_voltage_of_any_phase_for_ozz(reader)
    on_off_logs = read_on_off_log(reader)

    # Свободный стек и проверка файловой системы выполняются только если включены.
    free_stack_space = check_free_stack_space(reader) if Configuration.flag_for_free_stack else ""

    if Configuration.flag_for_filesystem_check:
        limiters_after_cycle, limiters, limiters_verify = write_and_verify_limiters(reader, counter_number)
        data_after_cycle, data, data_verify = write_and_verify_data(reader, counter_number)
        profile_after_cycle, profile, profile_verify = write_and_verify_profile_generic(reader, counter_number)
        calendar_after_cycle, calendar, calendar_verify = write_and_verify_activity_calendar(reader, counter_number)
    else:
        limiters_after_cycle = limiters = limiters_verify = ""
        data_after_cycle = data = data_verify = ""
        profile_after_cycle = profile = profile_verify = ""
        calendar_after_cycle = calendar = calendar_verify = ""

    time_for_success = str(datetime.datetime.now().replace(microsecond=0))

    write_file(build_log_text(counter_number, time_for_success, count,
                              sleep_time_after_disconnect, sleep_time_after_reconnect,
                              self_diagnostic_logs, check_phase_for_ozz,
                              on_off_logs, time_correction_log, free_stack_space,
                              limiters_after_cycle, limiters, limiters_verify,
                              data_after_cycle, data, data_verify,
                              profile_after_cycle, profile, profile_verify,
                              calendar_after_cycle, calendar, calendar_verify))
    return time_for_success


def build_log_text(counter_number, time_for_success, count, sleep_time_after_disconnect,
                   sleep_time_after_reconnect, self_diagnostic_logs, check_phase_for_ozz,
                   on_off_logs, time_correction_log, free_stack_space,
                   limiters_after_cycle, limiters, limiters_verify,
                   data_after_cycle, data, data_verify,
                   profile_after_cycle, profile, profile_verify,
                   calendar_after_cycle, calendar, calendar_verify):
    """Собирает текст лога успешного соединения.

    Секции отключённых журналов/проверок не выводятся (никакого текста по ним нет).
    """
    parts = [
        f'>> Соединение с ведомым счетчиком № {counter_number} установлено!!! \n'
        f' Реальное время: {time_for_success} >> Итерация выкл/вкл №{count}\n'
        f' Время ожидания после дисконнекта >> {sleep_time_after_disconnect}\n'
        f' Время ожидания после реконнекта >> {sleep_time_after_reconnect}\n\n'
    ]

    # Каждую секцию помечаем номером ведомого счётчика, чтобы в GUI-логе (и в
    # тест-файле) было видно, какому именно счётчику принадлежит этот блок.
    meter = f' <<{counter_number}>>'
    if Configuration.flag_for_self_diagnostic_log:
        parts.append(f'{_header("SELF_DIAGNOSTIC_LOGS" + meter)}{self_diagnostic_logs}\n\n')
    if Configuration.flag_for_read_voltage_for_ozz:
        parts.append(f'{_header("CHECK VOLTAGE PHASE C" + meter)}{check_phase_for_ozz}\n\n')
    if Configuration.flag_for_on_off_log:
        parts.append(f'{_header("ON/OFF_ACTIVITIES" + meter)}{on_off_logs}\n\n')
    if Configuration.flag_for_time_correction_log:
        parts.append(f'{_header("TIME CORRECTION LOG" + meter)}{time_correction_log}\n\n')
    if Configuration.flag_for_free_stack:
        parts.append(f'{_header("FREE STACK SPACE" + meter)}{free_stack_space}\n\n')
    if Configuration.flag_for_filesystem_check:
        parts.append(f'{_header("LIMITERS_AFTER_ON_OFF" + meter)}{limiters_after_cycle}\n\n')
        parts.append(f'{_header("SET_LIMITERS" + meter)}{limiters}\n\n')
        parts.append(f'{_header("VERIFY_LIMITERS" + meter)}{limiters_verify}\n\n')
        parts.append(f'{_header("DATA_AFTER_ON_OFF" + meter)}{data_after_cycle}\n\n')
        parts.append(f'{_header("SET_DATA" + meter)}{data}\n\n')
        parts.append(f'{_header("VERIFY_DATA" + meter)}{data_verify}\n\n')
        parts.append(f'{_header("PROFILE_AFTER_ON_OFF" + meter)}{profile_after_cycle}\n\n')
        parts.append(f'{_header("SET_PROFILE" + meter)}{profile}\n\n')
        parts.append(f'{_header("VERIFY_PROFILE" + meter)}{profile_verify}\n\n')
        parts.append(f'{_header("CALENDAR_AFTER_ON_OFF" + meter)}{calendar_after_cycle}\n\n')
        parts.append(f'{_header("SET_CALENDAR" + meter)}{calendar}\n\n')
        parts.append(f'{_header("VERIFY_CALENDAR" + meter)}{calendar_verify}\n\n')

    parts.append(f'{'*' * 59}\n\n\n')
    return "".join(parts)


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
            if interruptible_sleep(10, should_stop):
                try:
                    reader.close()
                except Exception:
                    pass
                break
            time_for_success = read_and_write_logs(reader, counter_number, count,
                                                   sleep_time_after_disconnect,
                                                   sleep_time_after_reconnect)

            message_in_out(
                f'>> Удачное соединение после {i}-го неудачного. Реальное время: {time_for_success}')

            try:
                reader.close()
            except Exception:
                pass
            break
        except Exception as e:
            try:
                reader.close()
            except Exception:
                pass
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
            try:
                reader.close()
            except Exception:
                pass
        else:
            if reader.deviceType != device_type:
                write_file(f'>> ТИП СЧЕТЧИКА НЕ СООТВЕТСТВУЕТ\n'
                           f'___________________________________________________________\n\n')
                try:
                    reader.close()
                except Exception:
                    pass
                raise Exception("ТИП СЧЕТЧИКА НЕ СООТВЕТСТВУЕТ")

            read_and_write_logs(reader, counter_number, count,
                                sleep_time_after_disconnect, sleep_time_after_reconnect)

            try:
                reader.close()
            except Exception:
                pass
            return i
    except Exception:
        try:
            reader.close()
        except Exception:
            pass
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
