"""Shared paths, configuration and asset checks for the narration pipeline.

Model assets are never stored in the repository. Point the pipeline at them with:
  WP_KOKORO_MODEL_DIR  folder containing kokoro-v1.0.onnx and voices-v1.0.bin
                       (default: tools/narration/models, git-ignored)
  WP_WHISPER_MODEL     local folder of a faster-whisper small.en model
                       (default: tools/narration/models/faster-whisper-small.en, git-ignored)
All intermediate files go to artifacts/narration-kokoro/ (git-ignored).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent.parent
MEDIA = ROOT / "docs" / "media"
WORK = ROOT / "artifacts" / "narration-kokoro"
WORK.mkdir(parents=True, exist_ok=True)

VOICE = json.loads((TOOLS / "voice.json").read_text(encoding="utf-8"))
SCRIPT = json.loads((TOOLS / "script.json").read_text(encoding="utf-8"))
SOURCE = ROOT / SCRIPT["source_video"]
DURATION = float(SCRIPT["duration_seconds"])


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def model_dir() -> Path:
    return Path(os.environ.get("WP_KOKORO_MODEL_DIR", TOOLS / "models"))


def whisper_dir() -> Path:
    return Path(os.environ.get("WP_WHISPER_MODEL", TOOLS / "models" / "faster-whisper-small.en"))


def check_assets() -> dict:
    """Fail unless the exact Kokoro files of the shared narrator are present."""
    found = {}
    for key in ("model", "voices"):
        spec = VOICE[key]
        path = model_dir() / spec["file"]
        if not path.exists():
            raise SystemExit(f"Missing {path}. Download {spec['file']} from {spec['source']} "
                             f"(see tools/narration/README.md) or set WP_KOKORO_MODEL_DIR.")
        digest = sha256(path)
        if digest != spec["sha256"]:
            raise SystemExit(f"{path} has SHA-256 {digest}, expected {spec['sha256']}: not the shared narrator's file.")
        found[spec["file"]] = digest
    if not (whisper_dir() / "model.bin").exists():
        raise SystemExit(f"Missing faster-whisper small.en model at {whisper_dir()} (set WP_WHISPER_MODEL).")
    return found


def check_source() -> str:
    digest = sha256(SOURCE)
    if digest != SCRIPT["source_sha256"]:
        raise SystemExit(f"{SOURCE} changed (SHA-256 {digest}); the script timings belong to {SCRIPT['source_sha256']}.")
    return digest


def kokoro():
    import onnxruntime as ort
    from kokoro_onnx import Kokoro
    options = ort.SessionOptions()
    options.intra_op_num_threads = VOICE["onnx_threads"]["intra_op"]
    options.inter_op_num_threads = VOICE["onnx_threads"]["inter_op"]
    session = ort.InferenceSession(str(model_dir() / VOICE["model"]["file"]), sess_options=options,
                                   providers=["CPUExecutionProvider"])
    return Kokoro.from_session(session, str(model_dir() / VOICE["voices"]["file"]))


def whisper():
    from faster_whisper import WhisperModel
    return WhisperModel(str(whisper_dir()), device="cpu", compute_type="int8", cpu_threads=4, local_files_only=True)


def ffmpeg() -> str:
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def run_ffmpeg(args: list[str], log: str) -> str:
    result = subprocess.run([ffmpeg(), "-hide_banner", "-y", *args], cwd=ROOT, capture_output=True, text=True,
                            encoding="utf-8", errors="replace")
    (WORK / f"{log}.log").write_text(result.stderr, encoding="utf-8")
    if result.returncode != 0:
        raise SystemExit(f"ffmpeg {log} failed:\n{result.stderr[-3000:]}")
    return result.stderr


def spoken_text(caption_text: str) -> str:
    """Caption (canonical) text -> text handed to the phonemizer."""
    out = caption_text
    for written, said in VOICE["text_substitutions"].items():
        out = out.replace(written, said)
    return out


def norm(word: str) -> str:
    return re.sub(r"[^a-z0-9]", "", word.lower())


def segment_text(seg: dict) -> str:
    return " ".join(seg["captions"])
