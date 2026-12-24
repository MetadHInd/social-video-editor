"""Where a Chrome (or a Chromium, or an Edge) is, and how it is opened without a window."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

NAMES = ("google-chrome-stable", "google-chrome", "chromium", "chromium-browser", "chrome", "microsoft-edge-stable", "microsoft-edge", "msedge")
MAC = ("Google Chrome.app/Contents/MacOS/Google Chrome", "Chromium.app/Contents/MacOS/Chromium", "Microsoft Edge.app/Contents/MacOS/Microsoft Edge")
WINDOWS = (r"Google\Chrome\Application\chrome.exe", r"Chromium\Application\chrome.exe", r"Microsoft\Edge\Application\msedge.exe")
MISSING = "Chrome was not found: install Google Chrome, Chromium or Microsoft Edge, or say where it is in $SVE_CHROME"
# nothing of the person's browser is touched (a profile of its own), colors are plain sRGB
SWITCHES = ("--headless=new", "--no-first-run", "--no-default-browser-check", "--disable-background-networking", "--disable-component-update",
            "--disable-sync", "--disable-extensions", "--disable-default-apps", "--mute-audio", "--hide-scrollbars", "--force-color-profile=srgb",
            "--force-device-scale-factor=1", "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
            "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1")        # it can reach nothing but the engine

KEEPER = str(Path(__file__).with_name("keeper.py"))


def find_chrome(environ=None, platform: str | None = None) -> str | None:
    env, plat = os.environ if environ is None else environ, platform or sys.platform
    if env.get("SVE_CHROME"):
        said = Path(env["SVE_CHROME"]).expanduser()
        return str(said) if said.is_file() else shutil.which(env["SVE_CHROME"])
    if plat == "darwin":
        places = [Path(base) / app for app in MAC for base in ("/Applications", Path.home() / "Applications")]
    elif plat == "win32":
        places = [Path(env[base]) / app for app in WINDOWS for base in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA") if env.get(base)]
    else:
        places = []
    return next((str(p) for p in places if p.is_file()), None) or next((p for p in map(shutil.which, NAMES) if p), None)


def open_page(chrome: str, url: str, profile: Path) -> subprocess.Popen:
    """Chrome without a window on a page, with a profile of its own (an empty folder). It closes, and the folder goes, when the
    standard input of this process is closed, even because the engine was killed (keeper.py)."""
    root = getattr(os, "geteuid", lambda: 1)() == 0                    # Chrome refuses to start as root (a container) with its sandbox
    return subprocess.Popen([sys.executable, "-I", "-S", KEEPER, str(profile), chrome, *SWITCHES,
                             *(["--no-sandbox", "--disable-dev-shm-usage"] if root else []), f"--user-data-dir={profile}", url],
                            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
