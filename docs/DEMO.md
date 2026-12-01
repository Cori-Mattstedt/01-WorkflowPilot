# Reproducible browser demonstration

The portfolio video is a real, assertion-backed browser run of WorkflowPilot. It starts the
application in a child process on its own loopback port with a **new SQLite database**, drives the
existing UI with Playwright, and checks every outcome against the application's own API. The AI
extraction in the recording is **genuine local Ollama inference**; nothing is mocked, replayed or
pre-recorded. The CRM is the project's bundled **simulation**, as everywhere in WorkflowPilot.

## Watch the included recording

- [`docs/media/demo-narrated.mp4`](media/demo-narrated.mp4): the narrated portfolio cut. It is
  H.264 + AAC, 103.8 s and 1280×800, and plays in any browser or media player.
  - **Synthetic voice:** the narration is local Kokoro TTS (`af_heart`), the same narrator as
    the LaunchPad video. It is rebuilt with [`tools/narration`](../tools/narration/README.md).
  - **Burned-in captions:** [`demo-narrated-subtitled.mp4`](media/demo-narrated-subtitled.mp4)
    puts the captions in a band below the footage.
  - **Separate captions:** [`demo-captions.srt`](media/demo-captions.srt) and
    [`demo-captions.vtt`](media/demo-captions.vtt).
  - **More detail:** [NARRATION.md](media/NARRATION.md) has the script, the timings and how the
    cut was verified.
- [`docs/media/demo.webm`](media/demo.webm): the original silent recording, unchanged. It is the
  verified source that the narrated cut is built from. GitHub offers it as a download; most
  browsers and VLC play WebM directly.
- Local player with context and links: [`docs/media/watch.html`](media/watch.html), or serve the media
  folder with seeking support:

  ```powershell
  cd frontend; npm run demo:watch
  ```

  Open the printed `http://127.0.0.1:<port>/watch.html`. It serves static files only (not the app);
  stop it with Ctrl+C.

Supporting material: [narration script](media/NARRATION.md) · [storyboard](media/STORYBOARD.md) ·
[run evidence](media/evidence.json) · [video verification](media/media-check.json) · screenshots
`docs/media/01-…07-*.png`.

## Reproduce it

Prerequisites: the normal setup (`scripts\setup.ps1`), Ollama running with the configured model
(`ollama serve`, `ollama pull qwen2.5:7b-instruct`), and Playwright's Chromium (installed once):

```powershell
cd frontend; npx playwright install chromium
```

```powershell
cd frontend; npm run demo
```

This builds the dashboard, records the paced ~100–115 s walkthrough, and — **only after every
assertion passes** — writes `demo.webm`, seven screenshots and `evidence.json` to `docs/media/`.
A take whose length falls outside the 90–120 s target is kept in `artifacts/` and not published.
Then verify the published video:

```powershell
cd frontend; npm run demo:media-check
```

For a fast functional check without video or presentation pauses (still real inference, same
assertions; output under ignored `artifacts/demo-check/`):

```powershell
cd frontend; npm run demo:check
```

| Command (in `frontend/`) | What it does |
|---|---|
| `npm run demo` | Build, record the paced demo, publish media to `docs/media/` on success |
| `npm run demo:check` | Build, run the same flow and assertions quickly, no video |
| `npm run demo:media-check` | Verify `docs/media/demo.webm`: length, decoding, seeking, playback, **visible pointer and click markers** |
| `npm run demo:watch` | Serve `docs/media/` on a loopback port to watch the recording |

`demo:media-check -- --dir artifacts/<folder>` checks a take kept in `artifacts/`.

## What the run verifies

At each step the script asserts against the real API (read-only `GET`s); see the
[storyboard](media/STORYBOARD.md) for the full list. Highlights:

- **Real inference:** before recording, Ollama must be reachable with the model installed and loaded
  (a warm-up call loads the model; it is not recorded or stored). During the recording the
  extraction must come back schema-valid from engine `ollama:<model>`, created during this run,
  with the raw model output stored (its SHA-256 is in the evidence, and the raw text too).
- **Human-in-the-loop:** the reviewer's corrections are recorded (`corrected_fields`), the
  server-built preview equals the payload that was submitted and stored, the approval event says
  `confirmed: true`, and the request ends with `classification_source = human`.
- **Failure and recovery:** with the simulated outage the request is `action_failed` and no task
  exists; after the retry exactly one task exists, with the same idempotency key.
- **Audit:** the six expected events for the request are present.
- **Isolation and privacy:** the owner database `backend/data/workflowpilot.db` is hashed before and
  after (must be identical); at every screenshot the visible text may contain only fictional
  `.example`/`.test` addresses and none of: the OS user name, home path, or git e-mail.
- **No browser exceptions** during the run.

## Visible pointer and click indicators

Interactions are made visible with Playwright's supported screencast decorations
(`page.screencast.showActions`, `showOverlay`, `showChapter`): an animated pointer that moves from one
action point to the next, a magenta ring at each click, a short outline on the target, coloured
captions, and an amber frame while the app waits for the model. These are recording-only; the
application's interface is unchanged, and all decorations are hidden for the screenshots.

`demo:media-check` proves they are present **in the exported file**, by decoding `demo.webm` in
Chromium:

- **Pointer:** at 7 logged moments (pointer resting on an element just before a clean screenshot)
  the video frame must differ strongly from the clean screenshot exactly where the pointer is
  (≥ 6 % of the region), while a nearby control region must match (≤ 3 %).
  Result for the included video: 7/7, pointer regions 9.5–17.5 % vs control regions ≤ 0.8 %.
- **Clicks:** within 2 s after each of the 16 logged clicks, the magenta marker must appear around
  the click point and must not be there just before. Result: 16/16 (≥ 495 marker pixels after
  each click, 0 just before).

Crops of the decoded frames are written to `artifacts/media-check/pointer-*.png` for inspection.

## Isolation and file ownership

- Each run gets a new directory `artifacts/demo/<run-id>/` (git-ignored) with the demo database, the
  raw recording, screenshots, `evidence.json` and the server log. Raw runs are kept for debugging.
- `backend/scripts/demo_server.py` refuses any database path outside `artifacts/demo/` and any file
  that already exists, binds its own port before announcing it, and serves the API plus the
  production build from one loopback origin. It never attaches to a running WorkflowPilot.
- The runner stops only the server it started. Your running app, `backend/data/`, and `.env` are not
  used or modified (the settings file is only read for the Ollama URL/model).
- The published WebM is a VP9 re-encode of one continuous recording (8 MiB budget) — no cuts,
  speed-ups or edits of application state.
- `evidence.json` records the source commit at capture time, whether the work tree was clean, and a
  SHA-256 fingerprint of the application source, so a recording can be tied to exact code.

## Limits of the demonstration

- It needs a local Ollama and a capable machine; inference time varies (5–17 s observed), so each
  new take differs slightly in length and in the model's exact wording.
- The scripted reviewer adapts to the model's answer (it changes urgency only if the AI did not
  already choose *Medium*; it sets a due date only if the AI suggested none). Every run records
  which corrections were actually made.
- Only one request and the core path are shown; the manual script in
  [MANUAL_TESTS.md](MANUAL_TESTS.md) covers the other behaviours.
