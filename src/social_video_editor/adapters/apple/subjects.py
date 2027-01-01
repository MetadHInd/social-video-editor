"""SubjectFinder with Apple's Vision (macOS 14+, pyobjc): the subject of a photo without its background.

Everything runs on this Mac. VNGenerateForegroundInstanceMaskRequest gives the mask of what stands in front
(people, statues, buildings, animals…), VNGenerateAttentionBasedSaliencyImageRequest where the eye goes: the
crop of a wide photo in a vertical video follows it. Vision is imported on first use.
"""
from __future__ import annotations

import sys
import threading
from pathlib import Path

import numpy as np

HINT = 'pip install "social-video-editor[apple]" (macOS 14 or newer)'

_LOADING = threading.Lock()


def _quartz():
    """Quartz with the functions used here already looked up: pyobjc finds each one on first use, and two threads
    that ask for the same one at once break it (KeyError)."""
    import Quartz

    with _LOADING:
        for name in ("LockBaseAddress", "UnlockBaseAddress", "GetWidth", "GetHeight", "GetBytesPerRow", "GetBaseAddress"):
            getattr(Quartz, f"CVPixelBuffer{name}")
    return Quartz


class AppleSubjectFinder:
    def problem(self) -> str | None:
        if sys.platform != "darwin":
            return "cut-out subjects need macOS (Apple Vision)"
        try:
            import Vision
        except ImportError:
            return f"cut-out subjects need Apple's Vision for Python: {HINT}"
        if not hasattr(Vision, "VNGenerateForegroundInstanceMaskRequest"):
            return "cut-out subjects need macOS 14 or newer"
        return None

    def find(self, photo: Path) -> dict:
        """{"mask": float32 H×W 0–1 or None, "largest_piece": 0–1, "salient": [x0, y0, x1, y1] or None}
        of an upright RGB photo."""
        import objc
        import Vision
        from Foundation import NSURL

        with objc.autorelease_pool():
            handler = Vision.VNImageRequestHandler.alloc().initWithURL_options_(NSURL.fileURLWithPath_(str(photo)), None)
            front = Vision.VNGenerateForegroundInstanceMaskRequest.alloc().init()
            eye = Vision.VNGenerateAttentionBasedSaliencyImageRequest.alloc().init()
            ok, error = handler.performRequests_error_([front, eye], None)
            if not ok:
                raise RuntimeError(f"Vision could not read {Path(photo).name}: {error}")
            mask = None
            if front.results():
                seen = front.results()[0]
                buffer, error = seen.generateScaledMaskForImageForInstances_fromRequestHandler_error_(
                    seen.allInstances(), handler, None)
                mask = _array(buffer) if buffer is not None else None
            salient = _salient_box(eye.results()[0]) if eye.results() else None
        return {"mask": mask, "largest_piece": _largest_piece(mask) if mask is not None else 0.0, "salient": salient}


def _array(buffer) -> np.ndarray:
    """A one-channel float32 pixel buffer as an array of its own."""
    Quartz = _quartz()
    Quartz.CVPixelBufferLockBaseAddress(buffer, 1)
    try:
        w, h = Quartz.CVPixelBufferGetWidth(buffer), Quartz.CVPixelBufferGetHeight(buffer)
        row = Quartz.CVPixelBufferGetBytesPerRow(buffer)
        raw = Quartz.CVPixelBufferGetBaseAddress(buffer).as_buffer(row * h)
        return np.frombuffer(raw, np.float32).reshape(h, row // 4)[:, :w].copy()
    finally:
        Quartz.CVPixelBufferUnlockBaseAddress(buffer, 1)


def _salient_box(seen) -> list[float] | None:
    """The union of the salient areas (Vision's origin is the bottom-left corner)."""
    boxes = [o.boundingBox() for o in seen.salientObjects() or []]
    if not boxes:
        return None
    x0, y0 = min(b.origin.x for b in boxes), min(b.origin.y for b in boxes)
    x1 = max(b.origin.x + b.size.width for b in boxes)
    y1 = max(b.origin.y + b.size.height for b in boxes)
    return [round(float(v), 4) for v in (x0, 1 - y1, x1, 1 - y0)]


def _largest_piece(mask: np.ndarray) -> float:
    import cv2

    _, _, stats, _ = cv2.connectedComponentsWithStats((mask > 0.5).astype(np.uint8), connectivity=8)
    sizes = stats[1:, cv2.CC_STAT_AREA]
    return float(sizes.max() / sizes.sum()) if len(sizes) else 0.0
