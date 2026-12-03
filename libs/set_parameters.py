from libs.objects_for_testing_the_file_system.limiters import Limiters
from libs.objects_for_testing_the_file_system.data import Data
from libs.objects_for_testing_the_file_system.test_data_store import TestDataStore
from libs.write_file import write_error

# Общее (singleton) хранилище запланированных и фактических значений по OBIS.
_store = TestDataStore()

LIMITER_OBIS = [
    "0.0.17.0.0.255",
    "0.0.17.0.1.255",
    "0.0.17.0.2.255",
    "0.0.17.0.3.255",
    "0.0.17.0.4.255",
    "0.0.17.0.5.255",
]


def set_limiters(reader):
    """Записывает лимитеры и сохраняет записанные значения в общее хранилище.

    Значения в хранилище — то, что реально подтверждено записаться при
    read-back внутри методов set_*. Это «план» для последующей сверки.
    """
    try:
        meter_type = reader.deviceType

        for idx, obis in enumerate(LIMITER_OBIS):
            res = Limiters(obis, meter_type)
            if idx:
                print()  # пустая строка между OBIS
            print(f"{obis} — {res.name}")
            res.set_normal_threshold(reader)
            res.set_threshold_duration_min_over(reader)
            res.set_threshold_duration_min_under(reader)
            _store.record(obis, res.recorded_values)

        print()  # пустая строка: отделяем запись лимитеров от следующей проверки
        return "Лимитеры установлены"
    except Exception as e:
        print(f"Лимитеры не установлены, ошибка {e.args}.")
        txt = f"Лимитеры не установлены, ошибка {e.args}."
        write_error(txt)
        return txt


def read_limiters(reader):
    """Независимо считывает лимитеры и сохраняет фактические значения в хранилище."""
    try:
        meter_type = reader.deviceType

        for obis in LIMITER_OBIS:
            res = Limiters(obis, meter_type)
            res.read_normal_threshold(reader)
            res.read_threshold_duration_min_over(reader)
            res.read_threshold_duration_min_under(reader)
            _store.read(obis, res.read_values)

        return "Лимитеры считаны"
    except Exception as e:
        print(f"Лимитеры не прочитаны, ошибка {e.args}.")
        txt = f"Лимитеры не прочитаны, ошибка {e.args}."
        write_error(txt)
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


def verify_limiters(reader, phase="readback"):
    """Сверка лимитеров: заново считывает их и сравнивает с записанным в `_store.recorded`.

    Одна реализация для двух фаз; меняется только смысл сравнения (что лежит
    в `_store.recorded` на момент вызова) и тексты вердиктов:
      - phase="readback"    — сверка только что записанного. Вызывать ПОСЛЕ
        `set_limiters`, когда `recorded` уже наполнен значениями этого цикла.
      - phase="after_cycle" — сверка сохранности после выкл/вкл реле. Вызывать
        ДО `set_limiters`, чтобы сравнить со снимком ПРОШЛОГО цикла; на первом
        цикле (`recorded` пуст) возвращает «пропущено» и не трогает прибор.

    Возвращает строку-вердикт. Вердикты ok/mismatch печатает; «пропущено»
    и сбой чтения возвращает без печати — как было в исходных функциях.
    """
    texts = LIMITER_VERDICTS[phase]

    if phase == "after_cycle" and not _store.recorded:
        # Сравнить не с чем: записей прошлого цикла ещё нет.
        return texts["skip"]

    read_status = read_limiters(reader)
    if read_status != "Лимитеры считаны":
        # Прочитать не удалось — вердикт вынести нельзя, возвращаем причину.
        return read_status

    ok, issues = _store.compare_all()
    if ok:
        txt = texts["ok"].format(n=len(_store.recorded))
    else:
        detail = "\n".join(f"  - {issue}" for issue in issues)
        txt = texts["mismatch"].format(detail=detail)
        if phase == "after_cycle":
            write_error("Расхождение после выкл/вкл (сохранность лимитеров):\n" + detail)
        else:
            write_error("Расхождение после записи (readback лимитеров):\n" + detail)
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
]

# Полный список для чтения и сверки.
ALL_DATA_OBIS = COEFFICIENT_OBIS + DATA_OBIS


def set_data(reader):
    """Записывает данные и сохраняет записанные значения.

    Связанная пара коэффициентов (активный/реактивный) получает одно общее
    значение (иначе второй write перезапишет первый и сверка выдаст расхождение).
    Независимые объекты (номер аварийного тарифа) записываются каждый своим
    случайным значением из своего диапазона/списка.
    """
    try:
        meter_type = reader.deviceType

        # Связанная пара коэффициентов: одно значение на оба OBIS.
        pair_value = Data(COEFFICIENT_OBIS[0], meter_type)._get_random_value()
        for idx, obis in enumerate(COEFFICIENT_OBIS):
            res = Data(obis, meter_type)
            if idx:
                print()  # пустая строка между OBIS
            print(f"{obis} — {res.name}")
            res.set_value(reader, pair_value)
            _data_store.record(obis, res.recorded_values)

        # Независимые объекты: каждый со своим значением.
        for obis in DATA_OBIS:
            res = Data(obis, meter_type)
            print()  # пустая строка между OBIS
            print(f"{obis} — {res.name}")
            res.set_value(reader)
            _data_store.record(obis, res.recorded_values)

        print()  # пустая строка: отделяем запись данных от следующей проверки
        return "Данные установлены"
    except Exception as e:
        print(f"Данные не установлены, ошибка {e.args}.")
        txt = f"Данные не установлены, ошибка {e.args}."
        write_error(txt)
        return txt


def read_data(reader):
    """Независимо считывает данные и сохраняет фактические значения в хранилище."""
    try:
        meter_type = reader.deviceType

        for obis in ALL_DATA_OBIS:
            res = Data(obis, meter_type)
            res.read_value(reader)
            _data_store.read(obis, res.read_values)

        return "Данные считаны"
    except Exception as e:
        print(f"Данные не прочитаны, ошибка {e.args}.")
        txt = f"Данные не прочитаны, ошибка {e.args}."
        write_error(txt)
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


def verify_data(reader, phase="readback"):
    """Сверка данных: заново считывает их и сравнивает с записанным в `_data_store.recorded`.

    Аналог verify_limiters, но для GXDLMSData (передаточные коэффициенты).
    Те же две фазы:
      - phase="readback"    — сверка только что записанного (после set_data);
      - phase="after_cycle" — сверка сохранности после выкл/вкл (до set_data).
    """
    texts = DATA_VERDICTS[phase]

    if phase == "after_cycle" and not _data_store.recorded:
        # Сравнить не с чем: записей прошлого цикла ещё нет.
        return texts["skip"]

    read_status = read_data(reader)
    if read_status != "Данные считаны":
        # Прочитать не удалось — вердикт вынести нельзя, возвращаем причину.
        return read_status

    ok, issues = _data_store.compare_all()
    if ok:
        txt = texts["ok"].format(n=len(_data_store.recorded))
    else:
        detail = "\n".join(f"  - {issue}" for issue in issues)
        txt = texts["mismatch"].format(detail=detail)
        if phase == "after_cycle":
            write_error("Расхождение после выкл/вкл (сохранность данных):\n" + detail)
        else:
            write_error("Расхождение после записи (сохранность данных):\n" + detail)
    print(txt)
    print()  # пустая строка: обособляем вердикт проверки от соседних блоков
    return txt
