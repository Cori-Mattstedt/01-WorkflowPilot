/**
 * WorkflowPilot portfolio demonstration — a real, assertion-backed browser run.
 *
 * - Starts the REAL application in a child process on a reserved loopback port with a NEW SQLite
 *   database under artifacts/demo/<run-id>/ (backend/scripts/demo_server.py). Your own database
 *   (backend/data/workflowpilot.db) is never opened; its SHA-256 is checked before and after.
 * - Requires a running local Ollama with the configured model. Extraction is genuine local
 *   inference through the app's normal code path — nothing is mocked, replayed or pre-recorded.
 * - Drives the existing UI with Playwright and checks every outcome against the app's own API.
 * - Recording decorations (pointer, click markers, highlights, captions) use Playwright's
 *   supported page.screencast API. They are not part of the application and are hidden for the
 *   screenshots, which therefore show the plain application.
 * - Publishes video, screenshots and evidence to docs/media/ ONLY after every assertion passed.
 *
 *   npm run demo            paced ~110 s recording → docs/media/
 *   npm run demo:check      same flow and assertions, no video/pacing → artifacts/demo-check/
 */
import assert from 'node:assert/strict'
import { execFileSync, spawn } from 'node:child_process'
import { createHash, randomUUID } from 'node:crypto'
import { once } from 'node:events'
import { existsSync } from 'node:fs'
import { copyFile, mkdir, readdir, readFile, stat, writeFile } from 'node:fs/promises'
import os from 'node:os'
import path from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'
import { fileURLToPath } from 'node:url'
import { chromium, expect } from '@playwright/test'

const root = path.resolve(fileURLToPath(new URL('../..', import.meta.url)))
const args = process.argv.slice(2)
const quick = args.includes('--quick')
const videoEnabled = !quick && !args.includes('--no-video')
const decorate = !quick
const outputIndex = args.indexOf('--output')
if (outputIndex >= 0 && !args[outputIndex + 1]) throw new Error('--output requires a directory')
const output = path.resolve(root, outputIndex >= 0 ? args[outputIndex + 1] : quick ? 'artifacts/demo-check' : 'docs/media')
assert(
  ['docs/media', 'artifacts'].some((dir) => {
    const rel = path.relative(path.resolve(root, dir), output)
    return rel === '' || (!rel.startsWith('..') && !path.isAbsolute(rel))
  }),
  'Output must stay under docs/media or artifacts',
)
assert(existsSync(path.join(root, 'frontend/dist/index.html')), 'Run the frontend build before the demonstration')

const VIEWPORT = { width: 1280, height: 800 }
const REQUEST_ID = 'REQ-1002'
const REQUEST_SUBJECT = /Quote request: 25 laptops/
const ADDED_ACTION = 'Confirm preferred laptop model with Marcus'
const OWNER_DB = path.join(root, 'backend/data/workflowpilot.db')

const runId = `${new Date().toISOString().replaceAll(/[:.]/g, '-')}-${randomUUID().slice(0, 8)}`
const runDir = path.join(root, 'artifacts/demo', runId)
await mkdir(path.join(runDir, 'screenshots'), { recursive: true })

const evidence = {
  run_id: runId,
  recorded_at: new Date().toISOString(),
  mode: quick ? 'verification (no video, no pacing)' : 'paced demonstration',
  browser: 'Playwright Chromium',
  viewport: VIEWPORT,
  video_recorded: videoEnabled,
  real_vs_simulated:
    'Real: local Ollama inference, schema validation, FastAPI, SQLite, React UI, browser interactions. ' +
    'Simulated: the bundled mock CRM/ticketing API (including its controlled outage switch). Data: fictional 19-AI-89 sample requests.',
  recording_decorations:
    'Pointer animation, click markers, element highlights, captions and chapter cards come from Playwright page.screencast; ' +
    'they are not part of the application and are hidden in screenshots.',
  steps: [],
  screenshots: [],
  cursor_samples: [],
  click_samples: [],
  privacy_checks: [],
}

// ---------- small helpers ----------

const sha256 = async (file) => createHash('sha256').update(await readFile(file)).digest('hex')
const ownerDbBefore = existsSync(OWNER_DB) ? await sha256(OWNER_DB) : null

const python = process.env.WORKFLOWPILOT_PYTHON ||
  (existsSync(path.join(root, 'backend/.venv/Scripts/python.exe'))
    ? path.join(root, 'backend/.venv/Scripts/python.exe')
    : existsSync(path.join(root, 'backend/.venv/bin/python'))
      ? path.join(root, 'backend/.venv/bin/python')
      : 'python')
