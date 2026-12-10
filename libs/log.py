import logging

from libs.connecting import Configuration


class ConfigFileHandler(logging.Handler):
    """Пишет log-записи в файл теста (тот же Configuration.filename).

    Имя файла разрешается в момент записи, поэтому корректно работает даже если
    Configuration.filename переопределён позже (например, при запуске теста).
    """

    def emit(self, record):
        try:
            msg = self.format(record)
            with open(Configuration.filename, "a", encoding="utf-8") as file:
                file.write(msg + "\n")
        except Exception:
            pass


def setup_logging():
    """Конфигурирует logging.

    WARNING/ERROR пишутся в stderr (в приложении — в GUI через EmittingStream)
    и в файл теста (Configuration.filename). DEBUG/INFO не логируются.
    """
    root = logging.getLogger()
    root.setLevel(logging.WARNING)

    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")

    console = logging.StreamHandler()
    console.setLevel(logging.WARNING)
    console.setFormatter(fmt)
    # root.addHandler(console)

    file_handler = ConfigFileHandler()
    file_handler.setLevel(logging.WARNING)
    file_handler.setFormatter(fmt)
    root.addHandler(file_handler)
