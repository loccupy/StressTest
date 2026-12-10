"""Тарифное расписание (Activity Calendar) — класс, аналогичный Data/Limiters/ProfileGeneric.

Класс ActivityCalendar управляет единственным объектом счётчика
GXDLMSActivityCalendar (OBIS 0.0.13.0.0.255). Логика стресс-теста сохранности:

  1) записать пассивный календарь (дневной + недельный + сезонный профили);
  2) активировать его («activatePassiveCalendar» копирует пассивный → активный);
  3) ещё раз записать пассивный календарь (уже другой случайный) — он остаётся
     пассивным и не активируется;
  4) сохранить подписи активного и пассивного календаря в recorded_values — это
     «план» для сверки после выключения/включения счётчика.

Функции наполнения дневного/недельного/сезонного профилей и активации пассивного
календаря используются из GXDLMSReader (reader.add_day_profile,
reader.add_week_profile, reader.add_season_profile,
reader.activate_passive_calendar).
"""

from random import randint

from gurux_dlms.objects import GXDLMSActivityCalendar

from libs.objects_for_testing_the_file_system.activity_calendar.range_of_values import (
    RangeOfValues,
)

# OBIS объекта Activity Calendar (единственный на счётчик).
ACTIVITY_CALENDAR_OBIS = "0.0.13.0.0.255"

# Количество профилей в пассивном календаре. Вынесено в настройки по аналогии с
# CAPTURE_OBJECTS_COUNT в profile_generic.
DAY_PROFILE_COUNT = 1     # дневных профилей: dayId принимает значения 1..7
INTERVAL_COUNT = 1        # тарифных интервалов в каждом дневном профиле
WEEK_PROFILE_COUNT = 1    # недельных профилей
SEASON_PROFILE_COUNT = 1  # сезонных профилей (не больше WEEK_PROFILE_COUNT)

# Индексы атрибутов GXDLMSActivityCalendar.
SEASON_ACTIVE_ATTRIBUTE = 3
WEEK_ACTIVE_ATTRIBUTE = 4
DAY_ACTIVE_ATTRIBUTE = 5
SEASON_PASSIVE_ATTRIBUTE = 7
WEEK_PASSIVE_ATTRIBUTE = 8
DAY_PASSIVE_ATTRIBUTE = 9


