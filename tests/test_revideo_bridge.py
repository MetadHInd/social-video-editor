"""The scenes drawn in Chrome: the bridge (adapters/revideo) and the page that goes with the engine."""
from __future__ import annotations

import http.client
import sys
import threading
import time

import numpy as np
import pytest

from social_video_editor.adapters.revideo import bridge, chrome
from social_video_editor.domain.models import UserError

W, H = 320, 180
STEPS = {"steps": ["a = 1\nb = 2", "b = 2\nprint(b)"], "hold": 0.2, "change": 0.4, "size": 24}
requires_chrome = pytest.mark.skipif(bridge.ready() is not None, reason="Chrome is not installed")


def job(**change) -> bridge.Job:
    return bridge.Job(**{"scene": "code", "width": W, "height": H, "fps": 30, "frames": range(24), "data": STEPS, "background": "#204060", **change})


@requires_chrome
def test_a_scene_is_drawn_twice_the_same_and_moves():
    first, second = list(bridge.draw(job())), list(bridge.draw(job()))
    assert first == second and len(first) == 24 and {len(f) for f in first} == {W * H * 3}
    assert len(set(first)) > 6                                         # it changes from one code into the other…
    assert tuple(np.frombuffer(first[0], np.uint8)[:3]) == (0x20, 0x40, 0x60)       # …over the exact color asked for


@requires_chrome
def test_only_the_frames_asked_for_and_the_last_one_stays():
    every = list(bridge.draw(job()))
    assert list(bridge.draw(job(frames=[0, 12, 23, 90, 200]))) == [every[0], every[12], every[23], every[23], every[23]]


@requires_chrome
def test_a_scene_that_does_not_exist_says_so():
    with pytest.raises(UserError, match="there is no scene 'nope'"):
        list(bridge.draw(job(scene="nope")))


@requires_chrome
def test_nothing_is_left_when_it_is_dropped_halfway(monkeypatch, tmp_path):
    opened, made = [], tmp_path / "profile"
    real = chrome.open_page
    monkeypatch.setattr(bridge.tempfile, "mkdtemp", lambda prefix: made.mkdir() or str(made))
    monkeypatch.setattr(chrome, "open_page", lambda *a: opened.append(real(*a)) or opened[0])
    frames = bridge.draw(job(frames=range(500)))
    next(frames)
    frames.close()
    assert opened[0].poll() is not None and (sys.platform == "win32" or not made.exists())


class Mute:
    """A browser that never opens the page."""
    returncode = None

    def poll(self):
        return self.returncode

    def terminate(self):
        self.returncode = -15

    def wait(self, _):
        return self.returncode


def test_a_chrome_that_says_nothing_or_dies_does_not_hang_the_render(monkeypatch):
    monkeypatch.setattr(chrome, "find_chrome", lambda: "chrome")
    monkeypatch.setattr(bridge, "START", 0.3)
    monkeypatch.setattr(chrome, "open_page", lambda *a: Mute())
    with pytest.raises(UserError, match="gave no frame"):
        list(bridge.draw(job()))
    dead = Mute()
    dead.returncode = 1
    monkeypatch.setattr(chrome, "open_page", lambda *a: dead)
    with pytest.raises(UserError, match="closed before"):
        list(bridge.draw(job()))


def test_without_chrome_it_is_told(monkeypatch):
    monkeypatch.setattr(chrome, "find_chrome", lambda: None)
    assert "Chrome was not found" in bridge.ready()
    with pytest.raises(UserError, match="Chrome was not found"):
        list(bridge.draw(job()))


def test_nobody_else_can_ask_or_send(tmp_path):
    font = tmp_path / "f.ttf"
    font.write_bytes(b"font")
    server = bridge._Server(job(fonts={"F": font}))
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def ask(method, path, cookie="", body=None):
        link = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        link.request(method, path, body, {"Cookie": cookie} if cookie else {})
        answer = link.getresponse()
        return answer.status, answer.read()
    try:
        assert server.server_address[0] == "127.0.0.1"
        for path in ("/", "/job", "/page.js", "/font/0", "/?key=bad", "/job?key="):
            assert ask("GET", path) == (403, b"")
        assert ask("POST", "/frame", body=b"x")[0] == 403 and ask("GET", "/job", "sve=bad")[0] == 403
        mine = f"sve={server.key}"
        assert ask("GET", f"/?key={server.key}")[1] == bridge.SHELL and b'"scene": "code"' in ask("GET", "/job", mine)[1]
        assert ask("GET", "/font/0", mine) == (200, b"font")
        assert [ask("GET", p, mine)[0] for p in ("/font/1", "/font/../job", "/etc/passwd")] == [404, 404, 404]
        assert ask("POST", "/frame", mine, b"x" * 10)[0] == 200 and server.told.get(timeout=2) == ("frame", b"x" * 10)
        assert ask("POST", "/other", mine, b"x")[0] == 403 and server.told.empty()
    finally:
        server.over.set()
        server.shutdown()
        server.server_close()


def test_the_doctor_says_whether_there_is_a_chrome(monkeypatch):
    from social_video_editor.adapters.system.doctor import browser_check
    monkeypatch.setattr(chrome, "find_chrome", lambda: "/opt/chrome")
    assert browser_check()[0] == "ok" and "/opt/chrome" in browser_check()[2]
    monkeypatch.setattr(chrome, "find_chrome", lambda: None)
    assert browser_check()[0] == "optional" and "SVE_CHROME" in browser_check()[2]


def test_a_chrome_is_found_where_it_is(monkeypatch, tmp_path):
    mine = tmp_path / "my chrome"
    mine.write_text("")
    assert chrome.find_chrome({"SVE_CHROME": str(mine)}) == str(mine)
    monkeypatch.setattr(chrome.shutil, "which", lambda name: "/usr/bin/chromium" if name == "chromium" else None)
    assert chrome.find_chrome({}, "linux") == "/usr/bin/chromium" and chrome.find_chrome({"SVE_CHROME": str(tmp_path / "no")}) is None


def test_the_page_goes_with_the_engine_and_calls_nobody():
    text = bridge.page().decode("ascii")
    assert text.startswith("/* social-video-editor") and "/frame" in text
    assert not [word for word in ("posthog", "telemetry", "revideo-ffmpeg", "googleapis") if word in text]


@requires_chrome
def test_it_is_fast_enough():
    start, big = time.monotonic(), job(width=1080, height=1920, frames=range(60))
    assert sum(1 for _ in bridge.draw(big)) == 60 and time.monotonic() - start < 30
