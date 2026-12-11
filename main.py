"""Claude Companion: a dandelion on your desktop that you can talk to."""
import os
import sys

from PySide6.QtCore import QLockFile
from PySide6.QtWidgets import QApplication

from companion.config import DATA, load_settings, setup_logging


def main():
    setup_logging()
    app = QApplication(sys.argv)
    app.setApplicationName("Claude Companion")
    app.setQuitOnLastWindowClosed(False)
    lock = QLockFile(os.path.join(DATA, "companion.lock"))
    if not lock.tryLock(100):
        return 0  # already running: one dandelion is enough
    from companion.app import Companion

    companion = Companion(load_settings())  # noqa: F841  (kept alive for the app's lifetime)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
