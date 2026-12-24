"""One writer at a time in a folder: a read-change-write of a shared file (footage/credits.json) by two
`sve` at once must not lose what the other one wrote.

The operating system holds the lock and frees it when the process ends, however it ends: a killed run
never leaves it behind. On macOS and Linux the folder itself is locked (no extra file, and any spelling
of its path is the same folder); Windows cannot, so an empty file in the temporary folder stands for it.
"""
from __future__ import annotations

import errno
import os
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

from ...domain.models import UserError

WAIT_SECONDS = 60.0          # the lock is only held while a record is written (or a cleaning is done)
_BUSY = (errno.EWOULDBLOCK, errno.EAGAIN, errno.EACCES, errno.EDEADLK)

if os.name == "nt":
    import msvcrt

    def _open(folder: Path) -> int:
        st = os.stat(folder)
        return os.open(Path(tempfile.gettempdir()) / f"sve_{st.st_dev}_{st.st_ino}.lock", os.O_RDWR | os.O_CREAT)

    def _take(fd: int) -> None:
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
else:
    import fcntl

    def _open(folder: Path) -> int:
        return os.open(folder, os.O_RDONLY)

    def _take(fd: int) -> None:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)


@contextmanager
def folder_lock(folder: Path, wait: float | None = None):
    """Waits (WAIT_SECONDS at most, then UserError) until no other process has `folder`. It cannot be taken
    twice by the same run. A disk that has no locks works without one."""
    fd = _open(Path(folder))
    try:
        until = time.monotonic() + (WAIT_SECONDS if wait is None else wait)
        while True:
            try:
                _take(fd)
                break
            except OSError as e:
                if e.errno not in _BUSY:
                    break                   # not supported there (some network disks)
            if time.monotonic() >= until:
                raise UserError(f"Another sve is writing in {folder}; try again when it finishes")
            time.sleep(0.05)
        yield
    finally:
        os.close(fd)                        # frees the lock too
