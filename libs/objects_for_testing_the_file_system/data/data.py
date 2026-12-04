from libs.objects_for_testing_the_file_system.data.range_of_values import RangeOfValues

from gurux_dlms.objects import GXDLMSData
from random import choice, randint

class Data:
    """Аналог класса Limiters, но для простых объектов GXDLMSData.

    Инкапсулирует чтение и запись одного скалярного значения (атрибут 2)
    DLMS-объекта типа Data по OBIS-коду. Записанное/прочитанное значение
    сохраняется в read_values/recorded_values для последующей сверки через
    TestDataStore (см. set_parameters).

    Источник случайного значения задаётся одним из двух атрибутов:
      - allowed_values — дискретный список (значение выбирается через random.choice);
      - value_range    — непрерывный диапазон [min, max] (через random.randint).
    """

    def __init__(self, obis, meter_type):
        self.obis = obis
        self.meter_type = meter_type
        self.recorded_values = {
            "value": None,
        }
        self.read_values = {
            "value": None,
        }
        self.data = GXDLMSData(obis)
        self.allowed_values = None  # дискретный список допустимых значений
        self.value_range = None     # непрерывный диапазон [min, max]
        self.string_charset = None  # набор символов для строки (VISIBLE STRING)
        self.max_len = None         # максимальная длина строки

        if obis == "1.0.0.3.3.255":
            self.name = "Передаточный коэффициент по активной мощности"
            self.data_type = RangeOfValues.ACTIVE_POWER_DATA_TYPE.value
            self.allowed_values = RangeOfValues.ACTIVE_POWER_COEFFICIENTS.value
        elif obis == "1.0.0.3.4.255":
            self.name = "Передаточный коэффициент по реактивной мощности"
            self.data_type = RangeOfValues.REACTIVE_POWER_DATA_TYPE.value
            self.allowed_values = RangeOfValues.REACTIVE_POWER_COEFFICIENTS.value
        elif obis == "0.0.96.5.131.255":
            self.name = "Номер аварийного тарифа"
            self.data_type = RangeOfValues.EMERGENCY_TARIFF_DATA_TYPE.value
            self.value_range = RangeOfValues.EMERGENCY_TARIFF_RANGE.value
        elif obis == "1.0.0.8.4.255":
            self.name = "Интервал интегрирования 1"
            self.data_type = RangeOfValues.INTEGRATION_INTERVAL_1_DATA_TYPE.value
            self.allowed_values = RangeOfValues.INTEGRATION_INTERVAL_1_VALUES.value
        elif obis == "1.0.0.8.5.255":
            self.name = "Интервал интегрирования 2 (параметры сети)"
            self.data_type = RangeOfValues.INTEGRATION_INTERVAL_2_DATA_TYPE.value
            self.allowed_values = RangeOfValues.INTEGRATION_INTERVAL_2_VALUES.value
        elif obis == "0.0.96.4.2.255":
            self.name = "Режим работы импульсного выхода (правый светодиод, РЭ)"
            self.data_type = RangeOfValues.PULSE_OUTPUT_1_DATA_TYPE.value
            self.allowed_values = RangeOfValues.PULSE_OUTPUT_1_VALUES.value
        elif obis == "0.1.96.4.2.255":
            self.name = "Режим работы импульсного выхода (левый светодиод, АЭ)"
            self.data_type = RangeOfValues.PULSE_OUTPUT_2_DATA_TYPE.value
            self.allowed_values = RangeOfValues.PULSE_OUTPUT_2_VALUES.value
        elif obis == "0.0.96.5.134.255":
            self.name = "Причина отправки уведомления объекта Push 1"
            self.data_type = RangeOfValues.PUSH_NOTIFICATION_REASON_DATA_TYPE.value
            self.value_range = RangeOfValues.PUSH_NOTIFICATION_REASON_RANGE.value
        elif obis == "0.1.96.5.134.255":
            self.name = "Причина отправки уведомления объекта Push 2"
            self.data_type = RangeOfValues.PUSH_NOTIFICATION_REASON_DATA_TYPE.value
            self.value_range = RangeOfValues.PUSH_NOTIFICATION_REASON_RANGE.value
        elif obis == "0.2.96.5.134.255":
            self.name = "Причина отправки уведомления объекта Push 3"
            self.data_type = RangeOfValues.PUSH_NOTIFICATION_REASON_DATA_TYPE.value
            self.value_range = RangeOfValues.PUSH_NOTIFICATION_REASON_RANGE.value
        elif obis == "0.0.2.164.12.255":
            self.name = "Выбор используемой SIM-карты"
            self.data_type = RangeOfValues.SIM_CARD_DATA_TYPE.value
            self.value_range = RangeOfValues.SIM_CARD_RANGE.value
        elif obis == "0.0.2.164.13.255":
            self.name = "Выбор предпочтительного типа сети"
            self.data_type = RangeOfValues.NETWORK_TYPE_DATA_TYPE.value
            self.value_range = RangeOfValues.NETWORK_TYPE_RANGE.value
        elif obis == "0.1.164.164.0.255":
            self.name = "Состояние режима Multi-sim"
            self.data_type = RangeOfValues.MULTISIM_STATE_DATA_TYPE.value
            self.allowed_values = RangeOfValues.MULTISIM_STATE_VALUES.value
        elif obis == "0.0.2.164.14.255":
            self.name = "Выбор предпочтительного типа модуля связи (RF/Not RF)"
            self.data_type = RangeOfValues.COMM_MODULE_TYPE_DATA_TYPE.value
            self.allowed_values = RangeOfValues.COMM_MODULE_TYPE_VALUES.value
        elif obis == "0.0.2.164.15.255":
            self.name = "Выбор используемой антенны"
            self.data_type = RangeOfValues.ANTENNA_DATA_TYPE.value
            self.allowed_values = RangeOfValues.ANTENNA_VALUES.value
        elif obis == "0.0.2.164.16.255":
            self.name = "Управление автоконнектом в режиме клиента (кучтенеч)"
            self.data_type = RangeOfValues.AUTOCONNECT_CLIENT_DATA_TYPE.value
            self.allowed_values = RangeOfValues.AUTOCONNECT_CLIENT_VALUES.value
        elif obis in ("0.0.99.13.167.255", "0.1.99.13.167.255", "0.2.99.13.167.255",
                      "0.3.99.13.167.255", "0.4.99.13.167.255", "0.5.99.13.167.255"):
            self.name = self._apn_name("Пароль APN")
            self.data_type = RangeOfValues.APN_PASSWORD_DATA_TYPE.value
            self.string_charset = RangeOfValues.APN_CHARSET.value
            self.max_len = RangeOfValues.APN_PASSWORD_MAX_LEN.value
        elif obis in ("0.0.99.13.166.255", "0.1.99.13.166.255", "0.2.99.13.166.255",
                      "0.3.99.13.166.255", "0.4.99.13.166.255", "0.5.99.13.166.255"):
            self.name = self._apn_name("Пользователь APN")
            self.data_type = RangeOfValues.APN_USER_DATA_TYPE.value
            self.string_charset = RangeOfValues.APN_CHARSET.value
            self.max_len = RangeOfValues.APN_USER_MAX_LEN.value
        else:
            raise ValueError(f"Неизвестный OBIS {obis} для GXDLMSData")

    def _apn_name(self, base):
        """Имя APN-объекта: для номера 0 даёт '<base>' без суффикса, иначе '<base> N'."""
        n = self.obis.split(".")[0]
        return base if n == "0" else f"{base} {int(n)}"

    def read_value(self, reader):
        data = self.data
        result = reader.read(data, 2)
        self.read_values["value"] = result

    def set_value(self, reader, value=None):
        """Записывает значение в прибор с подтверждением read-back.

        Если value не задан — выбирается случайное значение (из списка или диапазона).
        Явный value нужен для связанных объектов (активный/реактивный коэффициент),
        которые должны получить одно и то же значение.
        """
        data = self.data
        if value is None:
            value = self._get_random_value()
        data.value = value
        data.setDataType(2, self.data_type)
        reader.write(data, 2)
        actual_value = reader.read(data, 2)
        if actual_value == value:
            print(f"Значение для {self.name} установлено на {value}")
            self.recorded_values["value"] = value

    def _get_random_value(self):
        if self.string_charset is not None:
            length = randint(1, self.max_len)
            return "".join(choice(self.string_charset) for _ in range(length))
        if self.value_range is not None:
            return randint(self.value_range[0], self.value_range[1])
        return choice(self.allowed_values)
