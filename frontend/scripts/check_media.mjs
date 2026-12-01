/**
 * Verify the published recording in a real browser (static files only, no application server).
 *
 * Checks: duration and size, decoding, seeking, playback — and that the mouse pointer and the
 * click indicators are actually VISIBLE IN THE EXPORTED VIDEO FILE:
 *  - pointer: at each moment the demo logged (pointer resting on an element, just before a clean
 *    screenshot), the video frame must differ strongly from the clean screenshot exactly where the
 *    pointer is, while a nearby control area must match (proves alignment and that the difference
 *    is the pointer, not a changed screen);
 *  - clicks: within 2 s after each logged click the magenta click marker must appear around the
 *    click point, and must not already be there just before the click.
 *
 *   npm run demo:media-check              verify docs/media
 *   npm run demo:media-check -- --dir artifacts/demo-preview
 *   npm run demo:watch                     serve docs/media/watch.html on a loopback port
 */
import assert from 'node:assert/strict'
import { once } from 'node:events'
import { createServer } from 'node:http'
import { mkdir, readFile, writeFile } from 'node:fs/promises'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium } from '@playwright/test'

const root = path.resolve(fileURLToPath(new URL('../..', import.meta.url)))
const args = process.argv.slice(2)
const dirIndex = args.indexOf('--dir')
const media = path.resolve(root, dirIndex >= 0 ? args[dirIndex + 1] : 'docs/media')
assert(!path.relative(root, media).startsWith('..'), 'Media directory must be inside the repository')
const types = { '.html': 'text/html', '.png': 'image/png', '.webm': 'video/webm', '.json': 'application/json', '.md': 'text/plain; charset=utf-8' }

const server = createServer(async (request, response) => {
  try {
    const file = path.resolve(media, '.' + decodeURIComponent(new URL(request.url, 'http://localhost').pathname))
    assert(!path.relative(media, file).startsWith('..'))
    const content = await readFile(file)
    const range = request.headers.range?.match(/^bytes=(\d+)-(\d*)$/)
    const start = range ? Number(range[1]) : 0
    const end = range && range[2] ? Math.min(Number(range[2]), content.length - 1) : content.length - 1
    if (start > end || start >= content.length) {
      response.writeHead(416, { 'Content-Range': `bytes */${content.length}` })
      return response.end()
    }
    const headers = { 'Content-Type': types[path.extname(file)] || 'application/octet-stream', 'Accept-Ranges': 'bytes', 'Content-Length': end - start + 1 }
    if (range) headers['Content-Range'] = `bytes ${start}-${end}/${content.length}`
    response.writeHead(range ? 206 : 200, headers)
    response.end(content.subarray(start, end + 1))
  } catch {
    response.writeHead(404)
    response.end('Not found')
  }
})
server.listen(0, '127.0.0.1')
await once(server, 'listening')
const base = `http://127.0.0.1:${server.address().port}`

if (args.includes('--serve')) {
  console.log(`WorkflowPilot recording: ${base}/watch.html`)
  console.log('Static portfolio media only (no application). Press Ctrl+C to stop.')
  await new Promise((resolve) => {
    process.once('SIGINT', resolve)
    process.once('SIGTERM', resolve)
  })
  server.close()
  server.closeAllConnections()
  process.exit(0)
}

