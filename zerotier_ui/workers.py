from __future__ import annotations

import traceback
from typing import Any, Callable

from PyQt6.QtCore import QObject, QRunnable, QThreadPool, pyqtSignal

_ACTIVE: set["Worker"] = set()


class _Signals(QObject):
    result = pyqtSignal(object)
    error = pyqtSignal(object)
    finished = pyqtSignal()


class Worker(QRunnable):
    def __init__(self, fn: Callable[[], Any]):
        super().__init__()
        self.fn = fn
        self.signals = _Signals()

    def run(self) -> None:
        try:
            self.signals.result.emit(self.fn())
        except Exception as exc:
            if not str(exc):
                exc = RuntimeError(traceback.format_exc(limit=1).strip())
            self.signals.error.emit(exc)
        finally:
            self.signals.finished.emit()


def run_async(
    fn: Callable[[], Any],
    on_result: Callable[[Any], None] | None = None,
    on_error: Callable[[object], None] | None = None,
    on_finished: Callable[[], None] | None = None,
) -> Worker:
    worker = Worker(fn)
    _ACTIVE.add(worker)

    def cleanup() -> None:
        _ACTIVE.discard(worker)
        if on_finished is not None:
            on_finished()

    if on_result is not None:
        worker.signals.result.connect(on_result)
    if on_error is not None:
        worker.signals.error.connect(on_error)
    worker.signals.finished.connect(cleanup)
    QThreadPool.globalInstance().start(worker)
    return worker
