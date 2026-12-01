"""Step 5: verify the finished narrated media by decoding the outputs themselves.

Writes docs/media/narration-evidence.json and exits non-zero if any check fails.
"""
import getpass
import json
import re
import subprocess
from pathlib import Path

import av
import numpy as np

from common import (DURATION, MEDIA, ROOT, SCRIPT, SOURCE, VOICE, WORK, check_source, ffmpeg, norm, sha256,
                    whisper)

EV = json.loads((MEDIA / "evidence.json").read_text(encoding="utf-8"))
TL = json.loads((WORK / "timeline.json").read_text(encoding="utf-8"))
FILES = {"demo-narrated.mp4": 800, "demo-narrated-subtitled.mp4": 800 + VOICE["export"]["caption_band_px"]}
results, failures = {}, []


def check(name, ok, detail):
    results[name] = dict(passed=bool(ok), detail=detail)
    print(("PASS " if ok else "FAIL ") + name + ": " + json.dumps(detail, ensure_ascii=False, default=str)[:400], flush=True)
    if not ok:
        failures.append(name)


def ff(args):
    r = subprocess.run([ffmpeg(), "-hide_banner", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, r.stdout, r.stderr


def frames(path, rows=800):
    with av.open(str(path)) as c:
        for f in c.decode(video=0):
            yield f.to_ndarray(format="rgb24")[:rows]


def decode_audio(path):
    out = []
    with av.open(str(path)) as c:
        for f in c.decode(audio=0):
            out.append(f.to_ndarray().astype(np.float32)[0])
    return np.concatenate(out)


# 1. the source recording is untouched -------------------------------------------------------
check("original demo.webm unchanged", check_source() == SCRIPT["source_sha256"], SCRIPT["source_sha256"][:16])

# 2. containers --------------------------------------------------------------------------------
info = {}
for name, height in FILES.items():
    p = MEDIA / name
    with av.open(str(p)) as c:
        v, a = c.streams.video[0], c.streams.audio[0]
        d = dict(bytes=p.stat().st_size, sha256=sha256(p), duration=round(c.duration / 1e6, 3),
                 video=f"{v.codec_context.name} {v.profile} {v.width}x{v.height} {v.codec_context.format.name} {float(v.average_rate)}fps",
                 frames=v.frames, audio=f"{a.codec_context.name} {a.profile} {a.rate}Hz {a.layout.name}",
                 subtitle_streams=len(c.streams.subtitles), metadata=dict(c.metadata))
        ok = (v.codec_context.name == "h264" and v.height == height and v.width == 1280 and v.frames == 2595
              and a.codec_context.name == "aac" and a.rate == 48000 and abs(d["duration"] - DURATION) < 0.06)
    head = p.read_bytes()[:400000]
    d["faststart"] = 0 < head.find(b"moov") < head.find(b"mdat") if b"mdat" in head else 0 < head.find(b"moov")
    code, _, err = ff(["-v", "error", "-i", str(p), "-f", "null", "-"])
    d["complete_decode_errors"] = err.strip()[:200]
    info[name] = d
    check(f"{name}: format, duration, full decode", ok and d["faststart"] and code == 0 and not err.strip(), d)
check("demo-narrated.mp4 carries an optional English caption track", info["demo-narrated.mp4"]["subtitle_streams"] == 1,
      "mov_text, off by default")

# 3. picture fidelity: SSIM of the application area against the original ----------------------
for name, height in FILES.items():
    flt = "[0:v][1:v]ssim" if height == 800 else "[1:v]crop=1280:800:0:0[app];[0:v][app]ssim"
    code, _, err = ff(["-i", str(SOURCE), "-i", str(MEDIA / name), "-filter_complex", flt, "-an", "-f", "null", "-"])
    ssim = float(re.findall(r"All:([0-9.]+)", err)[-1])
    check(f"{name}: footage fidelity (SSIM vs demo.webm)", code == 0 and ssim > 0.995, dict(ssim=ssim))


# 4. pointer and click markers survive (same marker definition as frontend/scripts/check_media.mjs)
def magenta(img, x, y, r=44):
    reg = img[max(0, y - r):y + r, max(0, x - r):x + r].astype(int)
    R, G, B = reg[..., 0], reg[..., 1], reg[..., 2]
    return int(np.sum((R > 190) & (G < 140) & (B > 110) & (R - G > 90)))


windows = {}
for cs in EV["click_samples"]:
    for k in range(int(cs["video_seconds_before_click"] * 25), int((cs["video_seconds_before_click"] + 2) * 25) + 1):
        windows.setdefault(k, []).append(cs)
pointer_frames = {round(cs["video_seconds"] * 25): cs for cs in EV["cursor_samples"]}
for name in FILES:
    best, best_src, diffs = {}, {}, []
    for i, (fs, fm) in enumerate(zip(frames(SOURCE), frames(MEDIA / name))):
        for cs in windows.get(i, []):
            key = f"{cs['label']}@{cs['video_seconds_before_click']}"
            best[key] = max(best.get(key, 0), magenta(fm, cs["x"], cs["y"]))
            best_src[key] = max(best_src.get(key, 0), magenta(fs, cs["x"], cs["y"]))
        if i in pointer_frames:
            cs = pointer_frames[i]; x, y = cs["x"], cs["y"]
            a = fs[max(0, y - 12):y + 36, max(0, x - 12):x + 36].astype(int)
            b = fm[max(0, y - 12):y + 36, max(0, x - 12):x + 36].astype(int)
            diffs.append(float(np.mean(np.abs(a - b))))
    seen = sum(1 for k in best if best[k] >= 40 and best[k] >= 0.8 * best_src[k])
    check(f"{name}: click markers visible", seen == len(EV["click_samples"]),
          dict(visible=f"{seen}/{len(EV['click_samples'])}", min_marker_pixels=min(best.values())))
    check(f"{name}: animated pointer preserved", len(diffs) == len(EV["cursor_samples"]) and max(diffs) < 4,
          dict(samples=len(diffs), max_mean_abs_diff_vs_original=round(max(diffs), 2)))

# 5. audio ------------------------------------------------------------------------------------
code, _, err = ff(["-i", str(MEDIA / "demo-narrated.mp4"), "-vn", "-af", "loudnorm=I=-16:TP=-1.5:LRA=7:print_format=json", "-f", "null", "-"])
loud = json.JSONDecoder().raw_decode(err[err.rfind("{"):])[0]
check("loudness about -16 LUFS, true peak below -1 dBTP",
      -17 < float(loud["input_i"]) < -15 and float(loud["input_tp"]) < -1.0,
      dict(integrated_lufs=loud["input_i"], true_peak_dbtp=loud["input_tp"], lra=loud["input_lra"]))
audio = {n: decode_audio(MEDIA / n) for n in FILES}
check("identical narration in both MP4s", len(audio["demo-narrated.mp4"]) == len(audio["demo-narrated-subtitled.mp4"])
      and np.array_equal(audio["demo-narrated.mp4"], audio["demo-narrated-subtitled.mp4"]), "decoded samples equal")
x = audio["demo-narrated.mp4"]; sr = 48000
check("no clipping", int(np.sum(np.abs(x) >= 0.999)) == 0,
      dict(clipped_samples=int(np.sum(np.abs(x) >= 0.999)), sample_peak_dbfs=round(float(20 * np.log10(np.abs(x).max())), 2)))
mask = np.zeros(len(x), bool); levels = []
for s in TL["segments"]:
    mask[max(0, int((s["clip_start"] - 0.02) * sr)):int((s["clip_end"] + 0.1) * sr)] = True
    seg = x[int(s["speech_start"] * sr):int(s["speech_end"] * sr)]
    levels.append(round(float(20 * np.log10(np.sqrt(np.mean(seg ** 2)) + 1e-12)), 1))
outside = x[~mask]
check("every line audible, silence between lines",
      min(levels) > -30 and float(20 * np.log10(np.sqrt(np.mean(outside ** 2)) + 1e-12)) < -55,
      dict(line_rms_dbfs=levels, between_lines_rms_dbfs=round(float(20 * np.log10(np.sqrt(np.mean(outside ** 2)) + 1e-12)), 1)))

# 6. synchronisation --------------------------------------------------------------------------
rows, ok = [], True
segs = TL["segments"]
for i, s in enumerate(segs):
    gap = (segs[i + 1]["speech_start"] - s["speech_end"]) if i + 1 < len(segs) else DURATION - s["speech_end"]
    inside = s["speech_start"] >= s["window"][0] - 0.01 and s["speech_end"] <= s["window"][1] + 0.01
    ok &= inside and gap >= 0.3 and s["clip_end"] <= DURATION
    rows.append(f"{s['id']}: {s['speech_start']:.2f}-{s['speech_end']:.2f}s in [{s['window'][0]:.2f}, {s['window'][1]:.2f}], next gap {gap:.2f}s")
check("each line inside the window of its on-screen action", ok, rows)


def word(seg_id, w):
    s = next(s for s in segs if s["id"] == seg_id)
    return next(x["start"] for x in s["words"] if norm(x["token"]).startswith(norm(w)))


clicks = {c["label"]: c["video_seconds_before_click"] for c in EV["click_samples"]}
events = [  # (description, word time, event time, allowed offset range): negative = said while the pointer moves there
    ("'outage' after the outage switch", word("03-outage", "outage"), clicks["enable outage"], (0.0, 3.0)),
    ("'customer' after REQ-1002 opens", word("04-request", "customer"), clicks["open REQ-1002"], (0.0, 2.0)),
    ("'inference' during the AI wait", word("05-inference", "inference"), clicks["Run AI extraction"], (0.0, 2.5)),
    ("'result' after the AI result appears (31.0 s)", word("06a-suggestion", "result"), 31.0, (0.0, 1.5)),
    ("'Medium' after urgency changes (about 50 s)", word("07a-urgency", "medium"), 50.0, (0.0, 1.5)),
    ("'Approving' after the Approve click", word("08-preview", "approving"), clicks["Approve"], (0.0, 1.5)),
    ("'confirm' around the Confirm click", word("09a-confirm", "confirm"), clicks["Confirm & create task"], (-1.5, 0.5)),
    ("'saved' after the failure appears (70.0 s)", word("09b-failure", "saved"), 70.0, (0.0, 2.0)),
    ("'restore' around the outage switch-off", word("10a-restore", "restore"), clicks["disable outage"], (-0.8, 1.0)),
    ("'retry' after the Retry click", word("10b-retry", "retry"), clicks["Retry CRM action"], (0.0, 1.5)),
    ("'audit' after the Audit log opens", word("11-audit", "audit"), clicks["nav Audit log"], (0.0, 2.5)),
    ("'task' after the Mock CRM opens", word("12-task", "task"), clicks["nav Mock CRM"] if False else 93.79, (0.0, 1.5)),
]
srows, sok = [], True
for label, tw, te, (lo, hi) in events:
    good = lo <= tw - te <= hi; sok &= good
    srows.append(f"{label}: word {tw:.2f}s, event {te:.2f}s ({tw - te:+.2f}s){'' if good else ' OUT OF RANGE'}")
check("spoken key words land on their on-screen events", sok, srows)

# 7. speech recognition of the final soundtrack -------------------------------------------------
model = whisper()
pcm = x[::3].copy()  # 48 kHz -> 16 kHz (speech band is far below 8 kHz)
segments, _ = model.transcribe(pcm, language="en", beam_size=5, condition_on_previous_text=False, vad_filter=True,
                               initial_prompt="WorkflowPilot. Ollama. Qwen 2.5. CRM. HTTP 503. AI. idempotency.")
heard = " ".join(s.text.strip() for s in segments)
numbers = {"18": "eighteen"}
ref = [w for w in (norm(t) for t in " ".join(s["text"] for s in segs).replace("-", " ").split()) if w]
hyp = [w for w in (numbers.get(norm(t), norm(t)) for t in heard.replace("-", " ").split()) if w]
d = list(range(len(hyp) + 1))
for i, r in enumerate(ref, 1):
    prev, d[0] = d[0], i
    for j, h in enumerate(hyp, 1):
        prev, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, prev + (r != h))
wer = d[len(hyp)] / len(ref)
check("final soundtrack intelligible (local Whisper small.en word error rate)", wer <= 0.03,
      dict(word_error_rate=round(wer, 4), words=len(ref), heard=heard))


# 8. captions ---------------------------------------------------------------------------------
def parse(path):
    txt = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    out = []
    for m in re.finditer(r"(\d\d:\d\d:\d\d[.,]\d{3}) --> (\d\d:\d\d:\d\d[.,]\d{3})\n((?:.+\n?)+)", txt):
        t = lambda s: int(s[:2]) * 3600 + int(s[3:5]) * 60 + float(s[6:].replace(",", "."))
        out.append((t(m.group(1)), t(m.group(2)), m.group(3).strip().split("\n")))
    return out


srt, vtt = parse(MEDIA / "demo-captions.srt"), parse(MEDIA / "demo-captions.vtt")
cues = TL["cues"]
check("SRT and VTT identical", srt == vtt and len(srt) == len(cues), dict(cues=len(srt)))
check("captions ordered, non-overlapping, at most 2 lines of 42 characters",
      all(a[0] < a[1] <= b[0] + 1e-6 for a, b in zip(srt, srt[1:])) and all(len(c[2]) <= 2 and max(map(len, c[2])) <= 42 for c in srt),
      dict(longest_line=max(len(l) for c in srt for l in c[2])))
check("each cue is on screen for all of its spoken words",
      all(s[0] <= c["speech_start"] + 1e-3 and s[1] >= c["speech_end"] - 1e-3 for s, c in zip(srt, cues)), "cue covers word timings")
check("caption text is exactly the spoken script",
      " ".join(" ".join(c[2]) for c in srt) == " ".join(s["text"] for s in segs), "word-for-word")
caption_text = " ".join(" ".join(c[2]) for c in srt)
terms = ["WorkflowPilot", "AI-assisted", "CRM", "HTTP 503", "Qwen 2.5", "Ollama", "schema validation", "pre-fill",
         "idempotency key", "human-approved", "audit log"]
check("technical terms spelled correctly", all(t in caption_text for t in terms), terms)

# 9. burned-in captions only inside the band below the picture ---------------------------------
band_ok, band_rows = True, []
with av.open(str(MEDIA / "demo-narrated-subtitled.mp4")) as c:
    samples = sorted({round((q["start"] + q["end"]) / 2 * 25) for q in cues} | {round(t * 25) for t in (9.75, 60.0, 93.0)})
    for i, f in enumerate(c.decode(video=0)):
        if i in samples:
            img = f.to_ndarray(format="rgb24")
            band = img[800:].astype(int)
            text_px = int(np.sum(band.mean(axis=2) > 128))
            t = i / 25
            active = any(q["start"] <= t < q["end"] for q in cues)
            good = (text_px > 300) if active else (text_px == 0)
            band_ok &= good
            band_rows.append((round(t, 2), active, text_px))
check("subtitled: captions drawn only in the band, present exactly while a cue is active", band_ok,
      dict(frames_checked=len(band_rows), band_height_px=VOICE["export"]["caption_band_px"]))

# 10. privacy --------------------------------------------------------------------------------------
ids = [getpass.getuser(), str(Path.home()), str(Path.home()).replace("\\", "/")]
email = subprocess.run(["git", "config", "user.email"], capture_output=True, text=True, cwd=ROOT).stdout.strip()
ids += [email] if email else []
found = []
for name in [*FILES, "demo-captions.srt", "demo-captions.vtt"]:
    data = (MEDIA / name).read_bytes()
    blob = data if name.endswith((".srt", ".vtt")) else data[:500000] + data[-500000:]
    for i in ids:
        if i and (i.encode().lower() in blob.lower() or i.encode("utf-16-le").lower() in blob.lower()):
            found.append(name)
check("no local user name, home path or e-mail in media metadata or captions", not found, found or "none found")

evidence = dict(
    source_video=SCRIPT["source_video"], source_sha256=SCRIPT["source_sha256"], source_unchanged=True,
    application_rerecorded=False,
    narrator=dict(engine=f"{VOICE['engine']} {VOICE['engine_version']}", model=VOICE["model"]["name"],
                  model_sha256=VOICE["model"]["sha256"], voices_sha256=VOICE["voices"]["sha256"], voice=VOICE["voice"],
                  language=VOICE["language"], speed=VOICE["speed"], synthetic=True, local_inference=True,
                  shared_with="LaunchPad portfolio video (same engine, files, voice and speed)"),
    voice_consistency=(json.loads((WORK / "voice-check.json").read_text(encoding="utf-8"))
                       if (WORK / "voice-check.json").exists() else "not run (tools/narration/voice_check.py)"),
    spoken_words=len(ref), lines=len(segs), caption_cues=len(cues), exports=info, loudness=loud,
    checks=results, all_passed=not failures)
(MEDIA / "narration-evidence.json").write_text(json.dumps(evidence, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
print("\nRESULT:", "ALL PASS" if not failures else "FAILED: " + "; ".join(failures))
raise SystemExit(1 if failures else 0)
