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
    if not lock.tryLock(5000):  # a restart may still be releasing it
        return 0  # already running: one Familiar is enough
    settings = load_settings()
    held = {}

    def start(identity=None):
        if identity:
            settings.identity = identity
            settings.save()
        from familiar.app import Familiar

        held["familiar"] = Familiar(settings)  # kept alive for the app's lifetime

    if settings.fresh or "--interview" in sys.argv:
        # First run: Claude designs this install's Familiar before it appears.
        from familiar.interview import InterviewWindow

        held["interview"] = InterviewWindow(settings, first_run=True)
        held["interview"].finished.connect(start)
        held["interview"].show()
    else:
        start()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
