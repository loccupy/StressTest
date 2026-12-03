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
        else:
            raise ValueError(f"Неизвестный OBIS {obis} для GXDLMSData")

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
        if self.value_range is not None:
            return randint(self.value_range[0], self.value_range[1])
        return choice(self.allowed_values)
