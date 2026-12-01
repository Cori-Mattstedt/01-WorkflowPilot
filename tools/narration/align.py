"""Step 2: word timings for every clip via local faster-whisper, plus an intelligibility check.

Recognised words are only used for *timing*; caption text always comes from script.json.
Every canonical word must be matched to a recognised word (known technical homophones are
listed in ALIASES), otherwise the step fails -- that is the pronunciation check.
"""
import difflib
import json

import numpy as np
import soundfile as sf

from common import WORK, norm, whisper

PROMPT = "WorkflowPilot. Ollama. Qwen 2.5. CRM. HTTP 503. AI. idempotency. schema. pre-fill. audit log."
# Number words the recogniser writes as digits (canonical text spells them out).
NUMBERS = {"18": "eighteen"}


def resample16k(audio, rate):
    n = int(round(len(audio) * 16000 / rate))
    return np.interp(np.linspace(0, len(audio) - 1, n), np.arange(len(audio)), audio).astype(np.float32)


def char_align(tokens, words):
    """Map each canonical token to recognised-word timings via character-level alignment.

    Robust to the recogniser splitting ("pre -fill") or merging ("iRestore") words.
    Returns per-token (start, end, char_coverage)."""
    canon = [norm(t) for t in tokens]
    rec = [NUMBERS.get(norm(w["word"]), norm(w["word"])) for w in words]
    a = "".join(canon); b = "".join(rec)
    owner_a = [i for i, t in enumerate(canon) for _ in t]
    owner_b = [i for i, t in enumerate(rec) for _ in t]
    hits = {}
    for blk in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_matching_blocks():
        for k in range(blk.size):
            hits.setdefault(owner_a[blk.a + k], []).append(owner_b[blk.b + k])
    out = []
    for i, t in enumerate(canon):
        ws = hits.get(i, [])
        cov = len(ws) / max(1, len(t))
        out.append((words[min(ws)]["start"], words[max(ws)]["end"], cov) if ws else (None, None, 0.0))
    return out


def wer(ref, hyp):
    d = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        prev, d[0] = d[0], i
        for j, h in enumerate(hyp, 1):
            prev, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, prev + (r != h))
    return d[len(hyp)] / max(1, len(ref))


def main() -> None:
    clips = json.loads((WORK / "clips.json").read_text(encoding="utf-8"))
    model = whisper()
    report = {}
    for clip in clips["clips"]:
        audio, rate = sf.read(WORK / "clips" / clip["file"], dtype="float32")
        segments, _ = model.transcribe(resample16k(audio, rate), language="en", word_timestamps=True, beam_size=5,
                                       condition_on_previous_text=False, initial_prompt=PROMPT)
        words = [dict(word=w.word.strip(), start=round(w.start, 3), end=round(w.end, 3), p=round(w.probability, 3))
                 for s in segments for w in (s.words or [])]
        tokens = clip["text"].split()
        timed = char_align(tokens, words)
        missing = [t for t, (_, _, cov) in zip(tokens, timed) if cov < 0.6]
        ref = [norm(t) for t in " ".join(tokens).replace("-", " ").split()]
        hyp = [NUMBERS.get(norm(w), norm(w)) for w in " ".join(w["word"] for w in words).replace("-", " ").split()]
        ref = [r for r in ref if r]; hyp = [h for h in hyp if h]
        report[clip["id"]] = dict(expected=clip["text"], recognised=" ".join(w["word"] for w in words),
                                  matched=f"{len(tokens) - len(missing)}/{len(tokens)}", missing=missing,
                                  word_error_rate=round(wer(ref, hyp), 3),
                                  word_times=[dict(token=t, start=s0, end=e0, coverage=round(c, 2)) for t, (s0, e0, c) in zip(tokens, timed)],
                                  min_probability=min((w["p"] for w in words), default=0))
        flag = "OK  " if not missing else "MISS"
        print(f"{flag} {clip['id']:15s} {report[clip['id']]['matched']:6s} WER {report[clip['id']]['word_error_rate']:.2f} heard: {report[clip['id']]['recognised']}", flush=True)
    (WORK / "alignment.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    bad = [k for k, v in report.items() if v["missing"]]
    if bad:
        raise SystemExit(f"Unrecognised canonical words in {bad}; listen to those clips and fix pronunciation or ALIASES.")


if __name__ == "__main__":
    main()
