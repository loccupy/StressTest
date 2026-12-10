from gurux_dlms import GXDLMSException

from libs.objects_for_testing_the_file_system.limiters import Limiters
from libs.objects_for_testing_the_file_system.data import Data
from libs.objects_for_testing_the_file_system.profile_generic import ProfileGeneric
from libs.objects_for_testing_the_file_system.activity_calendar import ActivityCalendar
from libs.objects_for_testing_the_file_system.test_data_store import TestDataStore
from libs.write_file import write_error

# Общее (singleton) хранилище запланированных и фактических значений по OBIS.
_store = TestDataStore()


def _meter_label(counter):
    """Префикс принадлежности ошибки конкретному ведомому счётчику для _errors.txt.

    Когда имя ведомого счётчика известно (counter не None) — встраивает его в
    начало текста ошибки, чтобы было видно, к какому именно счётчику (ПЕРВЫЙ…
    ШЕСТОЙ) относится ошибка. При пустом counter вернётся пустая строка.
    """
    return f"[Счётчик <<{counter}>>] " if counter else ""


def _reopen_connection(reader):
    """Полное переподключение к счётчику: переоткрывает порт и заново проходит
    DLMS-сессию (оптическая головка + AARQ).

    Порт всегда принудительно закрывается и открывается заново — это сбрасывает
    приёмный буфер и состояние драйвера после обрыва (иначе в буфере может
    остаться мусор от неудавшейся транзакции, а зависший драйвер не
    переинициализируется).
    """
    media = reader.media
    try:
        media.close()
    except Exception:
        # close() безопасен даже на уже закрытом порту (GXSerial), но на всякий
        # случай не даём ему уронить переподключение.
        pass
    if not media.isOpen():
        media.open()
    reader.initializeConnection()


def _run_with_reconnect(reader, op, label):
    """Выполняет op(reader) один раз; при обрыве связи переподключается и
    повторяет операцию ещё один раз.

    «Access Error» (GXDLMSException) реконнект не провоцирует — счётчик ответил,
    просто отказал, повтор без связи бессмыслен.

    Возвращает (ok, error_msg): ok=True при успехе, иначе строка ошибки, после
    которой вызывающий переходит к следующему OBIS.
    """
    try:
        op(reader)
        return True, None
    except GXDLMSException as exc:
        # Связь жива, но счётчик отказал — записываем и идём дальше без реконнекта.
        return False, f"{label}: {exc}"
    except Exception as exc:
        # Обрыв связи — переподключаемся и повторяем один раз.
        try:
            _reopen_connection(reader)
        except Exception as rex:
            return False, f"{label}: {exc}; переподключение не удалось: {rex}"
        try:
            op(reader)
            return True, None
        except Exception as exc2:
            return False, f"{label}: {exc2} (после переподключения)"

LIMITER_OBIS = [
    "0.0.17.0.0.255",
    "0.0.17.0.1.255",
    "0.0.17.0.2.255",
    "0.0.17.0.3.255",
    "0.0.17.0.4.255",
    "0.0.17.0.5.255",
]


def set_limiters(reader, counter=None):
    """Записывает лимитеры и сохраняет записанные значения в хранилище.

    Значения в хранилище — то, что реально подтверждено записаться при
    read-back внутри методов set_*. Это «план» для последующей сверки.
    При неудачной записи отдельного лимитера — продолжает с остальными и логирует ошибку.

    counter — имя счётчика (= «ПЕРВЫЙ»…«ШЕСТОЙ»): под ним хранится план этого
    счётчика, чтобы сверка не путала его со следующим ведомым счётчиком.
    """
    meter_type = reader.deviceType

    for idx, obis in enumerate(LIMITER_OBIS):
        res = Limiters(obis, meter_type)
        if idx:
            print()  # пустая строка между OBIS
        print(f"{obis} — {res.name}")
        label = f"{obis} ({res.name})"
        for setter in (res.set_normal_threshold,
                       res.set_threshold_duration_min_over,
                       res.set_threshold_duration_min_under):
            ok, err = _run_with_reconnect(reader, setter, label)
            if not ok:
                print(f"  Не удалось записать {err}")
                write_error(_meter_label(counter) + f"Не удалось записать {err}")
        _store.record(obis, res.recorded_values, counter)

    print()  # пустая строка: отделяем запись лимитеров от следующей проверки
    return "Лимитеры установлены"


