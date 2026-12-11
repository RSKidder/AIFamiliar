"""Familiar: a Claude-powered companion that lives on your desktop."""
import os
import sys

from PySide6.QtCore import QLockFile
from PySide6.QtWidgets import QApplication

from familiar.config import DATA, load_settings, setup_logging


def main():
    setup_logging()
    app = QApplication(sys.argv)
    app.setApplicationName("Familiar")
    app.setQuitOnLastWindowClosed(False)
    lock = QLockFile(os.path.join(DATA, "familiar.lock"))
    if not lock.tryLock(100):
        return 0  # already running: one Familiar is enough
    from familiar.app import Familiar

    familiar = Familiar(load_settings())  # noqa: F841  (kept alive for the app's lifetime)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
