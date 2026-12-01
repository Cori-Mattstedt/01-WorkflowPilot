"""Step 3: place clips on the video timeline, normalise loudness, write captions.

Placement rule: the first spoken word of a segment (from align.py) lands at the segment's
`start`; its last word must end before `window_end` (the end of the on-screen action it
describes). Clips never overlap and are never time-stretched.
Outputs: artifacts/narration-kokoro/{narration-final.wav, timeline.json, captions.ass}
         docs/media/demo-captions.srt, docs/media/demo-captions.vtt
"""
import json
import textwrap

import numpy as np
import soundfile as sf

from common import DURATION, MEDIA, SCRIPT, VOICE, WORK, check_source, run_ffmpeg

WIDTH, HEIGHT = 1280, 800
BAND = VOICE["export"]["caption_band_px"]


def wrap(text: str) -> list[str]:
    """At most two lines of <= 42 characters; prefer breaking after punctuation."""
    if len(text) <= 42:
        return [text]
    words = text.split()
    options = []
    for k in range(1, len(words)):
        a, b = " ".join(words[:k]), " ".join(words[k:])
        if len(a) <= 42 and len(b) <= 42:
            options.append((0 if a[-1] in ",:;." else 1, abs(len(a) - len(b)), [a, b]))
    if not options:
        lines = textwrap.wrap(text, 42)
        raise SystemExit(f"Caption needs {len(lines)} lines (max 2): {text!r}")
    return min(options)[2]


def stamp(t: float, sep: str) -> str:
    ms = int(round(t * 1000)); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02}{sep}{ms:03}"


def ass_stamp(t: float) -> str:
    cs = int(round(t * 100)); h, cs = divmod(cs, 360000); m, cs = divmod(cs, 6000); s, cs = divmod(cs, 100)
    return f"{h}:{m:02}:{s:02}.{cs:02}"


def ass_colour(hex_rgb: str) -> str:
    r, g, b = hex_rgb[1:3], hex_rgb[3:5], hex_rgb[5:7]
    return f"&H00{b}{g}{r}".upper()