def read_limiters(reader, counter=None):
    """Независимо считывает лимитеры и сохраняет фактические значения в хранилище.

    counter — имя счётчика: прочитанные значения сохраняются в ячейку этого же
    счётчика, где лежит его «план» для корректной сверки."""
    try:
        meter_type = reader.deviceType

        for obis in LIMITER_OBIS:
            res = Limiters(obis, meter_type)
            res.read_normal_threshold(reader)
            res.read_threshold_duration_min_over(reader)
            res.read_threshold_duration_min_under(reader)
            _store.read(obis, res.read_values, counter)

        return "Лимитеры считаны"
    except Exception as e:
        print(f"Лимитеры не прочитаны, ошибка {e.args}.")
        txt = f"Лимитеры не прочитаны, ошибка {e.args}."
        write_error(_meter_label(counter) + txt)
        return txt


# Тексты вердиктов сверки лимитеров по фазе проверки.
# Сравнение (read_limiters + compare_all) общее; различаются только формулировки
# и наличие ветки «пропущено» для первой фазы.
#   readback    — сверка только что записанного (после set_limiters);
#   after_cycle — сверка сохранности после выкл/вкл (до set_limiters).
LIMITER_VERDICTS = {
    "readback": {
        "ok": "Проверка лимитеров: все значения записались корректно ({n} OBIS).",
        "mismatch": "Проверка лимитеров: найдены расхождения:\n{detail}",
    },
    "after_cycle": {
        "skip": ("Проверка сохранности лимитеров после выкл/вкл: пропущена — "
                 "нет записанных значений прошлого цикла (первый цикл теста)."),
        "ok": ("Проверка сохранности лимитеров после выкл/вкл: все значения "
               "сохранились корректно ({n} OBIS)."),
        "mismatch": ("Проверка сохранности лимитеров после выкл/вкл: найдены "
                     "расхождения (часть значений не пережила выкл/вкл):\n{detail}"),
    },
}


def verify_limiters(reader, phase="readback", counter=None):
    """Сверка лимитеров: заново считывает их и сравнивает с записанным «планом»
    в ячейке этого счётчика.

    Одна реализация для двух фаз; меняется только смысл сравнения (что лежит
    в `_store.recorded` для этого счётчика на момент вызова) и тексты вердиктов:
      - phase="readback"    — сверка только что записанного. Вызывать ПОСЛЕ
        `set_limiters`, когда `recorded` уже наполнен значениями этого цикла.
      - phase="after_cycle" — сверка сохранности после выкл/вкл реле. Вызывать
        ДО `set_limiters`, чтобы сравнить со снимком ПРОШЛОГО цикла ЭТОГО же
        счётчика; на первом цикле (`recorded` счётчика пуст) возвращает
        «пропущено» и не трогает прибор.

    counter — имя счётчика: сверка всегда ведётся в его собственной ячейке,
    чтобы не путаться со значениями следующего ведомого счётчика.

    Возвращает строку-вердикт. Вердикты ok/mismatch печатает; «пропущено»
    и сбой чтения возвращает без печати — как было в исходных функциях.
    """
    texts = LIMITER_VERDICTS[phase]

    if phase == "after_cycle" and not _store.has_recorded(counter):
        # Сравнить не с чем: записей прошлого цикла этого счётчика ещё нет.
        return texts["skip"]

    read_status = read_limiters(reader, counter)
    if read_status != "Лимитеры считаны":
        # Прочитать не удалось — вердикт вынести нельзя, возвращаем причину.
        return read_status

    ok, issues = _store.compare_all(counter)
    if ok:
        txt = texts["ok"].format(n=_store.recorded_count(counter))
    else:
        detail = "\n".join(f"  - {issue}" for issue in issues)
        txt = texts["mismatch"].format(detail=detail)
        if phase == "after_cycle":
            write_error(_meter_label(counter) + "Расхождение после выкл/вкл (сохранность лимитеров):\n" + detail)
        else:
            write_error(_meter_label(counter) + "Расхождение после записи (readback лимитеров):\n" + detail)
    print(txt)
    print()  # пустая строка: обособляем вердикт проверки от соседних блоков
    return txt


