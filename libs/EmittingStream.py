import queue

from PyQt5.QtCore import QObject, pyqtSignal, QTimer


class EmittingStream(QObject):
    """Потокобезопасный перенаправляемый stdout/stderr для GUI.

    Рабочий поток (Worker) вызывает write() из произвольного потока — мы лишь кладём
    текст в потокобезопасную queue.Queue и НЕ эмитим Qt-сигнал из вторичного потока.
    Эмиссия textWritten происходит из QTimer, привязанного к главному (GUI) потоку,
    что исключает гонку на уровне Qt и краш 0xC0000409 (STATUS_STACK_BUFFER_OVERRUN).
    """

    textWritten = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._queue = queue.Queue()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._drain)
        self._timer.start(100)  # период слива накопленного текста, мс

    def write(self, text):
        # Вызывается из любого потока; только кладём в очередь (безопасно).
        self._queue.put(str(text))

    def flush(self):
        pass  # Необходимо для совместимости с sys.stdout

    def _drain(self):
        """Сливает накопленный текст одним сигналом (выполняется в GUI-потоке)."""
        chunks = []
        try:
            while True:
                chunks.append(self._queue.get_nowait())
        except queue.Empty:
            pass
        if chunks:
            self.textWritten.emit("".join(chunks))
