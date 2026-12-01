"""Step 4: encode the two narrated MP4s from the unchanged demo.webm (FFmpeg from imageio-ffmpeg).

demo-narrated.mp4            original 1280x800 picture + narration + optional (off by default) English
                             caption track (mov_text)
demo-narrated-subtitled.mp4  same, plus captions burned into a band *below* the picture (1280x928)
"""
from common import DURATION, MEDIA, SOURCE, VOICE, WORK, check_source, run_ffmpeg

TITLE = "WorkflowPilot - AI-assisted request intake with human approval (demonstration)"
COMMENT = ("Continuous recording of the WorkflowPilot demo: real local Ollama inference, simulated CRM, fictional data. "
           "Narration: synthetic voice (Kokoro-82M, af_heart).")


def main() -> None:
    check_source()
    band = VOICE["export"]["caption_band_px"]
    colour = "0x" + VOICE["export"]["caption_band_color"].lstrip("#")
    run_ffmpeg(["-i", str(WORK / "narration-final.wav"), "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "1",
                "-map_metadata", "-1", str(WORK / "narration.m4a")], "audio")
    video = ["-c:v", "libx264", "-preset", "slow", "-crf", "17", "-profile:v", "high", "-level:v", "4.1",
             "-pix_fmt", "yuv420p", "-fps_mode", "passthrough"]
    common = ["-c:a", "copy", "-t", f"{DURATION:.2f}", "-map_metadata", "-1", "-metadata", f"title={TITLE}",
              "-metadata", f"comment={COMMENT}", "-metadata:s:a:0", "language=eng", "-movflags", "+faststart"]
    run_ffmpeg(["-i", str(SOURCE), "-i", str(WORK / "narration.m4a"), "-i", str(MEDIA / "demo-captions.srt"),
                "-map", "0:v:0", "-map", "1:a:0", "-map", "2:s:0", *video, "-c:s", "mov_text",
                "-metadata:s:s:0", "language=eng", "-metadata:s:s:0", "title=English captions", "-disposition:s:0", "0",
                *common, str(MEDIA / "demo-narrated.mp4")], "export-narrated")
    run_ffmpeg(["-i", str(SOURCE), "-i", str(WORK / "narration.m4a"), "-map", "0:v:0", "-map", "1:a:0",
                "-vf", f"pad=iw:ih+{band}:0:0:color={colour},ass=artifacts/narration-kokoro/captions.ass",
                *video, *common, str(MEDIA / "demo-narrated-subtitled.mp4")], "export-subtitled")
    for name in ("demo-narrated.mp4", "demo-narrated-subtitled.mp4"):
        print(f"{name}: {(MEDIA / name).stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