# ===================== Данные (GXDLMSData) =====================

# Отдельное хранилище для данных (передаточные коэффициенты), чтобы сверка
# лимитеров и данных не пересекалась: у каждого свой «план» recorded/read_values.
_data_store = TestDataStore()

# Передаточные коэффициенты по мощности — связанная пара: значение, записанное
# в один OBIS, сразу появляется в другом, поэтому на пару пишется одно значение.
COEFFICIENT_OBIS = [
    "1.0.0.3.3.255",  # Передаточный коэффициент по активной мощности
    "1.0.0.3.4.255",  # Передаточный коэффициент по реактивной мощности
]

# Независимые объекты данных — каждый записывается собственным значением.
DATA_OBIS = [
    "0.0.96.5.131.255",  # Номер аварийного тарифа
    "1.0.0.8.4.255",     # Интервал интегрирования 1
    "1.0.0.8.5.255",     # Интервал интегрирования 2 (параметры сети)
    "0.0.96.4.2.255",    # Режим работы импульсного выхода (правый светодиод)
    "0.1.96.4.2.255",    # Режим работы импульсного выхода (левый светодиод)
    "0.0.96.5.134.255",  # Причина отправки уведомления объекта Push 1
    "0.1.96.5.134.255",  # Причина отправки уведомления объекта Push 2
    "0.2.96.5.134.255",  # Причина отправки уведомления объекта Push 3
    "0.0.2.164.12.255",  # Выбор используемой SIM-карты
    "0.0.2.164.13.255",  # Выбор предпочтительного типа сети
    "0.1.164.164.0.255",  # Состояние режима Multi-sim
    "0.0.2.164.14.255",  # Выбор предпочтительного типа модуля связи (RF/Not RF)
    "0.0.2.164.15.255",  # Выбор используемой антенны
    "0.0.2.164.16.255",  # Управление автоконнектом в режиме клиента (кучтенеч)
    "0.1.99.13.167.255",  # Пароль APN 1
    "0.2.99.13.167.255",  # Пароль APN 2
    "0.3.99.13.167.255",  # Пароль APN 3
    "0.4.99.13.167.255",  # Пароль APN 4
    "0.5.99.13.167.255",  # Пароль APN 5
    "0.0.99.13.167.255",  # Пароль APN
    "0.1.99.13.166.255",  # Пользователь APN 1
    "0.2.99.13.166.255",  # Пользователь APN 2
    "0.3.99.13.166.255",  # Пользователь APN 3
    "0.4.99.13.166.255",  # Пользователь APN 4
    "0.5.99.13.166.255",  # Пользователь APN 5
    "0.0.99.13.166.255",  # Пользователь APN
]

# Полный список для чтения и сверки.
ALL_DATA_OBIS = COEFFICIENT_OBIS + DATA_OBIS


def set_data(reader, counter=None):
    """Записывает данные и сохраняет записанные значения.

    Связанная пара коэффициентов (активный/реактивный) получает одно общее
    значение (иначе второй write перезапишет первый и сверка выдаст расхождение).
    Независимые объекты записываются каждый своим значением из своего диапазона/списка.
    При неудачной записи отдельного объекта — продолжает с остальными и логирует ошибку.

    counter — имя счётчика: план данных хранится в ячейке этого счётчика.
    """
    meter_type = reader.deviceType

    # Связанная пара коэффициентов: одно значение на оба OBIS.
    pair_value = Data(COEFFICIENT_OBIS[0], meter_type)._get_random_value()
    for idx, obis in enumerate(COEFFICIENT_OBIS):
        res = Data(obis, meter_type)
        if idx:
            print()  # пустая строка между OBIS
        print(f"{obis} — {res.name}")
        ok, err = _run_with_reconnect(reader, lambda r: res.set_value(r, pair_value),
                                      f"{obis} ({res.name})")
        if not ok:
            print(f"  Не удалось записать {err}")
            write_error(_meter_label(counter) + f"Не удалось записать {err}")
        _data_store.record(obis, res.recorded_values, counter)

    # Независимые объекты: каждый со своим значением.
    for obis in DATA_OBIS:
        res = Data(obis, meter_type)
        print()  # пустая строка между OBIS
        print(f"{obis} — {res.name}")
        ok, err = _run_with_reconnect(reader, lambda r: res.set_value(r),
                                      f"{obis} ({res.name})")
        if not ok:
            print(f"  Не удалось записать {err}")
            write_error(_meter_label(counter) + f"Не удалось записать {err}")
        _data_store.record(obis, res.recorded_values, counter)

    print()  # пустая строка: отделяем запись данных от следующей проверки
    return "Данные установлены"


