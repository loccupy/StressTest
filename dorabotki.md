# Чек-лист доработок проекта StressTest
# Обновлено: 2026-10-14 (статусы сверены с фактическим содержимым файлов)

## P0 — Критические (исправлять сразу)

### ~~1. Фолбэк на резервный канал не сохраняется между вызовами~~
**Файл:** `libs/relay_reconnect_connect.py`, `libs/Worker.py`  
**Проблема:** Swap `base_connect, emergency_connect = emergency_connect, base_connect` (строка 43) работает только внутри локального scope функции. При возврате в `Worker.run()` ссылки не меняются — тест продолжает биться об отказавший канал оптопорта вместо постоянного переключения на RS.  

**Статус: исправлено (2026-10-14).**
- `relay_reconnect_connect(...)` теперь возвращает кортеж `(base_connect, emergency_connect)` в конце успешного прохода (`return` добавлен после `sleep(sleep_time_after_reconnect)`). Если внутри произошёл swap на 3-й неудачной попытке, возвращённые ссылки уже поменяны местами.
- В `Worker.run()` (строка 82) вызов обёрнут в присваивание: `base_connection_for_lead_meter, emergency_connection_for_lead_meter = relay_reconnect_connect(...)`. Переключение канала персистентно между итерациями цикла `while self.running`.
- Проверено: `ast.parse` обоих файлов без ошибок синтаксиса. Объекты соединения — списки `[reader, settings]`; swap меняет ссылки, `return` выносит их наружу, вызывающий код перезаписывает переменные цикла.

---

## P1 — Высокий приоритет (исправлять до следующего релиза)

### ~~4. Нет защиты от двойного нажатия «Пуск»~~
**Статус: исправлено** (в `ui_start_reboot.py`). `start_thread()` проверяет `self.worker.isRunning()` и возвращается при работающем потоке; кнопка блокируется после старта (`setEnabled(False)`), разблокируется в `stop_thread()` и через `self.worker.finished.connect(...)` — в т.ч. при самопроизвольном завершении потока.

### ~~5. closeEvent не дожидается остановку потока Worker~~
**Статус: исправлено** (в `ui_start_reboot.py`, метод `closeEvent`) безопасная последовательность **stop → disconnect → wait/terminate**:
1. `self.worker.running = False` (флаг; `quit()` не работает — `run()` переопределён).
2. Отвязка слотов до ожидания: `worker.signal.disconnect(update_text)` и `stream.textWritten.disconnect(on_text_written)` в `try/except (RuntimeError, TypeError)`.
3. `if not self.worker.wait(3000): self.worker.terminate(); self.worker.wait(2000)`.
4. После полной остановки — восстановление `sys.stdout/stderr`, `save_settings()`, `super().closeEvent(event)`.
(Прежняя итерация с `wait(30000)` и резкой заменой stdout вызывала падение процесса `0xC0000409`; устранена.)

### 6. [Неактуально] Telegram-спам на каждую ошибку шины
**Файл:** `libs/write_file.py`. Функционал Telegram-уведомлений не запущен — отметить неактуальным до его включения.

### ~~7. Тексты валидации путают ведущий и ведомый счётчики~~
**Статус: исправлено** (в `ui_start_reboot.py`). Во всех шести `QMessageBox.warning` заменено «ведущего» → «ведомого».

### ~~8. on_text_written вызывает QApplication.processEvents()~~
**Статус: исправлено** (в `ui_start_reboot.py`). Вызов `QApplication.processEvents()` удалён; остался только `ensureCursorVisible()`.

---

## P2 — Средний приоритет (по мере возможности)

### 9. Глобальное мутабельное состояние класса Configuration
**Файл:** `libs/connecting.py` (строки 6–42). Все настройки — class-атрибуты `Configuration`: два запуска конфликтуют, нет изоляции, сложно мокировать в тестах.  
**Что сделать:** Завести dataclass `TestConfig`, заполнять из `parser_for_ui_data.py` и передавать явно в `Worker.__init__()`, `check_connect_*`, `main_loop`, `relay_reconnect_connect`. `Configuration` заменить на инстанс или удалить.

