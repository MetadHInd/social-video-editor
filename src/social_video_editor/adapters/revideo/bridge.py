"""The bridge with the page of renderer/: it is served here, on this computer only, and hands back each frame it draws.

    for rgb in draw(Job("code", 1080, 1920, 30, range(90), data={"steps": ["a = 1", "a = 2"]})): …

Chrome asks for the page, the job (what to draw) and its fonts, and sends the raw pixels of each frame. Every request has to carry
the secret of the session, so no other page can read or send anything. The address Chrome is opened with, which other programs of this
computer can see, only works once: whoever uses it first gets the secret.
"""
from __future__ import annotations

import atexit
import json
import os
import queue
import secrets
import select
import tempfile
import threading
import time
import weakref
from collections.abc import Iterator, Sequence
from contextlib import closing
from dataclasses import dataclass, field, replace
from functools import lru_cache
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from itertools import pairwise
from numbers import Integral
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import numpy as np

from ...domain.models import UserError
from ...log import log
from . import chrome

START, NEXT = 60.0, 30.0           # seconds to wait for the first frame (a cold Chrome) and for each one after it
AHEAD = 3                          # frames kept while nobody takes them: a vertical one is 8 MB
SHELL = b"<!doctype html><meta charset=utf-8><title>sve</title><body><script src=/page.js></script>"


@dataclass(frozen=True)
class Job:
    scene: str
    width: int
    height: int
    fps: int
    frames: Sequence[int]                                     # the numbers of the frames wanted, in order
    data: dict = field(default_factory=dict)
    background: str | None = "#000000"                       # None: transparent, and the frames are RGBA (straight alpha)
    fonts: dict[str, Path] = field(default_factory=dict)      # family → font file

    def __post_init__(self):
        def wrong(why: str):
            raise UserError(f"Scene '{self.scene}': {why}")
        whole = [isinstance(v, Integral) and not isinstance(v, bool) for v in (self.width, self.height, self.fps, *self.frames)]
        if not all(whole):
            wrong("its size, its frames per second and the numbers of its frames are whole numbers")
        if min(self.width, self.height, self.fps) < 1:
            wrong(f"{self.width}x{self.height} at {self.fps} fps cannot be drawn")
        if any(b < a for a, b in pairwise(self.frames)) or len(self.frames) and self.frames[0] < 0:
            wrong("its frames are asked for in order, from 0 on")
        for family, file in self.fonts.items():
            if not Path(file).is_file():
                wrong(f"the font '{family}' is not there: {file}")


@lru_cache(maxsize=1)
def page() -> bytes:
    return (resources.files("social_video_editor") / "data" / "renderer" / "page.js").read_bytes()


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    block_on_close = False

    def __init__(self, job: Job):
        super().__init__(("127.0.0.1", 0), _Handler)
        self.key, self.secret, self.size = secrets.token_urlsafe(24), secrets.token_urlsafe(24), job.width * job.height * 4
        self.lock, self.opened = threading.Lock(), False
        self.fonts = list(job.fonts.values())
        said = {"scene": job.scene, "width": job.width, "height": job.height, "fps": int(job.fps), "frames": [int(n) for n in job.frames],
                               "background": job.background, "data": job.data,
                               "fonts": [{"family": name, "url": f"/font/{i}"} for i, name in enumerate(job.fonts)]}
        try:
            self.job = json.dumps(said, allow_nan=False).encode()
        except (TypeError, ValueError) as e:
            self.server_close()
            raise UserError(f"Scene '{job.scene}': its data cannot be sent ({e})") from None
        self.told: queue.Queue = queue.Queue(AHEAD)
        self.over, self.gone = threading.Event(), threading.Event()      # nobody waits for more frames; the page has closed

    def open(self, key: str) -> bool:
        """Whether it is the first one that comes with the key of the address."""
        with self.lock:
            first = not self.opened and secrets.compare_digest(key.encode(), self.key.encode())
            self.opened = self.opened or first
            return first

    def handle_error(self, request, client_address) -> None:
        """(Chrome closes its connections when it is done: not an error)"""

    def tell(self, what: str, data: bytes) -> bool:
        while not self.over.is_set():
            try:
                self.told.put((what, data), timeout=0.2)
                return True
            except queue.Full:
                continue
        return False


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 60                                              # seconds a connection may say nothing
    server: _Server

    def log_message(self, *args) -> None:
        pass

    def _known(self) -> bool:
        """Whether it carries the secret of the session."""
        try:
            kept = SimpleCookie(self.headers.get("Cookie", "")).get("sve")
        except CookieError:
            kept = None
        return kept is not None and secrets.compare_digest(kept.value.encode(), self.server.secret.encode())

    def _answer(self, body: bytes = b"", kind: str = "text/plain", status: int = 200, cookie: bool = False) -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if cookie:
            self.send_header("Set-Cookie", f"sve={self.server.secret}; HttpOnly; SameSite=Strict; Path=/")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        if path == "/":
            first = self.server.open(parse_qs(urlsplit(self.path).query).get("key", [""])[0])
            return self._answer(SHELL, "text/html", cookie=True) if first else self._answer(status=403)
        if not self._known():
            return self._answer(status=403)
        if path == "/page.js":
            return self._answer(page(), "text/javascript")
        if path == "/job":
            return self._answer(self.server.job, "application/json")
        if path == "/here":
            return self._stay()
        number = path.removeprefix("/font/")
        if path != number and number.isdigit() and int(number) < len(self.server.fonts):
            return self._answer(Path(self.server.fonts[int(number)]).read_bytes(), "font/ttf")
        return self._answer(status=404)

    def _stay(self) -> None:
        """Waits with the page, without an answer. Chrome closes the connection the moment the page dies, though Chrome goes on."""
        self.close_connection = True
        while not self.server.over.is_set():
            try:
                if select.select([self.connection], [], [], 0.2)[0] and not self.connection.recv(1024):
                    break
            except OSError:
                break
        self.server.gone.set()

    def do_POST(self) -> None:
        length, path = self.headers.get("Content-Length", ""), self.path.removeprefix("/")
        limit = self.server.size if path == "frame" else 100_000
        if not self._known() or path not in ("frame", "done", "failed") or not length.isdigit() or int(length) > limit:
            self.close_connection = True                      # (what it carries is not read)
            return self._answer(status=403)
        body = self.rfile.read(int(length))
        if len(body) < int(length):                           # Chrome closed in the middle
            self.close_connection = True
            return
        taken = self.server.tell(path, body)
        self._answer(status=200 if taken else 410)


