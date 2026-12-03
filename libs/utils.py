from time import sleep, monotonic


def interruptible_sleep(seconds, should_stop):
    """Спит пошагово, возвращая True, если сон прерван остановкой теста.

    Разбивает ожидание на интервалы по 0.5 с и между ними проверяет should_stop(),
    чтобы оперативно реагировать на остановку теста (в т.ч. внутри длинных циклов
    реле и повторных подключений).
    """
    deadline = monotonic() + seconds
    while True:
        remaining = deadline - monotonic()
        if remaining <= 0:
            return False
        if should_stop():
            return True
        sleep(min(0.5, remaining))
