import datetime

from gurux_dlms.objects import GXDLMSDisconnectControl
from libs.utils import interruptible_sleep
from libs.write_file import write_file


def _ensure_relay_reconnected(base_connect, emergency_connect):
    """Включает реле ведущего счётчика обратно, если оно выключено (при остановке).

    Пробует сначала основной канал, при неудаче — резервный. Читает фактическое
    состояние выхода реле и подаёт команду на замыкание только если реле разомкнуто.
    Ошибки логируются, но не прерывают остановку. Порт закрывается в любом случае.
    """
    for channel_idx, connect in enumerate((base_connect, emergency_connect), start=1):
        reader, setting = connect
        try:
            if not setting.media.isOpen():
                setting.media.open()
            reader.initializeConnection()

            relay = GXDLMSDisconnectControl("0.0.96.3.10.255")
            # Атрибут 2 — состояние выхода реле: True = замкнуто (включено), False = разомкнуто (выключено).
            output_state = reader.read(relay, 2)
            if output_state:
                print("Реле ведущего уже включено — реконнект не требуется")
            else:
                reader.relay_reconnect()
                print("Реле ведущего включено (после остановки)")
            reader.disconnect()
            setting.media.close()
            return  # включили реле через один из каналов
        except Exception as e:
            print(f"Не удалось включить реле ведущего при остановке (канал {channel_idx}): {e}")
            try:
                setting.media.close()
            except Exception:
                pass
    # Оба канала не сработали — реле могло остаться разомкнутым.
    print("ВНИМАНИЕ: не удалось включить реле ведущего ни по одному каналу")


def _connection_is_configured(connect):
    """Возвращает True, если канал реально настроен (порт задан и не 'COM')."""
    try:
        port = connect[1].media.port
        return bool(port) and str(port) != "COM"
    except Exception:
        return False


def relay_reconnect_connect(base_connect, emergency_connect, count, sleep_time_after_disconnect,
                            sleep_time_after_reconnect, should_stop=None):
    # should_stop — вызываемая функция, возвращающая True, когда нужно остановить тест.
    # Раньше цикл повторов не проверял флаг остановки: при неудачном реконнекте
    # `x == 3 -> swap -> x = 1 -> continue` зацикливался бесконечно, и кнопка «Стоп»
    # не срабатывала до тех пор, пока поток находится внутри этой функции.
    if should_stop is None:
        should_stop = lambda: False

    emergency_available = _connection_is_configured(emergency_connect)

    try:
        relay = GXDLMSDisconnectControl("0.0.96.3.10.255")
        x = 1
        swapped = False  # уже переключились на резервный канал (одного переключения достаточно)
        relay_disconnected = False  # реле разомкнуто и ещё не включено обратно
        while x <= 3:
            if should_stop():
                break
            connect = base_connect
            setting = connect[1]
            reader = connect[0]
            try:
                if not setting.media.isOpen():
                    setting.media.open()

                reader.initializeConnection()

                if reader.read(relay, 4) != 2:
                    relay.controlMode = 4
                    reader.write(relay, 4)
                    print('Установлен режим реле 2')

                reader.relay_disconnect()  # вылетает если реле уже разомкнуто ??
                relay_disconnected = True
                reader.disconnect()
                if interruptible_sleep(sleep_time_after_disconnect, should_stop):
                    break
                reader.initializeConnection()
                reader.relay_reconnect()
                relay_disconnected = False
                reader.disconnect()
                setting.media.close()
                break
            except Exception as e:
                reader.close()
                time_str = str(datetime.datetime.now())
                write_file(f'>> Неудачное соединения во время дисконнекта-реконнекта реле №{x}!!! \n'
                           f' Ошибка {e.args}\n'
                           f' Реальное время: {time_str} >> Итерация выкл/вкл №{count}\n\n')
                if should_stop():
                    break
                if x == 3:
                    if emergency_available and not swapped:
                        # Переключаемся на резервный канал (один раз).
                        base_connect, emergency_connect = emergency_connect, base_connect
                        write_file(f">> Переключение на резервный канал ({base_connect[1].media.port})\n\n")
                        swapped = True
                        x = 1
                        continue
                    elif swapped:
                        raise Exception(
                            "Не удалось восстановить реле ведущего счётчика: основной и резервный "
                            "каналы недоступны. Остановка теста."
                        )
                    else:
                        raise Exception(
                            "Не удалось восстановить реле ведущего счётчика: основной канал "
                            "недоступен, резервный не настроен. Остановка теста."
                        )
                x += 1
                if interruptible_sleep(3, should_stop):
                    break
                continue

        # Выход из цикла (в т.ч. по остановке) с разомкнутым реле — обязательно
        # замыкаем его обратно, чтобы не оставить счётчик обесточенным.
        if relay_disconnected:
            _ensure_relay_reconnected(base_connect, emergency_connect)

        if not should_stop():
            interruptible_sleep(sleep_time_after_reconnect, should_stop)
        # Возвращаем пару (основное, резервное) соединения. Если внутри функции произошёл
        # swap из-за отказа основного канала, возвращённые ссылки уже поменяны местами, и
        # вызывающий код сохраняет переключение на резервный канал (RS) между итерациями
        # теста. Без возврата swap терялся по выходе из функции (исправление P0 №1).
        return base_connect, emergency_connect
    except Exception as e:
        print(f'Ошибка при установке реле {e}')
        raise e
