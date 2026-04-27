"""Concurrent-run lock (fn-3.11)."""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Self


class RunLock:
    """File-based lock to prevent concurrent ccaudit invocations from
    clobbering artifacts/. Uses O_EXCL to acquire atomically.
    """

    def __init__(self, path: Path) -> None:
        self.path = path

    def __enter__(self) -> Self:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            fd = os.open(str(self.path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        except FileExistsError as e:
            raise RuntimeError(
                f"another ccaudit run holds the lock at {self.path}; "
                f"remove the file if certain no other run is active"
            ) from e
        with os.fdopen(fd, "w") as f:
            f.write(f"pid={os.getpid()}\nacquired_at={time.time()}\n")
        return self

    def __exit__(self, *exc) -> None:  # noqa: ANN001
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass


def with_lock(artifacts_dir: Path) -> RunLock:
    return RunLock(artifacts_dir / ".lock")
