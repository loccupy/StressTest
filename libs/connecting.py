import datetime

from libs.gurux.test_settings import initialization


class Configuration:
    # default-имя (реально переопределяется в ui_start_reboot.get_all_data()).
    filename = "default_name_" + datetime.datetime.now().strftime("%H.%M.%S") + ".txt"  # название файла для записи логов

    serial_number = 0
    password = '1234567898765432'  # пароль ведущего счётчика (переопределяется из UI)
    wingman_password = '123456789ABCdef'  # пароль ведомых счётчиков (единое место для правки)

    base_connect = ["COM3", 9600]  # координаты для оптопорта ведущего счетчика
    emergency_connect = ["COM", 9600]  # резервный канал; "COM" = не настроен, переключение на резерв не выполняется

    flag_for_on_off_log = False  # True если нужно считывать журнал, на момент включения должно быть минимум 5 записей
    flag_for_time_correction_log = False  # True если нужно считывать журнал, на момент включения должно быть минимум 4 записей
    flag_for_self_diagnostic_log = False  # True если нужно считывать журнал, на момент включения должно быть минимум 20 записей
    flag_for_read_voltage_for_ozz = False  # True если нужно считывать вольтаж при тестировании ОЗЗ

    flag_for_filesystem_check = True  # True если выполнять проверку файловой системы (запись/сверка лимитеров и данных)
    flag_for_free_stack = True  # True если проверять свободное пространство стека

    sleep_after_disconnect = 0  # Время обязательного ожидания после выключения реле, если 0, то значение будет случайно выбрано из диапазона 13-20 секунд
    sleep_after_reconnect = 0  # Время обязательного ожидания после включения реле, если 0, то значение будет случайно выбрано из диапазона 13-20 секунд

    com_for_1_meter = "COM"
    device_type_for_1_meter = "3PH"

    com_for_2_meter = "COM"
    device_type_for_2_meter = "3PH"

    com_for_3_meter = "COM"
    device_type_for_3_meter = "3PH"

    com_for_4_meter = "COM"
    device_type_for_4_meter = "3PH"

    com_for_5_meter = "COM"
    device_type_for_5_meter = "3PH"

    com_for_6_meter = "COM"
    device_type_for_6_meter = "3PH"


# Подключение к ведущему ведомому счетчику
def connection_for_leading_meter(com, baud, address, password):
    reader, settings = initialization(com=com, address=16 + address, baud=baud, password=password, ip=None)
    res = [reader, settings]
    return res


def connection_for_wingman_meter(config):
    try:
        # Проверяем переданный config (а не com_for_1_meter): "COM" — счётчик не задан.
        if config != "COM":
            reader, settings = initialization(com=config, address=127, baud=9600,
                                              password=Configuration.wingman_password, ip=None)
            res = [reader, settings]
            return res
        else:
            return 1
    except Exception as e:
        print(e.args)
