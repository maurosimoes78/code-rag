"""Runs indexing in a background thread and exposes its progress."""

from __future__ import annotations

import dataclasses
import logging
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from code_rag.domain.models import IndexReport
from code_rag.services.indexing import IndexingService

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class IndexJobStatus:
    state: str = "idle"  # idle | running | succeeded | failed
    total_files: int = 0
    processed_files: int = 0
    started_at: datetime | None = None
    finished_at: datetime | None = None
    report: IndexReport | None = None
    error: str | None = None
    counts: dict[str, int] = field(default_factory=dict)


class _ProgressObserver:
    """Observer: mirrors indexing events into the shared job status."""

    def __init__(self, runner: IndexJobRunner) -> None:
        self._runner = runner

    def on_started(self, total_files: int) -> None:
        with self._runner.lock:
            self._runner.current.total_files = total_files

    def on_file_done(self, path: str, status: str) -> None:
        with self._runner.lock:
            current = self._runner.current
            current.processed_files += 1
            current.counts[status] = current.counts.get(status, 0) + 1

    def on_finished(self) -> None:
        pass


class IndexJobRunner:
    """Allows a single indexing run at a time."""

    def __init__(self, service: IndexingService, root: Path) -> None:
        self._service = service
        self._root = root
        self.lock = threading.Lock()
        self.current = IndexJobStatus()
        self._thread: threading.Thread | None = None

    def status(self) -> IndexJobStatus:
        with self.lock:
            return dataclasses.replace(self.current, counts=dict(self.current.counts))

    def start(self) -> bool:
        """Starts a background run; returns False when one is already running."""
        with self.lock:
            if self.current.state == "running":
                return False
            self.current = IndexJobStatus(state="running", started_at=datetime.now(timezone.utc))
            self._thread = threading.Thread(target=self._run, name="code-rag-indexer", daemon=True)
            self._thread.start()
        return True

    def wait(self, timeout: float | None = None) -> None:
        thread = self._thread
        if thread is not None:
            thread.join(timeout)

    def _run(self) -> None:
        try:
            report = self._service.index(self._root, _ProgressObserver(self))
        except Exception as error:  # noqa: BLE001 - reported through the status
            logger.exception("indexing failed")
            with self.lock:
                self.current.state = "failed"
                self.current.error = str(error)
                self.current.finished_at = datetime.now(timezone.utc)
            return
        with self.lock:
            self.current.state = "succeeded"
            self.current.report = report
            self.current.finished_at = datetime.now(timezone.utc)
