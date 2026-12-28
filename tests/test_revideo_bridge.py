"""The scenes drawn in Chrome: the bridge (adapters/revideo) and the page that goes with the engine."""
from __future__ import annotations

import http.client
import io
import os
import re
import shutil
import signal
import subprocess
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
    assert opened[0].poll() is not None and not made.exists()


class Mute:
    """A browser that never opens the page."""
    returncode, stdin = None, io.BytesIO()

    def poll(self):
        return self.returncode

    def wait(self, _):
        return self.returncode


@requires_chrome
def test_a_chrome_that_never_starts_is_opened_again_once(monkeypatch, capsys):
    real, opened, patience = chrome.open_page, [], iter((0.3, 60.0))

    def open_page(*a):
        opened.append(Mute() if not opened else real(*a))
        monkeypatch.setattr(bridge, "START", next(patience))
        return opened[-1]
    whole = list(bridge.draw(job()))
    monkeypatch.setattr(chrome, "open_page", open_page)
    assert list(bridge.draw(job())) == whole and len(opened) == 2
    assert "opening it again" in "".join(capsys.readouterr())


def test_a_chrome_that_stops_halfway_is_not_opened_again(monkeypatch):
    opened = []

    def session(_):
        opened.append(1)
        yield b"frame"
        raise bridge._Mute("gave no frame")
    monkeypatch.setattr(bridge, "_session", session)
    frames = bridge.draw(job())
    assert next(frames) == b"frame"
    with pytest.raises(UserError, match="gave no frame"):
        next(frames)
    assert opened == [1]


def renderers(keeper: int) -> list[int]:
    """The processes that draw pages in the Chrome a keeper opened."""
    rows = [line.split(None, 3) for line in subprocess.run(["ps", "-axo", "pid=,ppid=,pgid=,command="], capture_output=True, text=True).stdout.splitlines()]
    group = next(pid for pid, parent, _, _ in rows if int(parent) == keeper)
    return [int(pid) for pid, _, own, command in rows if own == group and "--type=renderer" in command]


@requires_chrome
@pytest.mark.skipif(sys.platform == "win32", reason="it looks for the processes with ps")
def test_a_page_that_dies_is_known_at_once_and_goes_on_where_it_was(monkeypatch, capsys):
    opened, real, asked = [], chrome.open_page, job(frames=range(60))
    whole = list(bridge.draw(asked))
    monkeypatch.setattr(chrome, "open_page", lambda *a: opened.append(real(*a)) or opened[-1])
    frames = bridge.draw(asked)
    got = [next(frames)]
    for pid in renderers(opened[0].pid):
        os.kill(pid, signal.SIGKILL)
    start = time.monotonic()
    got += frames
    assert got == whole and len(opened) == 2 and time.monotonic() - start < 15
    assert "opening it again" in "".join(capsys.readouterr())


def test_a_page_that_dies_twice_is_told(monkeypatch):
    asked = []

    def session(what):
        asked.append(list(what.frames))
        yield b"frame"
        raise bridge._Gone("its page closed")
    monkeypatch.setattr(bridge, "_session", session)
    with pytest.raises(UserError, match="page closed"):
        list(bridge.draw(job(frames=range(5))))
    assert asked == [[0, 1, 2, 3, 4], [1, 2, 3, 4]]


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


@pytest.mark.parametrize("bad", [{"frames": [3, 1]}, {"frames": [-1, 0]}, {"frames": [0.5]}, {"width": 0}, {"fps": 0}, {"fps": 29.97},
                                 {"fonts": {"Gone": "/no/font.ttf"}}])
def test_a_job_that_cannot_be_drawn_is_told_before_opening_chrome(bad):
    with pytest.raises(UserError, match="Scene 'code'"):
        job(**bad)


@pytest.mark.parametrize("data", [{"x": float("nan")}, {"x": {1, 2}}])
def test_data_that_cannot_be_sent_is_told(monkeypatch, data):
    monkeypatch.setattr(chrome, "find_chrome", lambda: "chrome")
    with pytest.raises(UserError, match="its data cannot be sent"):
        list(bridge.draw(job(data=data)))


@requires_chrome
def test_a_font_is_used_whatever_its_name_and_a_broken_one_is_told(tmp_path):
    from social_video_editor.adapters.system.fonts import find_font_file
    file, broken = find_font_file("")[0], tmp_path / "broken.ttf"
    broken.write_bytes(b"not a font")
    plain = list(bridge.draw(job(frames=[0])))
    drawn = [list(bridge.draw(job(frames=[0], fonts={name: file}, data={**STEPS, "font": name}))) for name in ("Plain", "Exo 2", "1x", "a'b, c")]
    assert drawn[0] != plain and all(d == drawn[0] for d in drawn)
    with pytest.raises(UserError, match="the font 'Bad' cannot be read"):
        list(bridge.draw(job(fonts={"Bad": broken})))


