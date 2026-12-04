class TestDataStore:
    """Хранит записанные и прочитанные значения лимитеров/данных и сравнивает их.

    Хранилище разделено по счётчикам (ключ-пространство имён `counter`): записанный
    «план» и фактические прочитанные значения каждого ведомого счётчика живут в
    своей отдельной ячейке. Это гарантирует, что сверка сохранности
    («after_cycle») сравнивает показания СВОЕГО счётчика со СЛЕДУЮЩИМ циклом того
    же счётчика, а не со значениями соседнего ведомого счётчика.

    Одни и те же OBIS-коды есть у всех счётчиков, поэтому без разделения по
    счётчику план последнего записавшего счётчика «протекал» в проверку
    следующего и выдавал ложные расхождения.
    """

    def __init__(self):
        # counter -> {"recorded": {obis: {...}}, "read_values": {obis: {...}}}
        self._stores = {}

    def _slot(self, counter=None):
        key = counter if counter is not None else ""
        store = self._stores.get(key)
        if store is None:
            store = {"recorded": {}, "read_values": {}}
            self._stores[key] = store
        return store

    def record(self, obis, values, counter=None):
        """Сохраняет записанные значения по OBIS для указанного счётчика."""
        self._slot(counter)["recorded"][obis] = dict(values)

    def read(self, obis, values, counter=None):
        """Сохраняет прочитанные значения по OBIS для указанного счётчика."""
        self._slot(counter)["read_values"][obis] = dict(values)

    def has_recorded(self, counter=None):
        """Есть ли записанный «план» хотя бы для одного OBIS у этого счётчика."""
        return bool(self._slot(counter)["recorded"])

    def recorded_count(self, counter=None):
        """Количество OBIS в записанном «плане» этого счётчика."""
        return len(self._slot(counter)["recorded"])

    def compare(self, obis, counter=None):
        """Сравнивает записанные и прочитанные значения для одного OBIS этого счётчика.

        Возвращает (True, []) если совпадают, (False, [список несовпадений])."""
        slot = self._slot(counter)
        recorded = slot["recorded"]
        read_values = slot["read_values"]

        if obis not in recorded:
            return False, [f"Нет записанных данных для {obis}"]
        if obis not in read_values:
            return False, [f"Нет прочитанных данных для {obis}"]

        mismatches = []
        for key in recorded[obis]:
            rec = recorded[obis][key]
            rd = read_values[obis][key]
            if rec != rd:
                if rec is None:
                    mismatches.append(f"{key}: запись НЕ удалась (прочитано={rd})")
                else:
                    mismatches.append(f"{key}: записано={rec}, прочитано={rd}")
        return len(mismatches) == 0, mismatches

    def compare_all(self, counter=None):
        """Сравнивает все сохранённые OBIS-коды этого счётчика.

        Возвращает (True, []) если все совпали, (False, список проблем)."""
        slot = self._slot(counter)
        all_ok = True
        all_issues = []

        for obis in slot["recorded"]:
            ok, issues = self.compare(obis, counter)
            if not ok:
                all_ok = False
                for issue in issues:
                    all_issues.append(f"{obis}: {issue}")

        return all_ok, all_issues