### ~~10. Дублирование кода для 6 ведомых счётчиков~~
**Статус: исправлено (циклизация), подтверждено чтением всех 4 файлов 2026-10-14.**
- `Worker.run()` — цикл `for meter_num in range(1, 7)` и список `wingman_connections`; состояние ведомого n-го счётчика в `i_values[n]`.
- `libs/parser_for_ui_data.py` — **зациклен этим шагом** (раньше оставался ручной копипастой шести блоков, из-за чего в диффе изменений не было). Чтение шести `com_port`/`type` сведено к списковому включению по `labels`, запись в `Configuration.com_for_{n}_meter`/`device_type_for_{n}_meter` — к одному циклу `for idx in range(6)` с `setattr`. Семантика прежняя: поле перезаписывается только когда значение `!= 'COM'`. Проверено `ast.parse`.
- `libs/connecting.py` — одна функция `connection_for_wingman_meter` вместо шести копий; поля 1–6 (7-го нет, см. №11).
- `ui_start_reboot.py` — циклы в `create_meter_rows` и `check_fields`.

### ~~11. Неиспользуемые поля com_for_7_meter и i_7~~
**Файлы:** `libs/connecting.py`. **Статус: исправлено (2026-10-14).** Активные объявления `com_for_7_meter` / `device_type_for_7_meter` удалены из класса `Configuration` — они использовались только в мёртвом закомментированном коде и создавали ложное впечатление поддержки 7-го счётчика. Закомментированный блок `connection_for_7_wingman_meter` тоже удалён (ссылался на несуществующие поля). Остальной код файла не тронут. Проверено `ast.parse`.

### ~~12. Функции read_log возвращают None при ошибке~~
**Файл:** `libs/read_log.py`. **Статус: исправлено (2026-10-14).** В `read_voltage_of_any_phase_for_ozz`, `read_self_diagnostic_logs`, `read_on_off_log`, `read_time_correction_log` в блок `except` добавлен `return` со строкой-заглушкой вида `"Ошибка чтения журнала …: {e.args}"`. Теперь при сбое возвращается текст, а не `None`, и в лог не попадает «None». Отрицательные индексы (`entries_in_use - 19 / -4 / -3`) не менял: они корректны при выполнении условия «записей не меньше 20/5/4», зафиксированном в комментарии `Configuration`; реальная проверка при малом числе записей остаётся отдельной задачей (см. примечание ниже). Проверено `ast.parse`.
**Примечание:** поведение при меньшем числе записей, чем ожидает сдвиг (например, `entries_in_use < 20`), не проверял на живом счётчике — это требует реального устройства или мока gurux-читалки.

### ~~13. write_file / Worker открывает файл без encoding~~
**Статус: исправлено (2026-10-14).** В `Worker.run()` `open(Configuration.filename, "a", errors="ignore")` → добавлен `encoding="utf-8"` (как в `write_file.py:19`). Проверено `ast.parse`.

---

## P3 — Низкий приоритет (очистка и техдолг)

### ~~14. requirements.txt — мусорный pip freeze (103 пакета)~~
**Файл:** `requirements.txt`, `dev-requirements.txt`. **Статус: исправлено (2026-10-14).** 
- Выяснен реальный набор сторонних импортов проекта (`grep` по всем `.py`): `PyQt5`, `gurux-common`, `gurux-dlms`, `gurux-net`, `gurux-serial`, `notifiers`, `pandas` — всё остальное stdlib или локальные модули `libs`.
- `requirements.txt` переписан на чистый runtime-набор (7 пакетов); ранее был в UTF-16LE — теперь обычный ASCII (pip не читает UTF-16). `numpy`/`python-dateutil` убраны: их подтянет pip как транзитивные зависимости `pandas`.
- Создан `dev-requirements.txt` с test/build-пакетами (`pytest-*`, `allure-pytest`, `auto-py-to-exe`, `pyinstaller`, `openpyxl`, `XlsxWriter` для эксель-экспорта логов).
- Мусор, не импортируемый нигде (`opencv-*`, `psycopg`, `PyMySQL`, `pywinauto`, `eventlet`, `gevent`, `SQLAlchemy`, `minimalmodbus` и т.п.), удален полностью — это и была цель чистки.

### ~~15. Сообщение об ошибке говорит «excel_file», но пишется .txt~~
**Файл:** `libs/write_file.py:22`. **Статус: исправлено (2026-10-14).** Текст в `except` изменён с «...записать в excel_file...» на «...записать в log файл...».

### 16. Отсутствует стандартная библиотека logging
**Файл:** весь проект. Весь вывод идёт через `print()` (перехвачен GUI `EmittingStream`); сообщения Gurux (TraceLevel.INFO) сливаются с пользовательским выводом, уровни не разделяются.  
**Что сделать:** Подключить `logging`: debug/info → лог-файл, error/warning → stderr + Telegram; GUI получает только `signal.emit()`.