def read_data(reader, counter=None):
    """Независимо считывает данные и сохраняет фактические значения в хранилище.

    counter — имя счётчика: прочитанные значения ложатся в ячейку этого же
    счётчика, где лежит его «план» для корректной сверки."""
    try:
        meter_type = reader.deviceType

        for obis in ALL_DATA_OBIS:
            res = Data(obis, meter_type)
            res.read_value(reader)
            _data_store.read(obis, res.read_values, counter)

        return "Данные считаны"
    except Exception as e:
        print(f"Данные не прочитаны, ошибка {e.args}.")
        txt = f"Данные не прочитаны, ошибка {e.args}."
        write_error(_meter_label(counter) + txt)
        return txt


# Тексты вердиктов сверки данных по фазе проверки (аналог LIMITER_VERDICTS).
DATA_VERDICTS = {
    "readback": {
        "ok": "Проверка данных: все значения записались корректно ({n} OBIS).",
        "mismatch": "Проверка данных: найдены расхождения:\n{detail}",
    },
    "after_cycle": {
        "skip": ("Проверка сохранности данных после выкл/вкл: пропущена — "
                 "нет записанных значений прошлого цикла (первый цикл теста)."),
        "ok": ("Проверка сохранности данных после выкл/вкл: все значения "
               "сохранились корректно ({n} OBIS)."),
        "mismatch": ("Проверка сохранности данных после выкл/вкл: найдены "
                     "расхождения (часть значений не пережила выкл/вкл):\n{detail}"),
    },
}


def verify_data(reader, phase="readback", counter=None):
    """Сверка данных: заново считывает их и сравнивает с записанным «планом»
    в ячейке этого счётчика.

    Аналог verify_limiters, но для GXDLMSData (передаточные коэффициенты).
    Те же две фазы:
      - phase="readback"    — сверка только что записанного (после set_data);
      - phase="after_cycle" — сверка сохранности после выкл/вкл (до set_data).

    counter — имя счётчика: сверка ведётся в его собственной ячейке.
    """
    texts = DATA_VERDICTS[phase]

    if phase == "after_cycle" and not _data_store.has_recorded(counter):
        # Сравнить не с чем: записей прошлого цикла этого счётчика ещё нет.
        return texts["skip"]

    read_status = read_data(reader, counter)
    if read_status != "Данные считаны":
        # Прочитать не удалось — вердикт вынести нельзя, возвращаем причину.
        return read_status

    ok, issues = _data_store.compare_all(counter)
    if ok:
        txt = texts["ok"].format(n=_data_store.recorded_count(counter))
    else:
        detail = "\n".join(f"  - {issue}" for issue in issues)
        txt = texts["mismatch"].format(detail=detail)
        if phase == "after_cycle":
            write_error(_meter_label(counter) + "Расхождение после выкл/вкл (сохранность данных):\n" + detail)
        else:
            write_error(_meter_label(counter) + "Расхождение после записи (сохранность данных):\n" + detail)
    print(txt)
    print()  # пустая строка: обособляем вердикт проверки от соседних блоков
    return txt


# ===================== Профиль (GXDLMSProfileGeneric) =====================

# Отдельное хранилище для профиля, чтобы его сверка не пересекалась со сверкой
# лимитеров (_store) и данных (_data_store).
_profile_store = TestDataStore()

# OBIS самих профилей (0.0.21.x.y.255), в атрибут 3 которых пишутся captureObjects.
PROFILE_OBIS = [
    "0.0.21.0.1.255",
    "0.0.21.0.2.255",
]


