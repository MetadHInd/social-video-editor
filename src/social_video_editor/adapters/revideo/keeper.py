"""Runs a program for as long as the engine lives: keeper.py <folder> <program> <arguments…>

The engine holds the other end of its standard input. When that closes, because the engine is done or because it was killed, the program is
closed and its folder deleted. Run as a file, on its own: it only uses the standard library.
"""
import os
import shutil
import signal
import subprocess
import sys
import threading
import time


def clear(folder: str, group: int) -> None:
    """Deletes the folder. The helpers of the program may outlive it for a moment, and write there meanwhile."""
    until = time.monotonic() + 10
    while True:
        try:
            if hasattr(os, "killpg"):
                os.killpg(group, signal.SIGKILL)
        except OSError:                                        # none is left
            pass
        shutil.rmtree(folder, ignore_errors=True)
        if not os.path.exists(folder) or time.monotonic() > until:
            return
        time.sleep(0.05)


def main(folder: str, *command: str) -> None:
    signal.signal(signal.SIGINT, signal.SIG_IGN)               # Ctrl-C is for the engine, which then lets go of it
    quiet = subprocess.DEVNULL
    child = subprocess.Popen(command, stdin=quiet, stdout=quiet, stderr=quiet, start_new_session=True)

    def end() -> None:
        code = child.wait()
        clear(folder, child.pid)
        os._exit(code if 0 <= code < 256 else 1)

    ending = threading.Thread(target=end)
    ending.start()
    while sys.stdin.buffer.read(1024):
        pass
    child.terminate()
    ending.join(5)
    child.kill()                                               # (it did not listen; nothing happens if it did)
    ending.join()


if __name__ == "__main__":
    main(*sys.argv[1:])
