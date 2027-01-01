"""Photos ready for montage shots: an upright sRGB copy, a small one for 3D scenes, and the subject cut out.

Everything is kept in <cache>/montage/ by file (path, size, date): a photo is prepared once."""
from __future__ import annotations

import hashlib
from pathlib import Path

from ..domain.montage import MONTAGE_VERSION, STYLE_VERSIONS
from ..domain.subjects import MIN_SCORE, SUBJECT_VERSION, focus_of, grade
from ..log import log
from .services import Services

SIDE, SMALL_SIDE = 3000, 1280
_told: set[str] = set()


def photo_record(svc: Services, work: Path, photo: Path) -> dict:
    """{"source", "path", "small", "w", "h", "mask" (path or None), "score", "focus"} of a photo."""
    fp = svc.probe.fingerprint(photo)
    key = hashlib.sha1(f"{fp['path']}|{fp['size']}|{fp['mtime_ns']}".encode()).hexdigest()[:14]
    note = work / f"{key}.json"
    seen = svc.projects.read_json(note) if svc.projects.exists(note) else None
    if isinstance(seen, dict) and seen.get("v") == SUBJECT_VERSION and svc.projects.exists(Path(seen["path"])):
        return seen
    path, small, mask = work / f"{key}.jpg", work / f"{key}_small.jpg", work / f"{key}_mask.png"
    w, h = svc.montages.working_photo(photo, path, SIDE)
    svc.montages.working_photo(path, small, SMALL_SIDE)
    report: dict = {"grade": {"score": 0.0, "box": None}, "salient": None}
    problem = svc.subjects.problem() if svc.subjects else "no subject finder"
    if problem is None:
        found = svc.subjects.find(path)
        report["salient"] = found["salient"]
        if found["mask"] is not None:
            report["grade"] = grade(found["mask"], found["largest_piece"])
            svc.montages.save_mask(found["mask"], mask)
    elif problem not in _told:
        _told.add(problem)
        log(f"Montage: {problem}; the photos are shown whole")
    score = report["grade"]["score"]
    record = {"v": SUBJECT_VERSION, "source": str(photo), "path": str(path), "small": str(small), "w": w, "h": h,
              "mask": str(mask) if score > 0 else None, "score": score, "box": report["grade"]["box"],
              "focus": [round(float(x), 4) for x in focus_of(report)]}
    svc.projects.write_json(note, record)
    return record


def good_subject(record: dict) -> bool:
    return bool(record.get("mask")) and record["score"] >= MIN_SCORE


def montage_signature(settings: dict, photos: list[dict], subject: dict | None, beats: list[list]) -> dict:
    """What changes the picture of a montage (the key of its cached segment)."""
    return {"settings": settings, "photos": [[p["path"], p["focus"], p["score"]] for p in photos],
            "subject": subject and [subject["path"], subject["score"]], "beats": beats, "v": [MONTAGE_VERSION, SUBJECT_VERSION, *([STYLE_VERSIONS[settings["style"]]] if settings["style"] in STYLE_VERSIONS else [])]}