class ActivityCalendar:
    """Запись/чтение тарифного расписания и подготовка «плана» для сверки.

    Активный календарь после активации равен содержимому ПЕРВОГО записанного
    пассивного календаря; пассивный календарь после второй записи равен
    содержимому ВТОРОГО. Оба сохраняются в recorded_values и после
    выключения/включения сверяются с прочитанными активными/пассивными таблицами.
    """

    # Ключи recorded_values/read_values (то, что сверяется после выкл/вкл).
    KEYS = (
        "active_day_profile",
        "active_week_profile",
        "active_season_profile",
        "passive_day_profile",
        "passive_week_profile",
        "passive_season_profile",
    )

    def __init__(self, obis=ACTIVITY_CALENDAR_OBIS):
        self.obis = obis
        self.ac = GXDLMSActivityCalendar(obis)
        self.recorded_values = {key: None for key in self.KEYS}
        self.read_values = {key: None for key in self.KEYS}

    # ------------------------- нормализация (подписи) -------------------------

    @staticmethod
    def _name_str(value):
        """Приводит имя недели/сезона к строке.

        На записи имя — hex-строка (reader.to_ascii), которая при сериализации
        превращается в сырые байты; на чтении имя возвращается как bytes.
        Обе формы декодируем к одному и тому же тексту для корректной сверки.
        """
        if value is None:
            return ""
        if isinstance(value, (bytes, bytearray)):
            return bytes(value).decode("ascii", "replace")
        text = str(value)
        try:
            raw = bytes.fromhex(text)
        except (ValueError, TypeError):
            return text
        return raw.decode("ascii", "replace") if raw else text

    @staticmethod
    def _time_str(gx_time):
        """Время тарифного интервала (GXTime) → кортеж (час, минута, секунда)."""
        if gx_time is None or gx_time.value is None:
            return None
        value = gx_time.value
        return (value.hour, value.minute, value.second)

    @staticmethod
    def _datetime_str(gx_dt):
        """Старт сезона (GXDateTime) → кортеж (год, месяц, день, ч, м, с).

        Используем наивные компоненты value (без таймзоны) — они стабильно
        совпадают на записи и на чтении.
        """
        if gx_dt is None or gx_dt.value is None:
            return None
        value = gx_dt.value
        return (value.year, value.month, value.day, value.hour, value.minute, value.second)

    @classmethod
    def _day_table_signature(cls, table):
        """Дневная таблица → неизменяемый кортеж для сверки.

        Каждый день: (dayId, кортеж интервалов (время, scriptLogicalName, тариф)),
        интервалы отсортированы по времени, дни — по dayId.
        """
        if not table:
            return ()
        signature = []
        for day in table:
            actions = tuple(sorted(
                (cls._time_str(a.startTime), str(a.scriptLogicalName), int(a.scriptSelector))
                for a in day.daySchedules
            ))
            signature.append((int(day.dayId), actions))
        signature.sort(key=lambda item: item[0])
        return tuple(signature)

    @classmethod
    def _week_table_signature(cls, table):
        """Недельная таблица → кортеж (имя, monday..sunday), отсортированный по имени."""
        if not table:
            return ()
        signature = []
        for week in table:
            signature.append((
                cls._name_str(week.name),
                int(week.monday), int(week.tuesday), int(week.wednesday),
                int(week.thursday), int(week.friday), int(week.saturday), int(week.sunday),
            ))
        signature.sort(key=lambda item: item[0])
        return tuple(signature)

    @classmethod
    def _season_table_signature(cls, table):
        """Сезонная таблица → кортеж (имя, старт, имя недели), отсортированный по имени."""
        if not table:
            return ()
        signature = []
        for season in table:
            signature.append((
                cls._name_str(season.name),
                cls._datetime_str(season.start),
                cls._name_str(season.weekName),
            ))
        signature.sort(key=lambda item: item[0])
        return tuple(signature)

    # ----------------------------- запись ------------------------------------

    def _build_passive_calendar(self, reader):
        """Наполняет пассивные таблицы случайным расписанием и пишет их в счётчик.

        Порядок наполнения важен: add_season_profile ссылается на имена недель,
        уже заведённых в weekProfileTablePassive, а dayIds недель берутся из
        диапазона dayId, установленного дневным профилем этого же цикла.
        """
        reader.add_day_profile(
            self.ac, DAY_PROFILE_COUNT, INTERVAL_COUNT,
            RangeOfValues.TARIFF_TIMES.value, RangeOfValues.TARIFF_SELECTORS.value,
        )
        # dayIds недель — случайный набор из диапазона 1..DAY_PROFILE_COUNT,
        # то есть из dayId дневного расписания, установленного в этом цикле.
        day_ids = [randint(1, DAY_PROFILE_COUNT) for _ in range(7)]
        reader.add_week_profile(self.ac, WEEK_PROFILE_COUNT, day_ids)
        reader.add_season_profile(self.ac, SEASON_PROFILE_COUNT)

        reader.write(self.ac, DAY_PASSIVE_ATTRIBUTE)
        reader.write(self.ac, WEEK_PASSIVE_ATTRIBUTE)
        reader.write(self.ac, SEASON_PASSIVE_ATTRIBUTE)

    def set_passive_calendars(self, reader):
        """Записывает пассивный календарь, активирует его и пишет ещё один пассивный.

        Моменты подписей снимаются сразу после каждого шага, потому что вторая
        запись затирает пассивные таблицы (и, соответственно, план первого).
        """
        # 1) Первый пассивный календарь — после активации станет активным.
        self._build_passive_calendar(reader)
        first_day = self._day_table_signature(self.ac.dayProfileTablePassive)
        first_week = self._week_table_signature(self.ac.weekProfileTablePassive)
        first_season = self._season_table_signature(self.ac.seasonProfilePassive)

        # 2) Активация: копирует пассивный календарь в активный.
        reader.activate_passive_calendar()

        # 3) Ещё один пассивный календарь (другой случайный) — остаётся пассивным.
        self._build_passive_calendar(reader)
        second_day = self._day_table_signature(self.ac.dayProfileTablePassive)
        second_week = self._week_table_signature(self.ac.weekProfileTablePassive)
        second_season = self._season_table_signature(self.ac.seasonProfilePassive)

        # 4) План для сверки после выключения/включения счётчика.
        self.recorded_values["active_day_profile"] = first_day
        self.recorded_values["active_week_profile"] = first_week
        self.recorded_values["active_season_profile"] = first_season
        self.recorded_values["passive_day_profile"] = second_day
        self.recorded_values["passive_week_profile"] = second_week
        self.recorded_values["passive_season_profile"] = second_season

        print(f"Календарь {self.obis}: пассивный календарь записан, активирован, "
              f"и ещё раз записан новый пассивный")

    # ----------------------------- чтение ------------------------------------

    def read_calendars(self, reader):
        """Считывает активные и пассивные таблицы и складывает их подписи в read_values.

        reader.read(ac, index) возвращает список профилей и наполняет
        соответствующее поле ac (по аналогии с captureObjects у ProfileGeneric).
        """
        reader.read(self.ac, SEASON_ACTIVE_ATTRIBUTE)
        reader.read(self.ac, WEEK_ACTIVE_ATTRIBUTE)
        reader.read(self.ac, DAY_ACTIVE_ATTRIBUTE)
        reader.read(self.ac, SEASON_PASSIVE_ATTRIBUTE)
        reader.read(self.ac, WEEK_PASSIVE_ATTRIBUTE)
        reader.read(self.ac, DAY_PASSIVE_ATTRIBUTE)

        self.read_values["active_day_profile"] = self._day_table_signature(self.ac.dayProfileTableActive)
        self.read_values["active_week_profile"] = self._week_table_signature(self.ac.weekProfileTableActive)
        self.read_values["active_season_profile"] = self._season_table_signature(self.ac.seasonProfileActive)
        self.read_values["passive_day_profile"] = self._day_table_signature(self.ac.dayProfileTablePassive)
        self.read_values["passive_week_profile"] = self._week_table_signature(self.ac.weekProfileTablePassive)
        self.read_values["passive_season_profile"] = self._season_table_signature(self.ac.seasonProfilePassive)

        print(f"Календарь {self.obis}: считаны активная и пассивная таблицы")

    def _get_random_value(self):
        """Заглушка для единообразия с Data::_get_random_value.

        Значения здесь подбираются случайно внутри reader.add_*_profile.
        """
        return None
