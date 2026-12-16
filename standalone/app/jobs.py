from __future__ import annotations

import copy
import queue
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable, Sequence

from .discovery import discover_documents
from .exporter import export_document
from .models import ExportOptions, ExportResult


Exporter = Callable[[Path, ExportOptions, Any, Any], ExportResult]


class JobManager:
    def __init__(self, exporter: Exporter = export_document):
        self._exporter = exporter
        self._queue: queue.Queue[str | None] = queue.Queue()
        self._jobs: list[dict[str, Any]] = []
        self._by_id: dict[str, dict[str, Any]] = {}
        self._lock = threading.RLock()
        self._changed = threading.Condition(self._lock)
        self._shutdown = threading.Event()
        self._active_job_id: str | None = None
        self._worker = threading.Thread(target=self._run, name="psd-export-worker", daemon=True)
        self._worker.start()

    def submit(self, paths: Sequence[str], options: ExportOptions) -> list[str]:
        documents = discover_documents(paths)
        submitted: list[str] = []
        with self._changed:
            for source in documents:
                job_id = uuid.uuid4().hex
                option_snapshot = ExportOptions.from_mapping(options.to_dict())
                job = {
                    "id": job_id,
                    "source": source,
                    "options": option_snapshot,
                    "status": "waiting",
                    "output_directory": None,
                    "exported": 0,
                    "skipped": 0,
                    "failed": 0,
                    "error": "",
                }
                self._jobs.append(job)
                self._by_id[job_id] = job
                self._queue.put(job_id)
                submitted.append(job_id)
            self._changed.notify_all()
        return submitted

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            jobs = [self._public_job(job) for job in self._jobs]
        return {
            "jobs": jobs,
            "counts": {
                status: sum(job["status"] == status for job in jobs)
                for status in ("waiting", "processing", "success", "partial", "failed", "cancelled")
            },
        }

    def cancel_pending(self) -> int:
        cancelled = 0
        with self._changed:
            while True:
                try:
                    job_id = self._queue.get_nowait()
                except queue.Empty:
                    break
                if job_id is not None:
                    job = self._by_id[job_id]
                    if job["status"] == "waiting":
                        job["status"] = "cancelled"
                        cancelled += 1
                self._queue.task_done()
            self._changed.notify_all()
        return cancelled

    def clear_finished(self) -> int:
        terminal = {"success", "partial", "failed", "cancelled"}
        with self._changed:
            removed = [job for job in self._jobs if job["status"] in terminal]
            self._jobs = [job for job in self._jobs if job["status"] not in terminal]
            for job in removed:
                self._by_id.pop(job["id"], None)
            self._changed.notify_all()
            return len(removed)

    def wait_until_idle(self, timeout: float) -> bool:
        deadline = time.monotonic() + timeout
        with self._changed:
            while self._active_job_id is not None or any(
                job["status"] == "waiting" for job in self._jobs
            ):
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False
                self._changed.wait(remaining)
            return True

    def shutdown(self, timeout: float = 3.0) -> None:
        if self._shutdown.is_set():
            return
        self.cancel_pending()
        self._shutdown.set()
        self._queue.put(None)
        self._worker.join(timeout)

    @staticmethod
    def _public_job(job: dict[str, Any]) -> dict[str, Any]:
        return {
            key: str(value) if isinstance(value, Path) else copy.deepcopy(value)
            for key, value in job.items()
            if key != "options"
        }

    def _progress(self, job_id: str, state: dict[str, Any]) -> None:
        with self._changed:
            job = self._by_id[job_id]
            for key in ("output_directory", "exported", "skipped", "failed", "error"):
                if key in state:
                    job[key] = state[key]
            self._changed.notify_all()

    def _run(self) -> None:
        while True:
            job_id = self._queue.get()
            if job_id is None:
                self._queue.task_done()
                return
            with self._changed:
                job = self._by_id[job_id]
                if job["status"] != "waiting":
                    self._queue.task_done()
                    continue
                job["status"] = "processing"
                self._active_job_id = job_id
                self._changed.notify_all()
            try:
                result = self._exporter(
                    job["source"],
                    job["options"],
                    threading.Event(),
                    lambda state, current=job_id: self._progress(current, state),
                )
                with self._changed:
                    job.update(
                        status=result.status,
                        output_directory=result.output_directory,
                        exported=result.exported,
                        skipped=result.skipped,
                        failed=result.failed,
                        error=result.error,
                    )
            except Exception as exc:
                with self._changed:
                    job["status"] = "failed"
                    job["error"] = f"处理失败：{exc}"
            finally:
                with self._changed:
                    self._active_job_id = None
                    self._changed.notify_all()
                self._queue.task_done()
