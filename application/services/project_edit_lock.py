"""Exclusive desktop editing session for one project directory."""
import errno
import os
from pathlib import Path


class ProjectInUseError(OSError):
    pass


class ProjectEditLock:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self._file = (self.root / ".rasp5-edit.lock").open("a+b")
        try:
            if os.name == "nt":
                import msvcrt
                # Windows checks the requested read span even on an empty file.
                # Keep the reserved byte well beyond ordinary copy buffers.
                self._file.seek(1 << 40)
                msvcrt.locking(self._file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self._file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            self.close()
            if exc.errno in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                raise ProjectInUseError(
                    "This project is already open in another RASP5 window. "
                    "Close it there, then try again.\n\n%s" % self.root
                ) from exc
            raise

    def close(self):
        # Closing the handle (including on process exit) releases the OS lock.
        # Never unlink the marker: another opener may already hold its handle.
        self._file.close()