def set_profile_generic(reader, counter=None):
    """Записывает случайный набор captureObjects в атрибут 3 профилей.

    Для каждого профиля из PROFILE_OBIS создаётся ProfileGeneric, заполняется
    случайными CAPTURE_OBJECTS_COUNT разрешённых OBIS и записывается атрибут 3.
    При неудачной записи отдельного профиля — продолжает с остальными и логирует.

    counter — имя счётчика: план профиля хранится в ячейке этого счётчика.
    """
    meter_type = reader.deviceType

    for idx, obis in enumerate(PROFILE_OBIS):
        pg = ProfileGeneric(obis, meter_type)
        if idx:
            print()  # пустая строка между профилями
        print(f"{obis} — профиль (GXDLMSProfileGeneric)")
        ok, err = _run_with_reconnect(reader, lambda r, x=pg: x.set_capture_objects(r),
                                      f"{obis} (профиль)")
        if not ok:
            print(f"  Не удалось записать {err}")
            write_error(_meter_label(counter) + f"Не удалось записать {err}")
        _profile_store.record(obis, pg.recorded_values, counter)

    print()  # пустая строка: отделяем запись профиля от следующей проверки
    return "Профиль настроен"


def read_profile_generic(reader, counter=None):
    """Независимо считывает captureObjects профилей и сохраняет фактические значения.

    counter — имя счётчика: прочитанное ложится в ячейку этого же счётчика, где
    лежит его «план» для корректной сверки."""
    try:
        meter_type = reader.deviceType

        for obis in PROFILE_OBIS:
            pg = ProfileGeneric(obis, meter_type)
            pg.read_capture_objects(reader)
            _profile_store.read(obis, pg.read_values, counter)

        return "Профиль считан"
    except Exception as e:
        print(f"Профиль не прочитан, ошибка {e.args}.")
        txt = f"Профиль не прочитан, ошибка {e.args}."
        write_error(_meter_label(counter) + txt)
        return txt


# Тексты вердиктов сверки профиля по фазе проверки (аналог DATA_VERDICTS).
PROFILE_VERDICTS = {
    "readback": {
        "ok": "Проверка профиля: все captureObjects записались корректно ({n} профилей).",
        "mismatch": "Проверка профиля: найдены расхождения:\n{detail}",
    },
    "after_cycle": {
        "skip": ("Проверка сохранности профиля после выкл/вкл: пропущена — "
                 "нет записанного профиля прошлого цикла (первый цикл теста)."),
        "ok": ("Проверка сохранности профиля после выкл/вкл: все captureObjects "
               "сохранились корректно ({n} профилей)."),
        "mismatch": ("Проверка сохранности профиля после выкл/вкл: найдены "
                     "расхождения (часть captureObjects не пережила выкл/вкл):\n{detail}"),
    },
}


def verify_profile_generic(reader, phase="readback", counter=None):
    """Сверка профиля: заново считывает captureObjects и сравнивает с «планом»
    в ячейке этого счётчика.

    Аналог verify_limiters/verify_data, но для GXDLMSProfileGeneric:
      - phase="readback"    — сверка только что записанного (после set_profile_generic);
      - phase="after_cycle" — сверка сохранности после выкл/вкл (до set_profile_generic).

    counter — имя счётчика: сверка ведётся в его собственной ячейке.
    """
    texts = PROFILE_VERDICTS[phase]

    if phase == "after_cycle" and not _profile_store.has_recorded(counter):
        # Сравнить не с чем: записей прошлого цикла этого счётчика ещё нет.
        return texts["skip"]

    read_status = read_profile_generic(reader, counter)
    if read_status != "Профиль считан":
        # Прочитать не удалось — вердикт вынести нельзя, возвращаем причину.
        return read_status

    ok, issues = _profile_store.compare_all(counter)
    if ok:
        txt = texts["ok"].format(n=_profile_store.recorded_count(counter))
    else:
        detail = "\n".join(f"  - {issue}" for issue in issues)
        txt = texts["mismatch"].format(detail=detail)
        if phase == "after_cycle":
            write_error(_meter_label(counter) + "Расхождение после выкл/вкл (сохранность профиля):\n" + detail)
        else:
            write_error(_meter_label(counter) + "Расхождение после записи (сохранность профиля):\n" + detail)
    print(txt)
    print()  # пустая строка: обособляем вердикт проверки от соседних блоков
    return txt


# ===================== Тарифное расписание (GXDLMSActivityCalendar) =====================