def main() -> None:
    check_source()
    clips = {c["id"]: c for c in json.loads((WORK / "clips.json").read_text(encoding="utf-8"))["clips"]}
    align = json.loads((WORK / "alignment.json").read_text(encoding="utf-8"))
    rate = VOICE["sample_rate"]
    mix = np.zeros(int(round(DURATION * rate)), np.float32)
    timeline, cues, previous_end, problems = [], [], 0.0, []
    for seg in SCRIPT["segments"]:
        clip = clips[seg["id"]]
        assert clip["text"] == " ".join(seg["captions"]), f"{seg['id']}: clips.json is stale, rerun synthesize.py"
        audio, sr = sf.read(WORK / "clips" / clip["file"], dtype="float32")
        assert sr == rate
        words = align[seg["id"]]["word_times"]
        onset, offset = words[0]["start"], words[-1]["end"]
        placed = round(seg["start"] - onset, 3)
        clip_end = placed + len(audio) / rate
        speech_end = placed + offset
        if placed < previous_end - 1e-6:
            problems.append(f"{seg['id']} audio starts {placed:.2f}s before previous clip ends {previous_end:.2f}s")
        if speech_end > seg["window_end"] + 1e-6:
            problems.append(f"{seg['id']} speech ends {speech_end:.2f}s after its window {seg['window_end']:.2f}s")
        if clip_end > DURATION:
            problems.append(f"{seg['id']} extends past the end of the video")
        i0 = int(round(placed * rate))
        mix[i0:i0 + len(audio)] += audio[: len(mix) - i0]
        previous_end = clip_end
        # captions: one cue per caption line group, timed from its own words
        k = 0
        for text in seg["captions"]:
            n = len(text.split())
            ws = words[k:k + n]; k += n
            cues.append(dict(segment=seg["id"], text=text, lines=wrap(text),
                             speech_start=round(placed + ws[0]["start"], 3), speech_end=round(placed + ws[-1]["end"], 3)))
        assert k == len(words)
        timeline.append(dict(id=seg["id"], scene=seg["scene"], text=clip["text"], tts_text=clip["tts_text"],
                             phonemes=clip["phonemes"], clip_start=placed, clip_end=round(clip_end, 3),
                             speech_start=round(placed + onset, 3), speech_end=round(speech_end, 3),
                             window=[seg["start"], seg["window_end"]],
                             words=[dict(w, start=round(placed + w["start"], 3), end=round(placed + w["end"], 3)) for w in words]))
    if problems:
        raise SystemExit("Timing problems:\n  " + "\n  ".join(problems))

    # caption display times: lead-in 80 ms, hold 350 ms, never overlapping, always covering the words
    for i, c in enumerate(cues):
        c["start"] = round(max(c["speech_start"] - 0.08, cues[i - 1]["speech_end"] if i else 0.0), 3)
    for i, c in enumerate(cues):
        nxt = cues[i + 1]["start"] if i + 1 < len(cues) else DURATION
        c["end"] = round(min(max(c["speech_end"] + 0.35, c["start"] + 0.9), nxt), 3)
        if 0 < nxt - c["end"] < 0.4:  # avoid a flicker of empty captions inside short pauses
            c["end"] = round(nxt, 3)
        assert c["start"] <= c["speech_start"] and c["end"] >= c["speech_end"] - 1e-6, c

    sf.write(WORK / "narration-mix.wav", mix, rate, subtype="PCM_24")
    target = VOICE["loudness"]
    flt = f"loudnorm=I={target['integrated_lufs']}:TP={target['true_peak_dbtp']}:LRA={target['lra']}"
    log = run_ffmpeg(["-i", str(WORK / "narration-mix.wav"), "-af", flt + ":print_format=json", "-f", "null", "-"], "loudness-pass1")
    m = json.JSONDecoder().raw_decode(log[log.rfind("{"):])[0]
    second = (f"{flt}:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:"
              f"measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true:print_format=json")
    log = run_ffmpeg(["-i", str(WORK / "narration-mix.wav"), "-af", second, "-ar", "48000", "-c:a", "pcm_s24le",
                      str(WORK / "narration-final.wav")], "loudness-pass2")
    m2 = json.JSONDecoder().raw_decode(log[log.rfind("{"):])[0]

    srt = "\n".join(f"{i}\n{stamp(c['start'], ',')} --> {stamp(c['end'], ',')}\n" + "\n".join(c["lines"]) + "\n"
                    for i, c in enumerate(cues, 1))
    vtt = "WEBVTT\n\n" + "\n".join(f"{stamp(c['start'], '.')} --> {stamp(c['end'], '.')}\n" + "\n".join(c["lines"]) + "\n"
                                   for c in cues)
    (MEDIA / "demo-captions.srt").write_text(srt, encoding="utf-8")
    (MEDIA / "demo-captions.vtt").write_text(vtt, encoding="utf-8")
    ex = VOICE["export"]
    ass = (f"[Script Info]\nScriptType: v4.00+\nPlayResX: {WIDTH}\nPlayResY: {HEIGHT + BAND}\nWrapStyle: 2\n"
           "ScaledBorderAndShadow: yes\n\n[V4+ Styles]\n"
           "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
           "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
           "MarginR, MarginV, Encoding\n"
           f"Style: Caption,Arial,32,{ass_colour(ex['caption_text_color'])},&H00FFFFFF,{ass_colour(ex['caption_band_color'])},"
           f"{ass_colour(ex['caption_band_color'])},0,0,0,0,100,100,0,0,1,0,0,5,60,60,0,1\n\n"
           "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n")
    for c in cues:
        ass += (f"Dialogue: 0,{ass_stamp(c['start'])},{ass_stamp(c['end'])},Caption,,0,0,0,,"
                f"{{\\pos({WIDTH // 2},{HEIGHT + BAND // 2})}}" + r"\N".join(c["lines"]) + "\n")
    (WORK / "captions.ass").write_text(ass, encoding="utf-8")
    (WORK / "timeline.json").write_text(json.dumps(dict(voice=VOICE["voice"], speed=VOICE["speed"], duration=DURATION,
                                                        loudness_pass1=m, loudness_pass2=m2, segments=timeline, cues=cues),
                                                   indent=1, ensure_ascii=False), encoding="utf-8")
    for t in timeline:
        print(f"{t['id']:15s} speech {t['speech_start']:6.2f}-{t['speech_end']:6.2f}  window {t['window'][0]:6.2f}-{t['window'][1]:6.2f}"
              f"  slack {t['window'][1] - t['speech_end']:+.2f}")
    print(f"{len(cues)} cues; loudness {m['input_i']} LUFS -> {m2['output_i']} LUFS, true peak {m2['output_tp']} dBTP ({m2['normalization_type']})")


if __name__ == "__main__":
    main()
