from enum import Enum
from gurux_dlms.enums import DataType


class RangeOfValues(Enum):
    """DATA — типы данных и допустимые значения/диапазоны для объектов GXDLMSData.

    Передаточные коэффициенты заданы дискретными списками (выбор через random.choice),
    номер аварийного тарифа — непрерывным диапазоном [min, max] (через random.randint).
    """

    # Передаточный коэффициент по активной мощности (UINT16, дискретный список).
    ACTIVE_POWER_DATA_TYPE = DataType.UINT16
    ACTIVE_POWER_COEFFICIENTS = [
        1000, 1200, 1250, 1500, 1875, 2000, 2500, 3000,
        3750, 5000, 6000, 7500, 10000, 15000, 30000,
    ]

    # Передаточный коэффициент по реактивной мощности (UINT16, дискретный список).
    REACTIVE_POWER_DATA_TYPE = DataType.UINT16
    REACTIVE_POWER_COEFFICIENTS = [
        1000, 1200, 1250, 1500, 1875, 2000, 2500, 3000,
        3750, 5000, 6000, 7500, 10000, 15000, 30000,
    ]

    # Номер аварийного тарифа (UINT8, непрерывный диапазон [min, max]).
    EMERGENCY_TARIFF_DATA_TYPE = DataType.UINT8
    EMERGENCY_TARIFF_RANGE = [1, 8]

    # Интервал интегрирования 1 (UINT8, дискретный список).
    INTEGRATION_INTERVAL_1_DATA_TYPE = DataType.UINT8
    INTEGRATION_INTERVAL_1_VALUES = [1, 2, 3, 5, 10, 15, 20, 30, 60]

    # Интервал интегрирования 2 — параметры сети (UINT8, дискретный список).
    INTEGRATION_INTERVAL_2_DATA_TYPE = DataType.UINT8
    INTEGRATION_INTERVAL_2_VALUES = [1, 2, 3, 5, 10, 15, 20, 30, 60]

    # Режим работы импульсного выхода (ENUM, дискретный список).
    # 1-й импульсный выход (правый светодиод, РЭ) поддерживает режимы 2–7.
    PULSE_OUTPUT_1_DATA_TYPE = DataType.ENUM
    PULSE_OUTPUT_1_VALUES = [2, 3, 4, 5, 6, 7]

    # 2-й импульсный выход (левый светодиод, АЭ) поддерживает режимы 1–7, 108, 116.
    PULSE_OUTPUT_2_DATA_TYPE = DataType.ENUM
    PULSE_OUTPUT_2_VALUES = [1, 2, 3, 4, 5, 6, 7, 108, 116]
