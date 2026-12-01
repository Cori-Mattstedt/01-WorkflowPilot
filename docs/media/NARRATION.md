# WorkflowPilot — narrated portfolio video

| File | What it is |
| --- | --- |
| [`demo-narrated.mp4`](demo-narrated.mp4) | **Main portfolio video**: the original 1280×800 picture plus narration. H.264 + AAC, 103.8 s. It also carries an optional English caption track, off by default. |
| [`demo-narrated-subtitled.mp4`](demo-narrated-subtitled.mp4) | Same video with captions burned into a 128-px band *below* the picture (1280×928), so they never cover the app |
| [`demo-captions.srt`](demo-captions.srt) · [`demo-captions.vtt`](demo-captions.vtt) | Closed captions: 31 cues, word-for-word with the speech |
| [`demo.webm`](demo.webm) | The original silent recording, unchanged (SHA-256 `0d767092…ec79`) |
| [`narration-evidence.json`](narration-evidence.json) | Machine-readable verification results and file hashes |

## Narrator

**The voice is synthetic.** It is generated locally with Kokoro:
- **Model:** Kokoro-82M v1.0, ONNX, via `kokoro-onnx` 0.4.7.
- **Voice:** `af_heart`, American English, speed 1.08.
- **Privacy:** nothing was uploaded to a speech service.

It is the same narrator as the LaunchPad portfolio video. The same engine, model files, voice,
speed and loudness target are used, and the match was confirmed by bit-identical re-synthesis of
LaunchPad lines.

| Measure | WorkflowPilot | LaunchPad |
| --- | --- | --- |
| Median pitch | 197.5 Hz | 195.1 Hz |
| Speaking rate | 4.9 syllables/s | 5.2 syllables/s |

The voice adds no AI functionality to the application. The only AI in WorkflowPilot is the
Ollama extraction shown in the recording.

The pipeline lives in [`tools/narration/`](../../tools/narration/README.md).

The picture is the unchanged continuous recording ([`evidence.json`](evidence.json)): all
2,595 frames at 25 fps, with no cuts, freezes, speed changes or edits. The narration audio is the
only addition; the subtitled version also adds the caption band underneath. Inference took
5.0 s in this take, so this narration fits this recording only.

## Narration script as spoken

These are the times at which each line is actually spoken. They come from local speech-recognition
word timings, and the captions use the same timings. Each line starts when or after the action it
describes appears, and ends before the next scene. Two lines are deliberate exceptions:
- “I confirm…” begins as the pointer moves to *Confirm*.
- The closing line begins as the closing card fades in.

| Spoken | On screen | Narration (221 words, 79 s of speech) |
| --- | --- | --- |
| 0.2–4.7 s | Title card, inbox loads | “WorkflowPilot: AI-assisted request intake, with a human approval gate.” |
| 5.1–9.4 s | Inbox, demo banner, *Local AI — REAL* / *Mock CRM — SIM* | “Eighteen fictional requests, a local AI, and a simulated CRM.” |
| 10.0–16.6 s | Mock CRM, outage switch ticked at 12.8 s | “To show failure handling, I put the simulated CRM into an outage, so it answers HTTP 503.” |
| 18.3–23.7 s | REQ-1002 opened at 18.0 s | “Here's a customer asking for a quote on 25 laptops. The message mentions two different dates.” |
| 24.4–30.2 s | Amber frame: waiting for local Ollama (24.1–30.5 s) | “This is genuine local inference: Qwen 2.5, running on Ollama. Nothing is pre-recorded.” |
| 31.3–34.6 s | *AI suggestion* header, confidence meter | “The result passed schema validation, but it's only a suggestion.” |
| 37.2–41.5 s | Key dates with their kinds, task due date | “Each date is classified, and only a deadline can pre-fill the task due date.” |
| 42.3–45.2 s | Missing details | “The model also lists what the customer hasn't told us.” |
| 45.6–51.2 s | Urgency changed High → Medium (*EDITED* at ≈ 50 s; “Medium” spoken at 50.9 s) | “A reviewer corrects the AI: the deadline is more than three days away, so urgency becomes Medium.” |
| 52.6–56.7 s | Follow-up action typed, “You changed …” summary | “They also add a follow-up action. Every correction is marked and audited.” |
| 61.5–66.9 s | Server-built preview dialog | “Approving first shows the exact payload the server will send. Nothing is sent until I confirm.” |
| 67.4–69.7 s | *Confirm* clicked at 68.6 s while the simulated outage is on | “I confirm while the CRM is still down.” |
| 70.2–72.5 s | *CRM action failed*, HTTP 503 (visible from 70.0 s) | “The approval is saved, and nothing was created.” |
| 73.8–76.0 s | Outage switched off at 74.2 s | “Now I restore the CRM, and retry.” |
| 77.6–84.5 s | *Retry* → *TCK-5001 created*, header *Human-approved* | “The retry reuses the same idempotency key, so exactly one task is created, with the human-approved values.” |
| 85.6–91.2 s | Audit log filtered to REQ-1002, approval record expanded | “Every step is in the audit log, including the explicit confirmation and the exact approved payload.” |
| 94.4–97.6 s | Task TCK-5001 in the mock CRM | “The task carries the reviewer's priority, due date and checklist.” |
| 99.0–103.3 s | Closing card *Verified end to end* | “Real local AI and human approval. Only the CRM is simulated.” |