def ready() -> str | None:
    """None when these scenes can be drawn here; otherwise the reason."""
    return None if chrome.find_chrome() else chrome.MISSING


_OWN = os.getpid()
_drawing: weakref.WeakSet = weakref.WeakSet()         # the ones that have not been closed


@atexit.register
def _close_all() -> None:
    """The ones left halfway when the program ends (an error, a picture taken from a film): any later the thread that serves
    the page is stopped, and closing them would wait for it forever."""
    for frames in list(_drawing) if os.getpid() == _OWN else ():             # (not in a copy of the process: they are of the first one)
        try:
            frames.close()
        except ValueError:                             # (another thread is waiting for its next frame: its keeper closes that Chrome)
            pass


def draw(job: Job) -> Iterator[bytes]:
    """The frames of a job as raw RGB (rgb24; RGBA without a background), in the order they were asked for."""
    frames = _draw(job)
    _drawing.add(frames)
    return frames


class _Mute(UserError):
    """Chrome is open and says nothing."""


class _Gone(UserError):
    """Chrome is open and its page is not."""


def _draw(job: Job) -> Iterator[bytes]:
    """A Chrome that opens and never gives its first frame, or whose page dies (both happen on a busy computer), is closed, and another
    one is opened, once, for the frames that are left."""
    given = 0
    for again in (False, True):
        with closing(_session(replace(job, frames=job.frames[given:]))) as frames:
            try:
                for frame in frames:
                    given += 1
                    yield frame
                return
            except (_Mute, _Gone) as e:
                if again or given and isinstance(e, _Mute):
                    raise
        log(f"Warning: Chrome gave {given} of {len(job.frames)} frames of the scene '{job.scene}' and stopped; opening it again")


def _session(job: Job) -> Iterator[bytes]:
    program = chrome.find_chrome()
    if program is None:
        raise UserError(chrome.MISSING)
    server = _Server(job)
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True).start()
    profile, browser, given = None, None, 0
    try:
        profile = Path(tempfile.mkdtemp(prefix="sve_chrome_"))
        browser = chrome.open_page(program, f"http://127.0.0.1:{server.server_address[1]}/?key={server.key}", profile)
        while True:
            what, data = _next(server, browser, START if given == 0 else NEXT, job)
            if what == "done":
                break
            if what == "failed":
                raise UserError(f"Scene '{job.scene}' could not be drawn: {data.decode('utf-8', 'replace')}")
            if len(data) != server.size:
                raise UserError(f"Scene '{job.scene}': a frame came incomplete ({len(data)} of {server.size} bytes)")
            given += 1
            yield data if job.background is None else np.frombuffer(data, np.uint8).reshape(-1, 4)[:, :3].tobytes()
        if given != len(job.frames):
            raise UserError(f"Scene '{job.scene}': {given} frames came of {len(job.frames)}")
    finally:
        server.over.set()
        _close(browser)
        server.shutdown()
        server.server_close()
        if browser is None and profile is not None:            # (otherwise its keeper deletes it)
            profile.rmdir()


def _next(server: _Server, browser, patience: float, job: Job) -> tuple[str, bytes]:
    until = time.monotonic() + patience
    while True:
        try:
            return server.told.get(timeout=0.25)
        except queue.Empty:
            if browser.poll() is not None and server.told.empty():
                raise UserError(f"Scene '{job.scene}': Chrome closed before it was done (code {browser.returncode})") from None
            if server.gone.is_set() and server.told.empty():
                raise _Gone(f"Scene '{job.scene}': its page closed before it was done (is the computer short of memory?)") from None
            if time.monotonic() > until:
                raise _Mute(f"Scene '{job.scene}': Chrome gave no frame in {patience:.0f} s") from None


def _close(browser) -> None:
    if browser is None:
        return
    browser.stdin.close()
    try:
        browser.wait(20)
    except Exception:            # noqa: BLE001  (it does not listen)
        browser.kill()
        browser.wait(5)
