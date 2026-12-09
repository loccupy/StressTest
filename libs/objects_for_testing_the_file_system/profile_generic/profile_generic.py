from random import sample

from gurux_dlms.objects import (GXDLMSCaptureObject, GXDLMSData,
                                GXDLMSDisconnectControl, GXDLMSHdlcSetup,
                                GXDLMSProfileGeneric, GXDLMSRegister)

from libs.objects_for_testing_the_file_system.profile_generic.range_of_values import (
    RangeOfValues,
)

# Сколько случайных разрешённых OBIS закладываем в captureObjects профиля.
# Профиль допускает до 32 параметров, для стресс-теста берём случайные 15.
CAPTURE_OBJECTS_COUNT = 15

# Атрибут профиля, в котором лежит список captureObjects (см. GXDLMSProfileGeneric).
CAPTURE_OBJECTS_ATTRIBUTE = 3

# Индекс атрибута «значение» у объектов Data/HdlcSetup/Register.
VALUE_ATTRIBUTE_DEFAULT = 2


class ProfileGeneric:
    """Аналог классов Data/Limiters, но для объектов GXDLMSProfileGeneric.

    Профиль позволяет вывести в основное меню до 32 параметров. Запись
    captureObjects (атрибут 3) наполняет профиль списком ссылок на объекты —
    берём случайные CAPTURE_OBJECTS_COUNT разрешённых OBIS. Какой класс
    создаётся и каким атрибутом «захватывается» объект — зависит от его OBIS:

      - 0.0.22.0.0.255 / 0.1.22.0.0.255 / 0.2.22.0.0.255 -> GXDLMSHdlcSetup, атрибут 2;
      - 0.0.96.1.2.255 / 0.0.96.1.8.255 / 0.0.96.4.3.255 / 0.0.96.1.0.255 /
        0.0.0.9.1.255 / 0.0.0.9.2.255 -> GXDLMSData, атрибут 2;
      - 0.0.96.3.10.255 -> GXDLMSDisconnectControl, атрибут 3;
      - всё остальное -> GXDLMSRegister, атрибут 2.
    """

    # OBIS, которым соответствует класс GXDLMSHdlcSetup.
    HDLC_SETUP_OBIS = ("0.0.22.0.0.255", "0.1.22.0.0.255", "0.2.22.0.0.255")
    # OBIS, которым соответствует класс GXDLMSData.
    DATA_OBIS = (
        "0.0.96.1.2.255", "0.0.96.1.8.255", "0.0.96.4.3.255", "0.0.96.1.0.255",
        "0.0.0.9.1.255", "0.0.0.9.2.255",
    )
    # OBIS, которому соответствует класс GXDLMSDisconnectControl.
    DISCONNECT_CONTROL_OBIS = ("0.0.96.3.10.255",)

    def __init__(self, obis, meter_type):
        self.obis = obis
        self.meter_type = meter_type
        self.recorded_values = {
            "capture_objects": None,
        }
        self.read_values = {
            "capture_objects": None,
        }
        self.pg = GXDLMSProfileGeneric(obis)
        self.allowed_obis = RangeOfValues.get_allowed(meter_type)

    @staticmethod
    def _resolve_capture(obis):
        """Возвращает (obj, capture_object) для заданного OBIS.

        obj — DLMS-объект нужного класса; capture_object — ссылка
        GXDLMSCaptureObject(attribute_index, data_index=0), указывающая,
        какой атрибут объекта выводится в профиль.
        """
        if obis in ProfileGeneric.HDLC_SETUP_OBIS:
            obj = GXDLMSHdlcSetup(obis)
            attr = VALUE_ATTRIBUTE_DEFAULT
        elif obis in ProfileGeneric.DATA_OBIS:
            obj = GXDLMSData(obis)
            attr = VALUE_ATTRIBUTE_DEFAULT
        elif obis in ProfileGeneric.DISCONNECT_CONTROL_OBIS:
            obj = GXDLMSDisconnectControl(obis)
            attr = 3  # Атрибут 3 — состояние выходного контакта разъединителя.
        else:
            obj = GXDLMSRegister(obis)
            attr = VALUE_ATTRIBUTE_DEFAULT
        capture_object = GXDLMSCaptureObject(attr, 0)
        return obj, capture_object

    @classmethod
    def _capture_signature(cls, captured):
        """Нормализует набор capture-объектов в неизменяемый кортеж для сверки.

        captureObjects приходят/читаются как список кортежей (obj, capture_object).
        Чтобы сверка была независима от порядка возврата счётчиком, каждый элемент
        приводим к подписи (logical_name, attribute_index, data_index) и сортируем.
        При записи объекты строятся заранее, при чтении — возвращаются из pg.
        """
        signature = []
        for obj, capture in captured:
            signature.append(
                (str(obj.logicalName), capture.attributeIndex, capture.dataIndex)
            )
        return tuple(sorted(signature))

    @classmethod
    def _obis_signature(cls, chosen):
        """То же, что _capture_signature, но из голого списка выбранных OBIS."""
        signature = []
        for obis in chosen:
            _, capture = cls._resolve_capture(obis)
            signature.append((str(obis), capture.attributeIndex, capture.dataIndex))
        return tuple(sorted(signature))

    def set_capture_objects(self, connection):
        """Записывает случайный набор captureObjects в атрибут 3 профиля.

        Берём CAPTURE_OBJECTS_COUNT случайных разрешённых OBIS и закладываем их
        в pg.captureObjects (список кортежей (obj, capture_object)), затем
        записываем атрибут 3 профиля через open_and_close_connection.write(pg, 3).

        connection должен иметь метод write(item, attribute_index) — как reader
        из GXDLMSReader или open_and_close_connection.
        """
        chosen = sample(self.allowed_obis, CAPTURE_OBJECTS_COUNT)
        self.pg.captureObjects = [
            self._resolve_capture(obis) for obis in chosen
        ]
        connection.write(self.pg, CAPTURE_OBJECTS_ATTRIBUTE)
        self.recorded_values["capture_objects"] = self._obis_signature(chosen)
        print(f"Профиль {self.obis}: записано {len(chosen)} capture-объектов")

    def read_capture_objects(self, connection):
        """Заново считывает captureObjects (атрибут 3) профиля.

        connection.read(pg, 3) возвращает список кортежей (obj, capture_object) —
        они же складываются в pg.captureObjects. Нормализуем их в подпись
        _capture_signature и сохраняем в read_values для сверки с "планом".
        """
        connection.read(self.pg, CAPTURE_OBJECTS_ATTRIBUTE)
        self.read_values["capture_objects"] = self._capture_signature(
            self.pg.captureObjects
        )
        print(f"Профиль {self.obis}: считано {len(self.pg.captureObjects)} capture-объектов")

    def _get_random_value(self):
        """Совместимость стиля с Data::_get_random_value не требуется.

        Значение здесь — сам набор OBIS, подбирается случайно в
        set_capture_objects (см. sample). Оставлен как заглушка для единообразия.
        """
        return None