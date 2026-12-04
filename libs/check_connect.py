from time import sleep

from gurux_dlms.objects import GXDLMSDisconnectControl


def check_connect_for_lead_meter(connect, text):
    print(text)
    reader = connect[0]
    settings = connect[1]
    try:
        if not settings.media.isOpen():
            settings.media.open()
        reader.initializeConnection()

        relay = GXDLMSDisconnectControl("0.0.96.3.10.255")
        if reader.read(relay, 4) != 2:
            relay.controlMode = 2
            reader.write(relay, 4)
            print('Установлен режим реле 2')
        reader.relay_disconnect()
        sleep(3)
        reader.relay_reconnect()

        reader.close()
        print("Соединение корректное")
        sleep(3)
    except Exception as e:
        settings.media.close()
        if text == "Проверка основного соединения с ведущим счетчиком":
            raise Exception(f'{text} >> Не удается установить соединение с ошибкой {e}. Остановка программы.')
        else:
            print(f'{text} >> Не удается установить соединение с ошибкой {e}. Выполнение программы продолжится.')


def check_connect_for_wingman_meter(connect, com, text, device_type=None):
    if com == "COM":
        print(text, ">> Счетчик не подключен")
        return
    print(text)
    reader = connect[0]
    settings = connect[1]
    try:
        if not settings.media.isOpen():
            settings.media.open()
        reader.initializeConnection()

        # Сверяем записанный (введённый) тип счётчика с фактическим, определённым
        # по модели из самого прибора (reader.deviceType после initializeConnection).
        if device_type is not None and reader.deviceType != device_type:
            raise Exception(
                f'{text} >> Записанный тип счётчика <<{device_type}>> не соответствует '
                f'фактическому <<{reader.deviceType}>>. Остановка программы.')

        # if reader.deviceType != 'TT':
        #     relay = GXDLMSDisconnectControl("0.0.96.3.10.255")
        #     if reader.read(relay, 4) != 2:
        #         relay.controlMode = 2
        #         reader.write(relay, 4)
        #         print('Установлен режим реле 2')
        #     reader.relay_disconnect()
        #     reader.relay_reconnect()

        reader.close()
        print(f'{text} >> Соединение корректное')
        sleep(3)
    except Exception as e:
        settings.media.close()
        raise Exception(f'{text} >> Не удается установить соединение при проверке соединения с {text[-16:]}'
                        f' с ошибкой {e}. Остановка программы.')