const child = spawn(python, ['-u', path.join(root, 'backend/scripts/demo_server.py'), '--database', path.join(runDir, 'workflowpilot-demo.db')], {
  cwd: path.join(root, 'backend'),
  windowsHide: true,
  stdio: ['ignore', 'pipe', 'pipe'],
})
let serverLog = ''
child.stdout.on('data', (b) => (serverLog += b.toString()))
child.stderr.on('data', (b) => (serverLog += b.toString()))
const exited = once(child, 'exit').catch(() => undefined)
let spawnError
child.once('error', (e) => (spawnError = e))

let browser, context, page, baseURL, storyStart, recordStart
const pageErrors = []
const consoleErrors = []

async function until(read, predicate, label, timeout = 30000) {
  let value
  await expect.poll(async () => predicate((value = await read())), { message: label, timeout, intervals: [100, 250, 500] }).toBe(true)
  return value
}
async function get(route) {
  const r = await context.request.get(`${baseURL}${route}`)
  assert.equal(r.status(), 200, `GET ${route}: ${r.status()}`)
  return r.json()
}
const elapsed = () => Number(((performance.now() - storyStart) / 1000).toFixed(2))
const videoTime = () => Number(((performance.now() - recordStart) / 1000).toFixed(2))
function note(name, details = {}) {
  evidence.steps.push({ name, elapsed_seconds: elapsed(), ...details })
  console.log(`PASS ${name}`)
}
/** Wait until the story clock reaches `seconds` (absolute target), so pacing is deliberate. */
async function pace(seconds) {
  if (!quick) await delay(Math.max(0, seconds * 1000 - (performance.now() - storyStart)))
}
/** Like pace(), but measured from the end of live inference (its duration varies per run). */
let aiDone
async function paceAfterAi(seconds) {
  if (!quick) await delay(Math.max(0, seconds * 1000 - (performance.now() - aiDone)))
}
/** Reading pause (presentation only). */
async function dwell(ms) {
  if (!quick) await delay(ms)
}

// ---------- recording decorations (Playwright screencast API; not part of the app) ----------

