"""Step 1: synthesize one Kokoro clip per narration segment (cached by exact input)."""
import hashlib
import json

import numpy as np
import soundfile as sf

from common import VOICE, SCRIPT, WORK, check_assets, kokoro, segment_text, spoken_text


def main() -> None:
    check_assets()
    tts = kokoro()
    clips_dir = WORK / "clips"
    clips_dir.mkdir(exist_ok=True)
    overrides = {w: (tts.tokenizer.phonemize(w, VOICE["language"]).strip(), p) for w, p in VOICE["phoneme_overrides"].items()}
    manifest = []
    for seg in SCRIPT["segments"]:
        text = segment_text(seg)
        said = spoken_text(text)
        phonemes = tts.tokenizer.phonemize(said, VOICE["language"])
        for word, (default, fixed) in overrides.items():
            if word in said:
                assert default in phonemes, (seg["id"], word, default, phonemes)
                phonemes = phonemes.replace(default, fixed)
        key = hashlib.sha256(json.dumps([phonemes, VOICE["voice"], VOICE["speed"], VOICE["model"]["sha256"],
                                         VOICE["voices"]["sha256"], VOICE["padding_seconds"]]).encode()).hexdigest()[:16]
        wav = clips_dir / f"{seg['id']}-{key}.wav"
        if not wav.exists():
            audio, rate = tts.create(phonemes, voice=VOICE["voice"], speed=VOICE["speed"], lang=VOICE["language"], is_phonemes=True)
            assert rate == VOICE["sample_rate"]
            pad = VOICE["padding_seconds"]
            audio = np.concatenate([np.zeros(int(rate * pad["before"]), np.float32), audio,
                                    np.zeros(int(rate * pad["after"]), np.float32)])
            sf.write(wav, audio, rate, subtype="PCM_24")
        info = sf.info(wav)
        manifest.append(dict(id=seg["id"], text=text, tts_text=said, phonemes=phonemes, file=wav.name,
                             seconds=round(info.frames / info.samplerate, 3)))
        print(f"{seg['id']:15s} {manifest[-1]['seconds']:5.2f}s  {text}", flush=True)
    (WORK / "clips.json").write_text(json.dumps(dict(voice=VOICE["voice"], speed=VOICE["speed"], clips=manifest),
                                                indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