const evidence = JSON.parse(await readFile(path.join(media, 'evidence.json'), 'utf8'))
assert(evidence.passed === true, 'evidence.json must describe a passing run')
const browser = await chromium.launch({ headless: true })
const outDir = path.join(root, 'artifacts/media-check')
await mkdir(outDir, { recursive: true })
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1100 } })
  await page.goto(`${base}/watch.html`)
  const video = page.locator('video')
  const metadata = await video.evaluate(
    (v) =>
      new Promise((resolve, reject) => {
        const read = () => resolve({ duration_seconds: v.duration, width: v.videoWidth, height: v.videoHeight })
        if (v.readyState >= 1) read()
        else {
          v.addEventListener('loadedmetadata', read, { once: true })
          v.addEventListener('error', () => reject(new Error('Video decode failed')), { once: true })
        }
      }),
  )
  assert(metadata.duration_seconds >= 90 && metadata.duration_seconds <= 120, `Duration ${metadata.duration_seconds}s outside 90–120 s`)
  assert.equal(metadata.width, evidence.viewport.width)
  assert.equal(metadata.height, evidence.viewport.height)

  // Seek + decode helper: returns after the frame at `t` is presented.
  await page.evaluate(() => {
    const v = document.querySelector('video')
    const canvas = document.createElement('canvas')
    canvas.width = v.videoWidth
    canvas.height = v.videoHeight
    const ctx = canvas.getContext('2d', { willReadFrequently: true })
    window.__seek = (t) =>
      new Promise((resolve, reject) => {
        v.addEventListener('seeked', () => (v.error ? reject(new Error('Seek decode failed')) : resolve(v.currentTime)), { once: true })
        v.currentTime = t
      })
    window.__frame = async (t) => {
      await window.__seek(t)
      ctx.drawImage(v, 0, 0)
      return ctx
    }
    window.__image = (src) =>
      new Promise((resolve, reject) => {
        const img = new Image()
        img.onload = () => {
          const c = document.createElement('canvas')
          c.width = img.width
          c.height = img.height
          const x = c.getContext('2d', { willReadFrequently: true })
          x.drawImage(img, 0, 0)
          resolve(x)
        }
        img.onerror = reject
        img.src = src
      })
    // Fraction of pixels in a box that differ strongly between two canvases.
    window.__diff = (a, b, x0, y0, w, h) => {
      const A = a.getImageData(x0, y0, w, h).data
      const B = b.getImageData(x0, y0, w, h).data
      let strong = 0
      for (let i = 0; i < A.length; i += 4) {
        const d = (Math.abs(A[i] - B[i]) + Math.abs(A[i + 1] - B[i + 1]) + Math.abs(A[i + 2] - B[i + 2])) / 3
        if (d > 60) strong++
      }
      return strong / (A.length / 4)
    }
    // Magenta click-marker pixels within `r` of (cx, cy).
    window.__magenta = (ctx, cx, cy, r) => {
      const x0 = Math.max(0, cx - r), y0 = Math.max(0, cy - r)
      const w = Math.min(ctx.canvas.width - x0, 2 * r), h = Math.min(ctx.canvas.height - y0, 2 * r)
      const d = ctx.getImageData(x0, y0, w, h).data
      let n = 0
      for (let i = 0; i < d.length; i += 4) if (d[i] > 190 && d[i + 1] < 140 && d[i + 2] > 110 && d[i] - d[i + 1] > 90) n++
      return n
    }
  })

  for (const seconds of [1, metadata.duration_seconds / 2, metadata.duration_seconds - 1]) {
    const reached = await page.evaluate((t) => window.__seek(t), seconds)
    assert(Math.abs(reached - seconds) < 0.1, `Seek must reach ${seconds}s`)
  }
  const before = await video.evaluate((v) => v.currentTime)
  await video.evaluate(async (v) => {
    v.muted = true
    await v.play()
  })
  await page.waitForFunction((b) => document.querySelector('video').currentTime > b + 0.3, before, { timeout: 5000 })
  await video.evaluate((v) => v.pause())

  // ---- pointer visible in the exported video ----
  const pointer = []
  for (const s of evidence.cursor_samples) {
    const result = await page.evaluate(
      async ({ s }) => {
        const shot = await window.__image(s.screenshot)
        let best = { at: 0, pointer: 0, control: 1 }
        // Allow for a small encode/timing offset: probe a short window, keep the clearest frame.
        for (const dt of [0, -0.2, 0.15, -0.4]) {
          const t = Math.max(0, s.video_seconds + dt)
          const frame = await window.__frame(t)
          const p = window.__diff(frame, shot, s.x - 4, s.y - 4, 26, 34)
          const c = window.__diff(frame, shot, Math.max(0, s.x - 90), Math.max(0, s.y - 70), 26, 34)
          if (p - c > best.pointer - best.control) best = { at: t, pointer: p, control: c }
        }
        return best
      },
      { s },
    )
    pointer.push({ screenshot: s.screenshot, x: s.x, y: s.y, video_seconds: Number(result.at.toFixed(2)), pointer_diff: Number(result.pointer.toFixed(3)), control_diff: Number(result.control.toFixed(3)) })
    // Save a crop of the decoded video frame for human review.
    const png = await page.evaluate(({ s, at }) => window.__frame(at).then((ctx) => {
      const c = document.createElement('canvas'); c.width = 220; c.height = 160
      c.getContext('2d').drawImage(ctx.canvas, Math.max(0, s.x - 110), Math.max(0, s.y - 80), 220, 160, 0, 0, 220, 160)
      return c.toDataURL('image/png').split(',')[1]
    }), { s, at: result.at })
    await writeFile(path.join(outDir, `pointer-${s.screenshot}`), Buffer.from(png, 'base64'))
  }
  const pointerOk = pointer.filter((p) => p.pointer_diff >= 0.06 && p.control_diff <= 0.03)
  assert(pointer.length >= 5, 'Not enough pointer samples recorded')
  assert.equal(pointerOk.length, pointer.length, `Pointer not visible at: ${JSON.stringify(pointer.filter((p) => !pointerOk.includes(p)))}`)

  // ---- click indicators visible in the exported video ----
  const clicks = []
  for (const c of evidence.click_samples) {
    const r = await page.evaluate(async ({ c }) => {
      const pre = window.__magenta(await window.__frame(Math.max(0, c.video_seconds_before_click - 0.35)), c.x, c.y, 44)
      let best = 0, at = null
      for (let dt = 0.1; dt <= 2.0; dt += 0.1) {
        const n = window.__magenta(await window.__frame(c.video_seconds_before_click + dt), c.x, c.y, 44)
        if (n > best) { best = n; at = c.video_seconds_before_click + dt }
      }
      return { pre, best, at }
    }, { c })
    clicks.push({ label: c.label, x: c.x, y: c.y, marker_pixels_before: r.pre, marker_pixels_after: r.best, seen_at_seconds: r.at && Number(r.at.toFixed(2)) })
  }
  const clicksOk = clicks.filter((c) => c.marker_pixels_after >= 40 && c.marker_pixels_after > 3 * c.marker_pixels_before)
  assert(clicks.length >= 10, 'Not enough click samples recorded')
  assert.equal(clicksOk.length, clicks.length, `Click marker not visible for: ${JSON.stringify(clicks.filter((c) => !clicksOk.includes(c)))}`)

  await page.screenshot({ path: path.join(outDir, 'player.png') })
  const result = {
    passed: true,
    checked_at: new Date().toISOString(),
    file: 'demo.webm',
    ...metadata,
    seek_and_playback_verified: true,
    pointer_visible_in_video: { samples: pointer.length, visible: pointerOk.length, details: pointer },
    click_markers_visible_in_video: { samples: clicks.length, visible: clicksOk.length, details: clicks },
    method:
      'Chromium decodes demo.webm; frames are compared with the clean screenshots (pointer) and scanned for the magenta click marker (clicks). ' +
      'Thresholds: pointer region ≥6% strongly different pixels with control region ≤3%; ≥40 marker pixels after each click and >3× the count just before it.',
  }
  await writeFile(path.join(outDir, 'evidence.json'), JSON.stringify(result, null, 2) + '\n')
  await writeFile(path.join(media, 'media-check.json'), JSON.stringify(result, null, 2) + '\n')
  console.log(`PASS duration ${metadata.duration_seconds.toFixed(1)} s, ${metadata.width}x${metadata.height}, seek + playback`)
  console.log(`PASS pointer visible in ${pointerOk.length}/${pointer.length} sampled video frames`)
  console.log(`PASS click marker visible for ${clicksOk.length}/${clicks.length} clicks`)
} finally {
  await browser.close()
  server.close()
  server.closeAllConnections()
}