The wording follows the earlier narration draft, shortened only where a line didn't fit its scene.
Two lines were reworded so a listener can't mishear them:
- “I switch the simulated CRM” sounded like “switched”, so it became “I put the simulated CRM into
  an outage”.
- “I restore the CRM” ran together, so it became “Now I restore the CRM”.

The captions keep the technical spelling. The voice uses these pronunciations:

| Term | Pronounced |
| --- | --- |
| HTTP 503 | “H-T-T-P five-oh-three” |
| Qwen 2.5 | “Kwen two point five” |
| idempotency | /ˌaɪdəmˈpoʊtənsi/, as in LaunchPad |
| Ollama | “oh-LAH-mah” |

## Verification (2026-12-01)

`tools/narration/verify.py` decodes the finished files. Every check passed; the full results are
in [`narration-evidence.json`](narration-evidence.json).

- **Source:**
  - `demo.webm` is unchanged;
  - both MP4s are 103.8 s and 2,595 frames;
  - both decode completely without errors;
  - both have fast-start (the index is at the front of the file).
- **Picture:**
  - SSIM against the original is 0.998 for both;
  - the click marker is visible for 16/16 clicks in both files;
  - the pointer regions match the original.
- **Audio:**
  - −16.05 LUFS integrated, −1.44 dBTP true peak;
  - 0 clipped samples;
  - every line at about −16 dBFS RMS, with digital silence between lines;
  - identical audio in both MP4s.
- **Sync:** spoken key words land on their logged UI events. For example:
  - “Medium” comes 0.9 s after the urgency change;
  - “saved” comes 1.0 s after the failure appears;
  - “confirm” comes 0.9 s before the *Confirm* click, as the pointer moves there.
- **Intelligibility:** a local Whisper small.en transcription of the final soundtrack has a word
  error rate of 0.9% against the script (2 of 226 words). Both differences are how a number was
  written.
- **Captions:**
  - the SRT and VTT files are identical;
  - cues are ordered, never overlap, and are at most 2 lines of 42 characters;
  - each cue covers its spoken words;
  - the caption text is exactly the spoken script.
- **Subtitled version:** caption pixels appear only in the band below the picture, and only while
  a cue is active.
- **Privacy:** no local user name, home path or e-mail address in the media metadata or captions.
- **Playback:** both MP4s play, seek and load captions in a Chromium browser (see `docs/STATUS.md`).

The previous narrated cut, which used a different synthetic voice, was replaced on 2026-12-01 so
that both portfolio projects use the same narrator.

## Suggested portfolio description

> **WorkflowPilot** — an AI-assisted request-intake workflow built with React/TypeScript, FastAPI and SQLite.
> A local LLM (Ollama) extracts structured data from customer messages; Pydantic validation, a human
> review-and-approval gate, an idempotent CRM integration (simulated), crash recovery and a full audit trail
> make the AI output safe to act on. Includes 148 automated tests and a reproducible, assertion-backed
> browser demonstration.
