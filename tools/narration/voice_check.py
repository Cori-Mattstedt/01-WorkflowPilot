"""Voice-consistency check against the LaunchPad portfolio narrator (optional, read-only).

1. Re-synthesises a reference line with this project's voice.json and compares it sample-by-sample
   with a reference clip rendered for LaunchPad (WP_VOICE_REFERENCE_WAV, text in WP_VOICE_REFERENCE_TEXT).
2. Compares median pitch and speaking rate of this project's finished soundtrack with another
   finished video (WP_VOICE_REFERENCE_VIDEO, e.g. LaunchPad's docs/media/demo-narrated.mp4).
Reference files are only read. Results: artifacts/narration-kokoro/voice-check.json
"""
import json
import os

import av
import numpy as np
import soundfile as sf

from common import MEDIA, VOICE, WORK, check_assets, kokoro


def audio_of(path, rate=16000):
    res = av.AudioResampler(format="flt", layout="mono", rate=rate)
    out = []
    with av.open(str(path)) as c:
        for f in c.decode(audio=0):
            out += [r.to_ndarray().reshape(-1) for r in res.resample(f)]
    return np.concatenate(out)


def pitch_profile(x, rate=16000):
    """Median F0 (Hz) of voiced 40 ms frames by normalised autocorrelation, and voiced fraction."""
    frame, hop, f0s, voiced = int(0.04 * rate), int(0.01 * rate), [], 0
    lo, hi = int(rate / 400), int(rate / 70)
    total = 0
    for i in range(0, len(x) - frame, hop):
        w = x[i:i + frame]
        if np.sqrt(np.mean(w ** 2)) < 0.02:
            continue
        total += 1
        w = w - w.mean()
        ac = np.correlate(w, w, "full")[frame - 1:]
        if ac[0] <= 0:
            continue
        ac /= ac[0]
        lag = lo + int(np.argmax(ac[lo:hi]))
        if ac[lag] > 0.5:
            f0s.append(rate / lag); voiced += 1
    return dict(median_f0_hz=round(float(np.median(f0s)), 1), p10_f0_hz=round(float(np.percentile(f0s, 10)), 1),
                p90_f0_hz=round(float(np.percentile(f0s, 90)), 1), voiced_frames=voiced)


def main() -> None:
    report = dict(voice=VOICE["voice"], speed=VOICE["speed"], model_sha256=VOICE["model"]["sha256"],
                  voices_sha256=VOICE["voices"]["sha256"])
    check_assets()
    ref_wav, ref_text = os.environ.get("WP_VOICE_REFERENCE_WAV"), os.environ.get("WP_VOICE_REFERENCE_TEXT")
    if ref_wav and ref_text:
        tts = kokoro()
        ph = tts.tokenizer.phonemize(ref_text, VOICE["language"])
        a, rate = tts.create(ph, voice=VOICE["voice"], speed=VOICE["speed"], lang=VOICE["language"], is_phonemes=True)
        pad = VOICE["padding_seconds"]
        a = np.concatenate([np.zeros(int(rate * pad["before"]), np.float32), a, np.zeros(int(rate * pad["after"]), np.float32)])
        ref, rref = sf.read(ref_wav, dtype="float32")
        n = min(len(a), len(ref))
        report["reference_clip"] = dict(text=ref_text, same_length=len(a) == len(ref), same_rate=rate == rref,
                                        correlation=round(float(np.corrcoef(a[:n], ref[:n])[0, 1]), 6),
                                        max_abs_difference=float(np.max(np.abs(a[:n] - ref[:n]))))
    ours = audio_of(MEDIA / "demo-narrated.mp4")
    report["this_video"] = pitch_profile(ours)
    tl = json.loads((WORK / "timeline.json").read_text(encoding="utf-8"))
    speech = sum(s["speech_end"] - s["speech_start"] for s in tl["segments"])
    words = sum(len(s["text"].split()) for s in tl["segments"])
    report["this_video"]["words_per_minute_while_speaking"] = round(words / speech * 60, 1)
    ref_video = os.environ.get("WP_VOICE_REFERENCE_VIDEO")
    if ref_video:
        report["reference_video"] = pitch_profile(audio_of(ref_video))
        report["median_f0_difference_hz"] = round(report["this_video"]["median_f0_hz"] - report["reference_video"]["median_f0_hz"], 1)
    (WORK / "voice-check.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
