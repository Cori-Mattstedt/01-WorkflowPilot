# Narration pipeline

This pipeline builds the narrated portfolio videos from the unchanged silent recording
`docs/media/demo.webm`.

**Outputs:**
- `docs/media/demo-narrated.mp4`
- `docs/media/demo-narrated-subtitled.mp4`
- `docs/media/demo-captions.srt` and `docs/media/demo-captions.vtt`
- `docs/media/narration-evidence.json`

It is media tooling only. It is not part of the application, and the application does not depend on
it.

## The narrator

The voice is synthetic. Speech is generated locally with **Kokoro**:
- **Engine:** `kokoro-onnx` 0.4.7.
- **Model:** Kokoro-82M v1.0, full-precision ONNX.
- **Settings:** voice `af_heart`, American English, speed 1.08.

This is the same narrator as the LaunchPad portfolio video, so both projects sound the same.
The settings were taken from LaunchPad's production scripts, and the match was confirmed by
**bit-identical re-synthesis**:
- **Test:** three of LaunchPad's narration lines were re-rendered with this configuration.
- **Result:** identical phonemes, identical sample counts and correlation 1.000 with LaunchPad's
  clips. The largest sample difference was 1.2 × 10⁻⁷, which is the 24-bit WAV rounding.

`voice_check.py` repeats that comparison and also compares pitch with another finished video.
[`voice.json`](voice.json) holds everything that defines the voice:
- the model and voice-pack SHA-256 hashes;
- speed, padding, loudness and export settings;
- the pronunciation fixes.

| Term | Pronunciation fix |
| --- | --- |
| HTTP 503 | spoken as "H T T P five oh three" |
| Qwen 2.5 | spoken as "Kwen two point five" |
| idempotency | fixed IPA, the same as LaunchPad's |
| Ollama | fixed IPA "oh-LAH-mah" |

The pipeline refuses to run with model files whose hashes differ, so a rebuild can't silently
switch narrators.

## Files

| File | Purpose |
| --- | --- |
| `script.json` | The spoken script. Each line has its start time, the end of the on-screen action it describes (`window_end`), and its caption lines. Caption text is the canonical wording. |
| `voice.json` | Narrator, asset hashes and sources, pronunciation, loudness and export settings |
| `synthesize.py` | Step 1: one Kokoro clip per line (cached by exact input) |
| `align.py` | Step 2: word timings from local faster-whisper. Fails if any scripted word isn't recognised, which is the pronunciation check. |
| `assemble.py` | Step 3: places the clips without stretching and checks each line against its window. Then it normalises loudness to −16 LUFS / −1.5 dBTP (FFmpeg `loudnorm`, two passes) and writes the SRT, VTT and burned-in (ASS) captions. |
| `export.py` | Step 4: H.264 + AAC export of both MP4s, using FFmpeg from `imageio-ffmpeg` |
| `voice_check.py` | Optional: compares the narrator with the LaunchPad reference (see below) |
| `verify.py` | Step 5: checks the finished files and writes `docs/media/narration-evidence.json` (details below) |
| `build.ps1` | Runs every step; `-Setup` creates the environment |
| `requirements.txt` / `requirements-lock.txt` | Direct dependencies / exact environment, the same as LaunchPad's narration environment |

`verify.py` decodes the finished files and checks:
- source hash, format, full decode and fidelity (SSIM);
- that the pointer and the click markers are still visible;
- loudness and clipping;
- that each line falls in its window and on its UI events;
- a Whisper transcription of the final soundtrack;
- that the captions match the spoken text;
- that the subtitle band stays clear of the picture;
- that no local identifiers appear.

Intermediate files go to `artifacts/narration-kokoro/`. That folder is git-ignored, along with
`tools/narration/.venv/` and `tools/narration/models/`.

## Setup

**Requirements:**
- Windows;
- Python 3.14, available as `py -3.14`;
- about 400 MB for the environment;
- about 850 MB for the model files.

Nothing is installed globally: the environment is `tools\narration\.venv`.

**Model files** are not in the repository. Obtain them yourself and keep them outside git:

| File | Size | SHA-256 | Source | Licence |
| --- | --- | --- | --- | --- |
| `kokoro-v1.0.onnx` | 325,532,387 B | `7d5df8ec…a6c5` | [kokoro-onnx release `model-files-v1.0`](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0) | Apache-2.0 (Kokoro-82M weights, [hexgrad/Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M)) |
| `voices-v1.0.bin` | 28,214,398 B | `bca610b8…bf7d` | same release | Apache-2.0 (Kokoro-82M voices) |
| faster-whisper `small.en` folder (`model.bin`, `config.json`, `tokenizer.json`, `vocabulary.txt`) | 484 MB | `model.bin` `62b2a45b…e37a` (revision `d1d751a5`) | [Systran/faster-whisper-small.en](https://huggingface.co/Systran/faster-whisper-small.en) | MIT (Whisper weights by OpenAI) |

Put the two Kokoro files in `tools\narration\models\`, or set `WP_KOKORO_MODEL_DIR`. Put the Whisper
folder at `tools\narration\models\faster-whisper-small.en\`, or set `WP_WHISPER_MODEL`.

## Rebuild

```powershell
powershell -ExecutionPolicy Bypass -File tools\narration\build.ps1 -Setup
```

To check the voice against LaunchPad, set these before running (the files are only read):

| Variable | Value |
| --- | --- |
| `WP_VOICE_REFERENCE_WAV` | a LaunchPad narration clip |
| `WP_VOICE_REFERENCE_TEXT` | that clip's text |
| `WP_VOICE_REFERENCE_VIDEO` | LaunchPad's `demo-narrated.mp4` |

**What has been tested (2026-12-01):**
- A clean export of the committed files (`git checkout-index`, equivalent to a fresh clone) ran
  `build.ps1 -Setup`. It created a new environment from `requirements-lock.txt` and ran every
  step in 215 s.
- That rebuild produced **byte-identical** MP4s and SRT/VTT files, and every verification passed.
- The model files were supplied by path from an existing local copy with the hashes above.

**What has not been tested:**
- a machine without Python 3.14 (the lock file pins Windows x64 wheels);
- downloading the model files from their sources (the SHA-256 check guards that step);
- macOS or Linux.

If you change the script or the timings, rerun the whole pipeline. `verify.py` fails if any line
spills outside its on-screen window or the captions no longer match the speech.

## Third-party licences (tools only; nothing here is redistributed by this repository)

| Component | Licence |
| --- | --- |
| kokoro-onnx | MIT, per the upstream repository; its package metadata declares none |
| onnxruntime | MIT |
| faster-whisper, CTranslate2 | MIT |
| phonemizer-fork | GPL-3.0-or-later |
| espeakng-loader | Bundles eSpeak NG (GPL-3.0) |
| imageio-ffmpeg | BSD-2-Clause, but bundles a GPL build of FFmpeg (with libx264) |
| PyAV | BSD-3-Clause |
| soundfile | BSD-3-Clause |
| numpy | BSD-3-Clause and others |

The generated audio and video are outputs of these tools, not copies of them.