def chromes(profile) -> int:
    """How many processes there are with that profile."""
    return sum(str(profile) in line for line in subprocess.run(["ps", "-axww", "-o", "command"], capture_output=True, text=True).stdout.splitlines())


def gone(profile) -> bool:
    for _ in range(100):
        if not chromes(profile) and not profile.exists():
            return True
        time.sleep(0.1)
    return False


@requires_chrome
@pytest.mark.skipif(sys.platform == "win32" or not shutil.which("ps"), reason="needs ps")
def test_chrome_closes_when_the_engine_is_killed(tmp_path):
    profile = tmp_path / "profile"
    code = ("import os, time\nfrom social_video_editor.adapters.revideo import bridge\n"
            f"bridge.tempfile.mkdtemp = lambda prefix: os.mkdir({str(profile)!r}) or {str(profile)!r}\n"
            "f = bridge.draw(bridge.Job('code', 320, 180, 30, range(5000), data={'steps': ['a', 'b']}))\nnext(f); print('go', flush=True); time.sleep(60)")
    engine = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
    assert engine.stdout.readline().strip() == "go" and chromes(profile) > 1
    engine.kill()
    engine.wait()
    assert gone(profile)


def test_the_folder_goes_even_if_something_still_writes_there(tmp_path):
    folder = tmp_path / "profile"
    folder.mkdir()
    writer = ("import pathlib, sys, time\nend = time.monotonic() + 1.5\nwhile time.monotonic() < end:\n"
              "    d = pathlib.Path(sys.argv[1]); d.mkdir(exist_ok=True); (d / str(time.monotonic_ns())).touch()")
    program = f"import subprocess, sys; subprocess.Popen([sys.executable, '-c', {writer!r}, {str(folder)!r}])"      # it ends, its helper goes on
    keeper = subprocess.Popen([sys.executable, "-I", "-S", chrome.KEEPER, str(folder), sys.executable, "-c", program], stdin=subprocess.PIPE)
    keeper.wait(15)
    keeper.stdin.close()
    time.sleep(0.3 if sys.platform != "win32" else 2)
    assert sys.platform == "win32" or not folder.exists()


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
        for path in ("/", "/job", "/page.js", "/font/0", "/?key=bad", f"/job?key={server.key}"):
            assert ask("GET", path) == (403, b"")
        assert ask("POST", "/frame", body=b"x")[0] == 403 and ask("GET", "/job", "sve=bad")[0] == 403
        assert ask("GET", "/job", f"sve={server.key}")[0] == 403           # the address, which others can see, is not the secret…
        assert ask("GET", f"/?key={server.key}")[1] == bridge.SHELL
        assert ask("GET", f"/?key={server.key}")[0] == 403                 # …and works once
        mine = f"sve={server.secret}"
        assert b'"scene": "code"' in ask("GET", "/job", mine)[1]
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
def test_chrome_reaches_nothing_but_the_engine(monkeypatch, tmp_path):
    log = tmp_path / "net.json"
    monkeypatch.setattr(chrome, "SWITCHES", (*chrome.SWITCHES, f"--log-net-log={log}"))
    assert sum(1 for _ in bridge.draw(job(frames=range(60)))) == 60
    reached = set(re.findall(r'"address":"([^"]+)"', log.read_text(errors="replace"))) | set(
        re.findall(r'"remote_address":"([^"]+)"', log.read_text(errors="replace")))
    probe = {"[2001:4860:4860::8888]:443"}                # how Chrome learns whether there is IPv6: a socket that sends nothing
    assert reached - probe and all(a.startswith("127.0.0.1:") for a in reached - probe)


@requires_chrome
def test_several_at_once_give_the_same():
    one, got = list(bridge.draw(job())), []
    threads = [threading.Thread(target=lambda: got.append(list(bridge.draw(job())))) for _ in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert got == [one] * 3


@requires_chrome
def test_it_is_fast_enough():
    start, big = time.monotonic(), job(width=1080, height=1920, frames=range(60))
    assert sum(1 for _ in bridge.draw(big)) == 60 and time.monotonic() - start < 30


@requires_chrome
@pytest.mark.parametrize("ending", ["", "raise SystemError('an error')"])
def test_a_program_that_ends_with_a_scene_halfway_ends(ending):
    code = ("from social_video_editor.adapters.revideo import bridge\n"
            "f = bridge.draw(bridge.Job('code', 320, 180, 30, range(5000), data={'steps': ['a', 'b']}))\nnext(f)\n" + ending)
    assert subprocess.run([sys.executable, "-c", code], capture_output=True, timeout=30).returncode == bool(ending)