const ACTIONS = {
  cursor: 'pointer',
  duration: 900,
  style: {
    point:
      'width:46px;height:46px;border-radius:50%;border:4px solid #ff2d9b;background:rgba(255,45,155,.20);box-shadow:0 0 0 6px rgba(255,45,155,.18)',
    highlight: 'outline:3px solid rgba(255,45,155,.95);outline-offset:4px;border-radius:8px;background:rgba(255,45,155,.06)',
    title: 'display:none',
  },
}
const MODES = {
  user: ['USER ACTION', '#2f5fd0'],
  ai: ['LIVE AI INFERENCE', '#c27a00'],
  sim: ['SIMULATED CRM', '#b4471f'],
  ok: ['VERIFIED RESULT', '#1d8a4c'],
  info: ['WORKFLOWPILOT', '#17304f'],
}
let captionHandle, frameHandle
const esc = (s) => s.replace(/[&<>]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' })[c])
/** Lower-third caption. `beside: true` moves it into the free space right of a centred dialog. */
async function caption(mode, text, sub = '', { beside = false } = {}) {
  if (!decorate) return
  await captionHandle?.dispose?.()
  const [label, color] = MODES[mode]
  const place = beside
    ? 'right:18px;bottom:18px;max-width:330px;flex-direction:column;align-items:flex-start;'
    : 'left:calc(240px + (100vw - 240px)/2);bottom:18px;transform:translateX(-50%);max-width:min(860px, calc(100vw - 280px));align-items:center;'
  captionHandle = await page.screencast.showOverlay(`
    <div style="position:fixed;${place}display:flex;gap:10px;
      background:rgba(12,22,38,.92);color:#fff;padding:10px 16px 10px 10px;border-radius:12px;
      box-shadow:0 10px 30px rgba(0,0,0,.28);font:500 15px/1.35 'Segoe UI',system-ui,sans-serif;pointer-events:none">
      <span style="flex:none;background:${color};color:#fff;font:700 11px/1 'Segoe UI',system-ui,sans-serif;
        letter-spacing:.08em;padding:7px 9px;border-radius:7px">${label}</span>
      <span><b style="font-weight:650">${esc(text)}</b>${sub ? `<br><span style="color:#c9d4e3;font-size:13px">${esc(sub)}</span>` : ''}</span>
    </div>`)
}
/** Amber frame + banner while the app waits for genuine local inference. */
async function aiWaitFrame(model) {
  if (!decorate) return
  frameHandle = await page.screencast.showOverlay(`
    <div style="position:fixed;inset:0;border:6px solid rgba(232,152,0,.9);pointer-events:none;
      box-shadow:inset 0 0 40px rgba(232,152,0,.25)"></div>
    <div style="position:fixed;top:10px;left:50%;transform:translateX(-50%);background:#e89800;color:#1b1300;
      font:700 13px/1 'Segoe UI',system-ui,sans-serif;letter-spacing:.06em;padding:9px 14px;border-radius:999px;
      box-shadow:0 6px 18px rgba(0,0,0,.2);pointer-events:none">
      ⏳ WAITING FOR LOCAL OLLAMA · ${esc(model)} · LIVE, NOT PRE-RECORDED</div>`)
}
async function endAiWaitFrame() {
  await frameHandle?.dispose?.()
  frameHandle = undefined
}
async function chapter(title, description, ms) {
  if (!decorate) return
  const started = performance.now()
  await page.screencast.showChapter(title, { description, duration: ms })
  await delay(Math.max(0, ms - (performance.now() - started)))
}

/** Smoothly bring an element to the middle of its scroll area, then point at it (highlighted). */
async function focusOn(locator, ms = 1200) {
  await locator.evaluate((el, behavior) => el.scrollIntoView({ block: 'center', behavior }), quick ? 'auto' : 'smooth')
  await dwell(450)
  await locator.hover()
  await dwell(ms)
}
async function centerOf(locator) {
  const box = await locator.boundingBox()
  assert(box, 'element must be visible')
  return { x: Math.round(box.x + box.width / 2), y: Math.round(box.y + box.height / 2) }
}
/** Click through the UI; for the video, remember where/when the click marker must appear. */
async function click(locator, label) {
  await locator.evaluate((el) => el.scrollIntoView({ block: 'center', behavior: 'auto' }))
  const at = await centerOf(locator)
  const t = recordStart ? videoTime() : null
  await locator.click()
  if (videoEnabled) evidence.click_samples.push({ label, video_seconds_before_click: t, x: at.x, y: at.y })
}
async function clickAndWait(locator, label, route, method = 'POST') {
  const pending = page.waitForResponse(
    (r) => new URL(r.url()).pathname === route && r.request().method() === method,
    { timeout: 240000 },
  )
  await click(locator, label)
  const response = await pending
  return { status: response.status(), body: await response.json().catch(() => null) }
}

/**
 * Genuine application screenshot: decorations hidden, then restored. Also records a cursor sample
 * for the video check: the pointer is stationary at `pointer` just before decorations are hidden.
 */
async function shot(name, pointer) {
  const emails = await assertNoPersonalData(name)
  evidence.privacy_checks.push({ screen: name, fictional_emails_visible: emails, personal_identifiers_found: 0 })
  if (decorate) {
    const pointerAt = pointer ? await centerOf(pointer) : null
    const t = videoTime()
    await page.screencast.hideOverlays()
    await page.screencast.hideActions()
    await delay(150)
    await page.screenshot({ path: path.join(runDir, 'screenshots', `${name}.png`), animations: 'disabled' })
    if (pointerAt && videoEnabled)
      evidence.cursor_samples.push({ screenshot: `${name}.png`, video_seconds: Math.max(0, t - 0.25), x: pointerAt.x, y: pointerAt.y })
    await page.screencast.showOverlays()
    await page.screencast.showActions(ACTIONS)
  } else {
    await page.screenshot({ path: path.join(runDir, 'screenshots', `${name}.png`), animations: 'disabled' })
  }
  evidence.screenshots.push(`${name}.png`)
}

/** No personal data on screen: fictional .example/.test addresses only, no local user identifiers. */
const forbidden = [os.userInfo().username, os.homedir().replaceAll('\\', '/')]
try {
  const gitEmail = execFileSync('git', ['config', 'user.email'], { cwd: root, encoding: 'utf8' }).trim()
  if (gitEmail) forbidden.push(gitEmail)
} catch {}
async function assertNoPersonalData(where) {
  const text = await page.evaluate(() => document.body.innerText)
  for (const value of forbidden.filter((v) => v && v.length > 2))
    assert(!text.toLowerCase().includes(value.toLowerCase()), `Personal identifier visible on screen (${where})`)
  const emails = text.match(/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/g) ?? []
  for (const email of emails) assert(/\.(example|test)$/i.test(email), `Non-fictional email on screen: ${email} (${where})`)
  return emails.length
}

async function encoderPath() {
  let directory = path.dirname(chromium.executablePath())
  for (let depth = 0; depth < 8; depth++) {
    const entries = await readdir(directory, { withFileTypes: true })
    const folders = entries
      .filter((e) => e.isDirectory() && /^ffmpeg-\d+$/.test(e.name))
      .sort((a, b) => b.name.localeCompare(a.name, undefined, { numeric: true }))
    for (const folder of folders) {
      const binary = (await readdir(path.join(directory, folder.name))).find((n) => /^ffmpeg(?:-|\.|$)/.test(n))
      if (binary) return path.join(directory, folder.name, binary)
    }
    const parent = path.dirname(directory)
    if (parent === directory) break
    directory = parent
  }
  throw new Error('Playwright FFmpeg was not found; run npx playwright install chromium')
}
async function compact(recording, destination) {
  const proc = spawn(await encoderPath(), ['-hide_banner', '-loglevel', 'error', '-y', '-i', recording, '-an',
    '-c:v', 'libvpx-vp9', '-b:v', '0', '-crf', '33', '-row-mt', '1', '-cpu-used', '4', '-map_metadata', '-1', destination],
    { windowsHide: true, stdio: ['ignore', 'ignore', 'pipe'] })
  let errors = ''
  proc.stderr.on('data', (b) => (errors += b))
  const [code] = await once(proc, 'exit')
  assert.equal(code, 0, `Video encoding failed: ${errors}`)
}
async function sourceFingerprint() {
  const files = ['frontend/package-lock.json', 'backend/requirements.txt']
  const collect = async (dir) => {
    for (const entry of await readdir(path.join(root, dir), { withFileTypes: true })) {
      const name = `${dir}/${entry.name}`
      if (entry.isDirectory()) {
        if (!['__pycache__', 'test'].includes(entry.name)) await collect(name)
      } else if (/\.(py|ts|tsx|css)$/.test(name) && !name.includes('.test.')) files.push(name)
    }
  }
  await collect('backend/app')
  await collect('frontend/src')
  const hash = createHash('sha256')
  for (const name of files.sort()) hash.update(name).update(await readFile(path.join(root, name)))
  return hash.digest('hex')
}

// ---------- the demonstration ----------

try {
  baseURL = await until(
    async () => {
      if (spawnError) throw spawnError
      if (child.exitCode !== null) throw new Error(`Isolated server exited:\n${serverLog}`)
      return serverLog.match(/WORKFLOWPILOT_DEMO_URL=(http:\/\/127\.0\.0\.1:\d+)/)?.[1]
    },
    Boolean,
    'Isolated server must reserve its own port',
    20000,
  )
  const model = serverLog.match(/WORKFLOWPILOT_DEMO_MODEL=(\S+)/)[1]
  const ollama = serverLog.match(/WORKFLOWPILOT_DEMO_OLLAMA=(\S+)/)[1]
  evidence.model = model

  // Ollama preflight: reachable, model installed, model loaded (warm-up is not recorded or stored).
  let tags
  try {
    tags = await (await fetch(`${ollama}/api/tags`)).json()
  } catch {
    throw new Error(`Ollama is not reachable at ${ollama}. Start it with "ollama serve" and retry.`)
  }
  assert(tags.models?.some((m) => m.name === model), `Ollama model ${model} is not installed. Run: ollama pull ${model}`)
  const warm = await fetch(`${ollama}/api/generate`, { method: 'POST', body: JSON.stringify({ model, prompt: '', keep_alive: '15m' }) })
  assert(warm.ok, `Could not load ${model} in Ollama (${warm.status})`)
  const loaded = await (await fetch(`${ollama}/api/ps`)).json()
  assert(loaded.models?.some((m) => m.name === model), `${model} did not load`)
  evidence.ollama = { base_url: ollama, model, installed: true, loaded_before_recording: true }

  browser = await chromium.launch({ headless: !args.includes('--headed') })
  context = await browser.newContext({ viewport: VIEWPORT, deviceScaleFactor: 1, locale: 'en-US', timezoneId: 'America/New_York' })
  await until(async () => (await context.request.get(`${baseURL}/api/health`).catch(() => null))?.ok() ?? false, Boolean, 'App must be healthy')
  const health = await get('/api/health')
  assert(health.ai.reachable && health.ai.model_available, 'The app must see Ollama and the model')
  assert(health.crm.simulated === true, 'The CRM must be the simulated mock')
  page = await context.newPage()
  page.setDefaultTimeout(20000)
  page.on('pageerror', (e) => pageErrors.push(e.message))
  page.on('console', (m) => m.type() === 'error' && consoleErrors.push(m.text()))
  await page.goto(baseURL)
  await expect(page.getByRole('heading', { name: 'Request inbox' })).toBeVisible()
  await expect(page.getByText('Local AI').first()).toBeVisible()
  const requests = await get('/api/requests')
  assert.equal(requests.length, 18)
  assert(requests.every((r) => r.status === 'new'), 'Fresh isolated database expected')

  evidence.source_commit = execFileSync('git', ['rev-parse', 'HEAD'], { cwd: root, encoding: 'utf8' }).trim()
  evidence.source_tree_clean = execFileSync('git', ['status', '--porcelain'], { cwd: root, encoding: 'utf8' }).trim() === ''
  evidence.source_fingerprint_sha256 = await sourceFingerprint()

  const nav = (name) => page.getByRole('navigation', { name: 'Main navigation' }).getByRole('button', { name })
  const rawVideo = path.join(runDir, 'raw.webm')
  if (videoEnabled) await page.screencast.start({ path: rawVideo, size: VIEWPORT })
  recordStart = performance.now()
  if (decorate) await page.screencast.showActions(ACTIONS)
  storyStart = performance.now()

  // Scene 0 — title card
  await chapter('WorkflowPilot', 'AI-assisted request intake with a human approval gate · real local Ollama inference · simulated CRM · fictional data', 3200)

  // Scene 1 — inbox overview
  await caption('info', '18 fictional customer requests wait in the inbox', 'Local AI is real (Ollama on this machine); the CRM/ticketing system is simulated')
  await focusOn(page.locator('.demo-banner'), 1300)
  await focusOn(page.getByRole('navigation', { name: 'Main navigation' }).locator('.system'), 1500)
  await shot('01-inbox', page.getByRole('navigation', { name: 'Main navigation' }).locator('.system'))
  note('fresh isolated inbox', { requests: 18, all_new: true, ai_reachable: true, crm_simulated: true })
  await pace(9)

  // Scene 2 — arm a controlled CRM failure (simulated)
  await caption('sim', 'Prepare a controlled failure', 'The simulated CRM is switched to answer HTTP 503, to show safe failure handling later')
  await click(nav('Mock CRM'), 'nav Mock CRM')
  const outage = page.getByLabel(/Simulate CRM outage/)
  await focusOn(page.locator('.callout'), 900)
  await click(outage, 'enable outage')
  await expect(outage).toBeChecked()
  assert.equal((await get('/api/health')).crm.outage, true)
  note('simulated CRM outage enabled through the UI', { outage: true })
  await dwell(900)
  await pace(17)

  // Scene 3 — open a fictional request
  await caption('user', 'Open an incoming request', 'Fictional email: a customer asks for a quote for 25 laptops, with two dates in the text')
  await click(nav(/Inbox/), 'nav Inbox')
  await click(page.getByRole('button', { name: REQUEST_SUBJECT }), 'open REQ-1002')
  const message = page.locator('.message-body')
  await expect(message).toContainText('25 laptops')
  await focusOn(message, 2200)
  await pace(24)

  // Scene 4 — genuine local inference
  await caption('ai', `Live extraction by the local model ${model}`, 'The app waits for real Ollama inference; the result is schema-validated before anyone sees it')
  const runButton = page.getByRole('button', { name: 'Run AI extraction' })
  await runButton.evaluate((el) => el.scrollIntoView({ block: 'center' }))
  const pendingExtraction = page.waitForResponse((r) => new URL(r.url()).pathname === `/api/requests/${REQUEST_ID}/extract`, { timeout: 240000 })
  const inferenceStarted = new Date().toISOString()
  await click(runButton, 'Run AI extraction')
  await aiWaitFrame(model)
  await expect(page.getByRole('button', { name: /Running model/ })).toBeVisible()
  const extractionResponse = await pendingExtraction
  await endAiWaitFrame()
  aiDone = performance.now()
  assert.equal(extractionResponse.status(), 200)
  let detail = await get(`/api/requests/${REQUEST_ID}`)
  assert.equal(detail.status, 'needs_review', 'Extraction must produce a schema-valid result')
  const ext = detail.extraction
  assert(ext.valid && ext.engine === `ollama:${model}`, `Engine must be the real Ollama model, got ${ext.engine}`)
  assert(ext.raw_output && ext.raw_output.length > 50, 'Raw model output must be stored')
  assert(ext.created_at >= inferenceStarted.slice(0, 19), 'Extraction must have happened during this run')
  const audit1 = await get(`/api/audit?request_id=${REQUEST_ID}`)
  assert(audit1.some((e) => e.event_type === 'extraction.succeeded' && e.actor === 'ai'))
  note('genuine local AI extraction', {
    engine: ext.engine,
    attempts: ext.attempts,
    duration_ms: ext.duration_ms,
    raw_output_sha256: createHash('sha256').update(ext.raw_output).digest('hex'),
    extracted: ext.data,
    suggested_due_date: ext.suggested_due_date,
  })
  evidence.extraction_raw_output = ext.raw_output

  // Scene 5 — review what the model extracted
  await caption('ok', `Schema-valid result in ${(ext.duration_ms / 1000).toFixed(1)} s — shown as a suggestion, not a decision`,
    `Customer, type, urgency, key dates, actions and ${ext.data.missing_details.length} missing detail(s); the header says “AI suggestion”`)
  await expect(page.getByText('AI suggestion', { exact: true })).toBeVisible()
  await focusOn(page.locator('.detail-meta'), 1400)
  await focusOn(page.locator('.review .confidence'), 1200)
  await shot('02-ai-extraction', page.locator('.review .confidence'))
  await focusOn(page.locator('.field', { hasText: 'Key dates' }), 1500)
  await focusOn(page.getByLabel(/Task due date/), 1500)
  await focusOn(page.getByLabel(/Missing details/), 1400)
  await paceAfterAi(7)

  // Scene 6 — human correction of the AI recommendation
  const urgency = page.getByLabel(/Urgency/)
  const aiUrgency = await urgency.inputValue()
  const correctUrgency = aiUrgency !== 'medium'
  await caption('user', correctUrgency ? 'Human correction: urgency → Medium, plus a follow-up action' : 'Human correction: add a follow-up action',
    correctUrgency ? 'Policy: a deadline more than 3 days away is Medium. Every change is marked EDITED and audited.' : 'Every change is marked EDITED and recorded in the audit log')
  if (correctUrgency) {
    await focusOn(urgency, 500)
    await urgency.selectOption('medium')
    await dwell(900)
  }
  const dueField = page.getByLabel(/Task due date/)
  const dueSetByReviewer = (await dueField.inputValue()) === ''
  if (dueSetByReviewer) {
    await focusOn(dueField, 400)
    await dueField.fill('2026-12-09')
  }
  const actions = page.getByLabel(/Required actions/)
  await focusOn(actions, 400)
  await click(actions, 'focus required actions')
  await actions.press('Control+End')
  await actions.pressSequentially(`\n${ADDED_ACTION}`, { delay: quick ? 0 : 45 })
  await dwell(700)
  await expect(page.getByText('edited', { exact: true }).first()).toBeVisible()
  await focusOn(page.locator('.review .actions .grow'), 1300)
  await paceAfterAi(18)

  // Scene 7 — server-built approval preview
  await caption('user', 'Approve opens a server-built preview of the exact CRM payload', 'Nothing is sent yet. Confirm submits exactly this previewed snapshot.', { beside: true })
  const preview = await clickAndWait(page.getByRole('button', { name: /Approve & create task/ }), 'Approve', `/api/requests/${REQUEST_ID}/preview-task`)
  assert.equal(preview.status, 200)
  const dialog = page.getByRole('dialog')
  await expect(dialog).toBeVisible()
  if (correctUrgency) await expect(dialog.getByText('Medium', { exact: true })).toBeVisible()
  await expect(dialog.getByText(ADDED_ACTION)).toBeVisible()
  await focusOn(dialog.locator('.preview-text'), 1500)
  await focusOn(dialog.locator('dd', { hasText: ADDED_ACTION }), 1200)
  await shot('03-approval-preview', dialog.locator('dd', { hasText: ADDED_ACTION }))
  await paceAfterAi(27)

  // Scene 8 — explicit confirmation meets the simulated outage
  await caption('sim', 'Confirm — while the simulated CRM is down (HTTP 503)', 'Explicit human approval is required for any CRM write', { beside: true })
  await dwell(900)
  const confirm = await clickAndWait(dialog.getByRole('button', { name: 'Confirm & create task' }), 'Confirm & create task', `/api/requests/${REQUEST_ID}/approve`)
  assert.equal(confirm.status, 200)
  assert.equal(confirm.body.status, 'action_failed')
  assert.match(confirm.body.action.last_error, /503/)
  assert.deepEqual(confirm.body.action.payload, preview.body.payload, 'Submitted payload must equal the preview')
  assert.equal((await get('/mock-crm/api/v1/tasks')).length, 0)
  await expect(page.getByText('CRM action failed')).toBeVisible()
  await caption('sim', 'CRM answered 503: approval saved, nothing created', 'A safe retry is offered with the same idempotency key, so it can never duplicate the task')
  await focusOn(page.locator('.card.outcome .error-text'), 1600)
  await shot('04-crm-outage', page.locator('.card.outcome .error-text'))
  note('explicit approval during simulated outage', {
    status: 'action_failed',
    error: confirm.body.action.last_error,
    idempotency_key: confirm.body.action.idempotency_key,
    preview_equals_submitted_payload: true,
    crm_tasks: 0,
  })
  await paceAfterAi(36)

  // Scene 9 — restore the simulated CRM
  await caption('sim', 'Restore the simulated CRM', 'No task exists yet — the failed call created nothing')
  await click(nav('Mock CRM'), 'nav Mock CRM')
  await click(page.getByLabel(/Simulate CRM outage/), 'disable outage')
  await expect(page.getByLabel(/Simulate CRM outage/)).not.toBeChecked()
  await dwell(1000)
  await paceAfterAi(42)

  // Scene 10 — safe retry
  await caption('user', 'Retry the CRM action', 'Same idempotency key, so a retry can never create a duplicate task')
  await click(nav(/Inbox/), 'nav Inbox')
  const retry = await clickAndWait(page.getByRole('button', { name: 'Retry CRM action' }), 'Retry CRM action', `/api/requests/${REQUEST_ID}/retry-action`)
  assert.equal(retry.status, 200)
  assert.equal(retry.body.status, 'completed')
  const taskId = retry.body.action.external_id
  assert.match(taskId, /^TCK-\d+$/)
  const tasks = await get('/mock-crm/api/v1/tasks')
  assert.equal(tasks.length, 1)
  assert.equal(tasks[0].id, taskId)
  assert.deepEqual(retry.body.action.payload, preview.body.payload)
  assert.equal(retry.body.action.idempotency_key, confirm.body.action.idempotency_key)
  await expect(page.getByRole('heading', { name: `CRM task ${taskId} created` })).toBeVisible()
  await expect(page.getByText('Human-approved', { exact: true })).toBeVisible()
  detail = await get(`/api/requests/${REQUEST_ID}`)
  assert.equal(detail.classification_source, 'human')
  if (correctUrgency) assert.equal(detail.urgency, 'medium')
  await caption('ok', `CRM task ${taskId} created exactly once`, 'The header now shows the human-approved values; all four workflow steps are complete')
  await focusOn(page.locator('.card.outcome h3'), 1300)
  await focusOn(page.locator('.detail-meta'), 1500)
  await shot('05-completed', page.locator('.detail-meta'))
  note('safe retry created exactly one task', {
    task_id: taskId,
    attempts: retry.body.action.attempts,
    crm_tasks: tasks.length,
    priority: tasks[0].priority,
    due_date: tasks[0].due_date,
    corrected_fields: detail.review.corrected_fields,
    classification_source: detail.classification_source,
  })
  await paceAfterAi(53)

  // Scene 11 — audit trail with the explicit approval
  await caption('user', 'Every step is in the audit log', 'Filter to this request and open the human approval record')
  await click(nav('Audit log'), 'nav Audit log')
  const filter = page.getByLabel('Filter audit events')
  await click(filter, 'audit filter')
  await filter.pressSequentially(REQUEST_ID, { delay: quick ? 0 : 60 })
  const approvedRow = page.getByRole('button', { name: /review\.approved/ })
  await click(approvedRow, 'expand review.approved')
  const details = page.locator('.details-row pre')
  await expect(details).toContainText('"confirmed": true')
  await caption('ok', 'Audit record: explicit human confirmation, corrections and the exact approved payload', 'Also recorded: the AI extraction, the 503 failure, the retry and the created task')
  await focusOn(details, 2600)
  await shot('06-audit-approval', details)
  const audit = await get(`/api/audit?request_id=${REQUEST_ID}`)
  const types = audit.map((e) => e.event_type).reverse()
  for (const t of ['extraction.started', 'extraction.succeeded', 'review.approved', 'crm.call_failed', 'action.retry_requested', 'crm.task_created'])
    assert(types.includes(t), `Audit must contain ${t}`)
  const approval = audit.find((e) => e.event_type === 'review.approved')
  assert.equal(approval.actor, 'user')
  assert.equal(approval.details.confirmed, true)
  assert.deepEqual(approval.details.approved_payload, preview.body.payload)
  note('audit history verified', { events: types, approval_confirmed: true, approval_payload_equals_preview: true })
  await paceAfterAi(63)

  // Scene 12 — the created task in the simulated CRM
  await caption('ok', `${taskId} in the simulated CRM: human-approved priority, due date and checklist`, 'Real: local AI, validation, approval gate, SQLite, audit log · Simulated: the CRM')
  await click(nav('Mock CRM'), 'nav Mock CRM')
  const card = page.locator('.task', { hasText: taskId })
  await expect(card).toBeVisible()
  await expect(card).toContainText(ADDED_ACTION)
  await focusOn(card, 2400)
  await shot('07-crm-task', card)
  const emailsSeen = await assertNoPersonalData('final view')
  note('task visible in simulated CRM', { task_id: taskId, fictional_emails_on_screen: emailsSeen })
  await paceAfterAi(69)
  await captionHandle?.dispose?.()
  await chapter('Verified end to end', 'Live local inference → human correction → server-built preview → explicit approval → safe retry → one CRM task → full audit trail', 3400)

  // ---------- finish ----------
  assert.equal(pageErrors.length, 0, `Browser exceptions: ${pageErrors.join('; ')}`)
  evidence.duration_seconds = elapsed()
  evidence.browser_exceptions = pageErrors
  evidence.browser_console_errors = consoleErrors
  if (videoEnabled) await page.screencast.stop()
  await context.close()
  context = undefined

  const ownerDbAfter = existsSync(OWNER_DB) ? await sha256(OWNER_DB) : null
  assert.equal(ownerDbAfter, ownerDbBefore, 'The owner database must be unchanged')
  evidence.owner_database = { path: 'backend/data/workflowpilot.db', sha256_before: ownerDbBefore, sha256_after: ownerDbAfter, unchanged: true }
  evidence.demo_database = path.relative(root, path.join(runDir, 'workflowpilot-demo.db')).replaceAll('\\', '/')

  if (videoEnabled) {
    // Portfolio target is 90–120 s; inference time varies per run, so refuse to publish outliers.
    assert(evidence.duration_seconds >= 88 && evidence.duration_seconds <= 118,
      `Recording length ${evidence.duration_seconds}s is outside the 90–120 s target; kept in artifacts only`)
    evidence.raw_video_bytes = (await stat(rawVideo)).size
    await compact(rawVideo, path.join(runDir, 'demo.webm'))
    const size = (await stat(path.join(runDir, 'demo.webm'))).size
    assert(size < 8 * 1024 * 1024, 'Recording exceeds the 8 MiB repository media budget; kept in artifacts only')
    evidence.video_bytes = size
    evidence.video_encoding = 'VP9 CRF 33 re-encode of one continuous recording; no cuts, speed changes or edits of application state'
  }
  evidence.passed = true
  await mkdir(output, { recursive: true })
  for (const name of evidence.screenshots) await copyFile(path.join(runDir, 'screenshots', name), path.join(output, name))
  if (videoEnabled) await copyFile(path.join(runDir, 'demo.webm'), path.join(output, 'demo.webm'))
  await writeFile(path.join(output, 'evidence.json'), JSON.stringify(evidence, null, 2) + '\n')
  console.log(`PASS complete demonstration (${evidence.duration_seconds}s). Media: ${path.relative(root, output)}`)
} catch (error) {
  evidence.passed = false
  evidence.error = error.message
  if (page) await page.screenshot({ path: path.join(runDir, 'failure-debug.png'), fullPage: true }).catch(() => {})
  console.error(error)
  process.exitCode = 1
} finally {
  await context?.close().catch(() => {})
  await browser?.close().catch(() => {})
  child.kill()
  await Promise.race([exited, delay(5000)])
  if (child.exitCode === null) child.kill('SIGKILL')
  await writeFile(path.join(runDir, 'evidence.json'), JSON.stringify(evidence, null, 2) + '\n')
  await writeFile(path.join(runDir, 'server.log'), serverLog)
}
