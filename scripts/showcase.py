"""Stage and preview the static GitHub Pages showcase (standard library only).

  python scripts/showcase.py build --output artifacts/pages-site
      Copies ONLY the reviewed static files (page, stylesheet, narrated video, captions,
      screenshots) into a new folder under artifacts/. Verifies the narrated media against
      docs/media/narration-evidence.json first. Never builds or includes the application.

  python scripts/showcase.py serve --dir artifacts/pages-site
      Serves that folder on a free 127.0.0.1 port with HTTP range support (video seeking),
      under the same /01-WorkflowPilot/ prefix GitHub Pages would use.
"""
from __future__ import annotations

import argparse
import hashlib
import http.server
import json
import mimetypes
import shutil
import socketserver
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
PAGE = ("index.html", "showcase.css")
MEDIA = ("demo-narrated.mp4", "demo-narrated-subtitled.mp4", "demo-captions.vtt", "demo-captions.srt",
         "02-ai-extraction.png", "03-approval-preview.png", "04-crm-outage.png", "05-completed.png",
         "06-audit-approval.png")
ASSET_BUDGET = 12 * 1024 * 1024   # per file
SITE_BUDGET = 30 * 1024 * 1024    # whole site
PREFIX = "/01-WorkflowPilot/"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(destination: Path) -> dict:
    destination = destination.resolve()
    artifacts = (ROOT / "artifacts").resolve()
    if not destination.is_relative_to(artifacts) or destination == artifacts:
        raise SystemExit("Output must be a new folder under artifacts/")
    if destination.exists():
        raise SystemExit(f"{destination} exists; use a new folder (existing artifacts are preserved)")
    files = [(DOCS / n, n) for n in PAGE] + [(DOCS / "media" / n, f"media/{n}") for n in MEDIA]
    manifest = {}
    for source, name in files:
        if source.is_symlink() or not source.is_file():
            raise SystemExit(f"Missing or non-regular showcase file: {name}")
        size = source.stat().st_size
        if size > ASSET_BUDGET:
            raise SystemExit(f"{name} is {size:,} bytes, over the {ASSET_BUDGET:,}-byte budget")
        if source.read_bytes()[:60].startswith(b"version https://git-lfs"):
            raise SystemExit(f"{name} is a Git LFS pointer, not the media itself")
        manifest[name] = dict(bytes=size, sha256=sha256(source))
    total = sum(m["bytes"] for m in manifest.values())
    if total > SITE_BUDGET:
        raise SystemExit(f"Showcase is {total:,} bytes, over the {SITE_BUDGET:,}-byte budget")
    evidence = json.loads((DOCS / "media" / "narration-evidence.json").read_text(encoding="utf-8"))
    if not evidence.get("all_passed"):
        raise SystemExit("narration-evidence.json does not record a passing verification")
    for name, exported in evidence["exports"].items():
        if manifest[f"media/{name}"]["sha256"] != exported["sha256"]:
            raise SystemExit(f"{name} differs from the verified file recorded in narration-evidence.json")
    page = (DOCS / "index.html").read_text(encoding="utf-8")
    import re
    referenced = set(re.findall(r'(?:src|href|poster)="((?!https?:|#)[^"]+)"', page))
    missing = sorted(r for r in referenced if r not in manifest)
    if missing:
        raise SystemExit(f"index.html references files that are not staged: {missing}")
    destination.mkdir(parents=True)
    for source, name in files:
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    (destination / ".nojekyll").touch()
    (destination / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return dict(files=len(manifest), total_bytes=total, output=str(destination.relative_to(ROOT)))


class RangeHandler(http.server.SimpleHTTPRequestHandler):
    """Static files with single-range support, served under the Pages project prefix."""

    def translate_path(self, path):
        clean = path.split("?", 1)[0].split("#", 1)[0]
        if not clean.startswith(PREFIX):
            return str(Path(self.directory) / "__not_found__")
        return super().translate_path("/" + clean[len(PREFIX):])

    def send_head(self):
        path = Path(self.translate_path(self.path))
        if path.is_dir():
            path = path / "index.html"
        if not path.is_file():
            self.send_error(404)
            return None
        size = path.stat().st_size
        ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        start, end = 0, size - 1
        rng = self.headers.get("Range")
        if rng and rng.startswith("bytes="):
            a, _, b = rng[6:].partition("-")
            start = int(a) if a else max(0, size - int(b))
            end = int(b) if a and b else size - 1
            if start > end or start >= size:
                self.send_response(416); self.send_header("Content-Range", f"bytes */{size}"); self.end_headers()
                return None
            self.send_response(206); self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        else:
            self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        self.end_headers()
        f = open(path, "rb"); f.seek(start)
        self._remaining = end - start + 1
        return f

    def copyfile(self, source, outputfile):
        remaining = getattr(self, "_remaining", None)
        while remaining is None or remaining > 0:
            chunk = source.read(65536 if remaining is None else min(65536, remaining))
            if not chunk:
                break
            outputfile.write(chunk)
            if remaining is not None:
                remaining -= len(chunk)


def serve(directory: Path) -> None:
    directory = directory.resolve()
    if not (directory / "index.html").is_file():
        raise SystemExit(f"No staged site in {directory}; run the build command first")
    mimetypes.add_type("text/vtt", ".vtt"); mimetypes.add_type("application/x-subrip", ".srt")
    mimetypes.add_type("video/mp4", ".mp4"); mimetypes.add_type("text/css", ".css")
    handler = lambda *a, **k: RangeHandler(*a, directory=str(directory), **k)
    with socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler) as httpd:
        print(f"Showcase preview (static files only): http://127.0.0.1:{httpd.server_address[1]}{PREFIX}", flush=True)
        print("Press Ctrl+C to stop.", flush=True)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build"); b.add_argument("--output", type=Path, required=True)
    s = sub.add_parser("serve"); s.add_argument("--dir", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "build":
        print(json.dumps(build(ROOT / args.output if not args.output.is_absolute() else args.output), indent=1))
    else:
        serve(ROOT / args.dir if not args.dir.is_absolute() else args.dir)