# Отдельное хранилище для календаря, чтобы его сверка не пересекалась со сверкой
# лимитеров (_store), данных (_data_store) и профиля (_profile_store).
_calendar_store = TestDataStore()


def set_activity_calendar(reader, counter=None):
    """Записывает пассивный календарь, активирует его и пишет ещё один пассивный.

    Логика (см. ActivityCalendar.set_passive_calendars): добавить пассивный
    календарь -> активировать (копирует пассивный в активный) -> ещё раз добавить
    пассивный календарь. Подписи активного и пассивного календаря сохраняются как
    «план» для сверки после выключения/включения счётчика.

    counter — имя счётчика: план календаря хранится в ячейке этого счётчика.
    """
    cal = ActivityCalendar()
    ok, err = _run_with_reconnect(reader, lambda r: cal.set_passive_calendars(r),
                                  f"{cal.obis} (календарь)")
    if not ok:
        print(f"  Не удалось записать {err}")
        write_error(_meter_label(counter) + f"Не удалось записать {err}")
    _calendar_store.record(cal.obis, cal.recorded_values, counter)

    print()  # пустая строка: отделяем запись календаря от следующей проверки
    return "Календарь настроен"


def read_activity_calendar(reader, counter=None):
    """Независимо считывает активные и пассивные таблицы календаря и сохраняет их.

    counter — имя счётчика: прочитанные значения ложатся в ячейку этого же
    счётчика, где лежит его «план» для корректной сверки."""
    try:
        cal = ActivityCalendar()
        cal.read_calendars(reader)
        _calendar_store.read(cal.obis, cal.read_values, counter)

        return "Календарь считан"
    except Exception as e:
        print(f"Календарь не прочитан, ошибка {e.args}.")
        txt = f"Календарь не прочитан, ошибка {e.args}."
        write_error(_meter_label(counter) + txt)
        return txt


# Тексты вердиктов сверки календаря по фазе проверки (аналог PROFILE_VERDICTS).
CALENDAR_VERDICTS = {
    "readback": {
        "ok": "Проверка календаря: активный и пассивный календари записались корректно.",
        "mismatch": "Проверка календаря: найдены расхождения:\n{detail}",
    },
    "after_cycle": {
        "skip": ("Проверка сохранности календаря после выкл/вкл: пропущена — "
                 "нет записанного календаря прошлого цикла (первый цикл теста)."),
        "ok": ("Проверка сохранности календаря после выкл/вкл: активный и "
               "пассивный календари сохранились корректно."),
        "mismatch": ("Проверка сохранности календаря после выкл/вкл: найдены "
                     "расхождения (календарь не пережил выкл/вкл):\n{detail}"),
    },
}


def verify_activity_calendar(reader, phase="readback", counter=None):
    """Сверка календаря: заново считывает активные/пассивные таблицы и сравнивает
    с «планом» в ячейке этого счётчика.

    Аналог verify_limiters/verify_data/verify_profile_generic, но для
    GXDLMSActivityCalendar (атрибуты 3-5 активные, 7-9 пассивные):
      - phase="readback"    — сверка только что записанного (после set_activity_calendar);
      - phase="after_cycle" — сверка сохранности после выкл/вкл (до set_activity_calendar).

    counter — имя счётчика: сверка ведётся в его собственной ячейке.
    """
    texts = CALENDAR_VERDICTS[phase]

    if phase == "after_cycle" and not _calendar_store.has_recorded(counter):
        # Сравнить не с чем: записи прошлого цикла этого счётчика ещё нет.
        return texts["skip"]

    read_status = read_activity_calendar(reader, counter)
    if read_status != "Календарь считан":
        # Прочитать не удалось — вердикт вынести нельзя, возвращаем причину.
        return read_status

    ok, issues = _calendar_store.compare_all(counter)
    if ok:
        txt = texts["ok"]
    else:
        detail = "\n".join(f"  - {issue}" for issue in issues)
        txt = texts["mismatch"].format(detail=detail)
        if phase == "after_cycle":
            write_error(_meter_label(counter) + "Расхождение после выкл/вкл (сохранность календаря):\n" + detail)
        else:
            write_error(_meter_label(counter) + "Расхождение после записи (readback календаря):\n" + detail)
    print(txt)
    print()  # пустая строка: обособляем вердикт проверки от соседних блоков
    return txt
