"""Internal: python -m social_video_editor.adapters.whisper.worker <audio> <config.json> <out.json>

<audio> is any audio or video file FFmpeg reads (a 16 kHz WAV, a voice note, a 48 kHz recording, a video):
it is decoded to 16 kHz mono by FFmpeg through a pipe (decode.py)."""
import json
import sys

from .decode import load_audio


def vad_parameters(t: dict) -> dict | None:
    """The voice detector's options for transcription.vad_pad_ms (None: its defaults)."""
    pad = t.get("vad_pad_ms")
    return None if pad is None else {"speech_pad_ms": int(pad)}


def main() -> None:
    src, cfg_p, out_p = sys.argv[1:4]
    with open(cfg_p, encoding="utf-8") as f:
        t = json.load(f)
    try:
        audio = load_audio(src)          # 16 kHz mono float32, decoded by FFmpeg (never PyAV's reader)
    except RuntimeError as e:
        sys.exit(str(e))
    if not audio.size:
        with open(out_p, "w", encoding="utf-8") as f:
            json.dump([], f)
        return
    from faster_whisper import WhisperModel

    model = WhisperModel(t.get("model", "small"), device="cpu", compute_type="int8")
    segments, _ = model.transcribe(
        audio, language=t.get("language", "es"), word_timestamps=True, vad_filter=t.get("vad", True),      # a song is not speech: its filter hears nothing
        vad_parameters=vad_parameters(t), initial_prompt=t.get("context") or None, beam_size=5,
    )
    words = []
    for s in segments:
        for w in s.words or []:
            text = w.word.strip()
            if text and w.probability >= float(t.get("min_probability", 0.35)):
                words.append({"word": text, "start": round(w.start, 3), "end": round(w.end, 3),
                              "prob": round(w.probability, 2)})
    with open(out_p, "w", encoding="utf-8") as f:
        json.dump(words, f, ensure_ascii=False)


if __name__ == "__main__":
    main()
