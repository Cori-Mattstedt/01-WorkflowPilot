# Release, privacy and licensing notes

_Public release prepared 2026-12-01. The showcase at https://cori-mattstedt.github.io/01-WorkflowPilot/ was deployed and verified the same day._

## Release provenance

This public repository starts from a **single snapshot** of the verified development tree:
development commit `af094b5`, 2026-12-01. The development history is kept in a separate private
archive. It contains the commits that the audits, `docs/media/evidence.json` and other records
cite, for example `6d3d75a`, `c40e4b0`, `43a8db5` and `af094b5`. Those hashes are historical
references and are not present in this repository.

The snapshot is identical to `af094b5` except for these publication changes:

- **Removed:** an editor-specific launch configuration (`.claude/`).
- **Branch:** the default branch is `main`, and the Pages workflow and showcase links were updated
  to match.
- **CI added:** GitHub Actions now runs pytest, vitest and the type-checked build
  (`.github/workflows/ci.yml`). This was the CI item planned in `docs/FEATURE_PLAN.md`.
- **Wording:** a mention of an unrelated private project in `AGENTS.md` was generalised.
- **Status updates:** this file and the publication status in `README.md`, `docs/STATUS.md` and
  `docs/FEATURE_PLAN.md` were updated.

The **audit reports in `docs/audits/` are unchanged**: byte-identical to the development copies,
not redacted. Test results, recording evidence and media verification files are also unchanged.

## Privacy and security review

The public snapshot and its Git history were reviewed before publication. Every check passed:
- **Contact details:** no personal e-mail addresses. The commits use the owner's GitHub no-reply
  address.
- **Secrets:** no credentials, tokens or private keys. This is a pattern scan, not a certified
  secret audit.
- **Local data:** no local databases, virtual environments, caches or model files.
- **Machine details:** no local user names or home paths, including in image and video metadata.
- **Customer data:** fictional, using `.example`/`.test` addresses.
- **Unrelated projects:** no files or links from other projects, and no links to the private
  archive.

## Licensing

**No licence has been granted for this code.** The repository is public so that it can be read and
evaluated as a portfolio project. Under copyright law, public visibility alone does not give anyone
the right to copy, modify or redistribute the code, so all rights are reserved by default. The
owner may add a licence later.

### Third-party components

None are vendored into this repository; each is installed by its own package manager.

| Component | Licence and role |
| --- | --- |
| **Runtime dependencies:** FastAPI, Uvicorn, HTTPX, Pydantic | MIT/BSD |
| **Runtime dependencies:** React, React DOM | MIT |
| **Dev tooling:** Vite, Vitest, Testing Library, Playwright | MIT/Apache-2.0 |
| **Narration voice:** Kokoro-82M v1.0 weights and voices | Apache-2.0. **Not included here.** `tools/narration/README.md` explains how to obtain them; the generated speech is an output of the model, not a copy of it. |
| **Narration tooling:** kokoro-onnx, faster-whisper | MIT |
| **Narration tooling:** phonemizer-fork, eSpeak NG | GPL-3.0 |
| **Narration tooling:** the FFmpeg build in `imageio-ffmpeg` | GPL |

The narration tools run in an isolated environment. They are neither redistributed nor linked into
the application.

### Media

All screenshots and video show this project's own application with fictional data.
- **Pointer and captions:** the pointer and on-screen captions were drawn by Playwright during
  recording.
- **Voice:** the narration is a synthetic voice.
- **Burned-in subtitles:** rendered text (Arial); no font files are included.
- **Music:** none.

## Repository size

The repository is about 25 MB.

| Media file | Size |
| --- | --- |
| `demo.webm` | 4.5 MB |
| `demo-narrated.mp4` | 9.7 MB |
| `demo-narrated-subtitled.mp4` | 10.0 MB |

Every file is well under GitHub's file-size limits, so Git LFS is not used. The two MP4s share the
same picture and audio. The subtitled one exists so that viewers whose player can't show captions
still get them.

## Showcase deployment (GitHub Pages)

The showcase at `https://cori-mattstedt.github.io/01-WorkflowPilot/` is a **static page**:
`docs/index.html`, the stylesheet, the narrated video, captions and screenshots. It never hosts or
exposes the application, its API, Ollama or the database.

It is published by `.github/workflows/pages.yml`, which runs only under all of these conditions:
- someone starts it by hand (*Run workflow*);
- the approval box is ticked;
- it runs on `main`;
- the repository is public.

`scripts/showcase.py` stages only the reviewed files and first checks that the videos match
`docs/media/narration-evidence.json`.

To preview it locally, stage the files:

```powershell
python scripts\showcase.py build --output artifacts\pages-site
```

Then serve them:

```powershell
python scripts\showcase.py serve --dir artifacts\pages-site
```

Open the printed `http://127.0.0.1:<port>/01-WorkflowPilot/`, which uses the same path prefix as
GitHub Pages. Use a new output folder for each build.
