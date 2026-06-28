"""Single-instance lock so only one listener/dispatcher runs at a time.

Two listeners sharing ``~/.macaroni/watch_state.json`` race on the cursor and
double-handle messages. This guards against that with a PID lockfile: the first
process wins; a second refuses to start. Stale locks (whose process has died) are
detected and reclaimed automatically.
"""
from __future__ import annotations

import atexit
import errno
import os
import signal

HOME = os.path.expanduser(os.environ.get("MACARONI_HOME", "~/.macaroni"))


def lock_path(name: str = "listen") -> str:
    return os.path.join(HOME, f"{name}.lock")


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except OSError as exc:
        return exc.errno == errno.EPERM  # exists but owned by someone else
    return True


def read_pid(name: str = "listen") -> int | None:
    try:
        with open(lock_path(name)) as fh:
            return int(fh.read().strip())
    except (FileNotFoundError, ValueError):
        return None


def is_running(name: str = "listen") -> int | None:
    """Return the PID of a live holder, or None."""
    pid = read_pid(name)
    return pid if pid and _pid_alive(pid) else None


class AlreadyRunning(RuntimeError):
    def __init__(self, pid: int):
        self.pid = pid
        super().__init__(f"another macaroni listener is already running (pid {pid})")


class single_instance:
    """Context manager that holds an exclusive lock for ``name``.

    Raises :class:`AlreadyRunning` if a live process already holds it.
    """

    def __init__(self, name: str = "listen"):
        self.name = name
        self.path = lock_path(name)
        self.acquired = False

    def __enter__(self) -> "single_instance":
        os.makedirs(HOME, exist_ok=True)
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
            except FileExistsError:
                pid = read_pid(self.name)
                if pid and _pid_alive(pid):
                    raise AlreadyRunning(pid)
                # stale lock — the holder is gone; reclaim it.
                try:
                    os.unlink(self.path)
                except FileNotFoundError:
                    pass
                continue
            with os.fdopen(fd, "w") as fh:
                fh.write(str(os.getpid()))
            self.acquired = True
            atexit.register(self.release)
            self._install_signal_cleanup()
            return self

    def _install_signal_cleanup(self) -> None:
        def _handler(signum, frame):
            self.release()
            # restore default and re-raise so the process actually exits
            signal.signal(signum, signal.SIG_DFL)
            os.kill(os.getpid(), signum)

        for sig in (signal.SIGTERM, signal.SIGINT):
            try:
                signal.signal(sig, _handler)
            except (ValueError, OSError):  # not in main thread, etc.
                pass

    def release(self) -> None:
        if self.acquired:
            try:
                os.unlink(self.path)
            except FileNotFoundError:
                pass
            self.acquired = False

    def __exit__(self, *exc) -> None:
        self.release()
