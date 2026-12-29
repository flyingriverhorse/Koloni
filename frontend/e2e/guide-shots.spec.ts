import { execFileSync } from 'node:child_process'
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { type APIRequestContext, type Browser, expect, type Locator, type Page, test } from './fixtures'
import { DISCOUNTED, LEARNED_FROM, SHOP } from './guide-shop.mjs'
import { letMapOn } from './plan-map.mjs'
import {
  LINK,
  OWN,
  answerAsk,
  asACard,
  appSettings,
  closeProjectPage,
  gitOf,
  level,
  messageBox,
  openFreshConversation,
  openProvider,
  projectPage,
  putAppBack,
  rail,
  say,
  setProject,
  settled,
  story,
  todo,
  voiceModels,
  waitingCard,
} from './helpers'
import { APP_URL, CLAUDE_PLAN, E2E_ROOT, MODEL_NAME, PYTHON, REPO_ROOT } from './paths.mjs'

// (The app's settings outlive the spec - 0.1.11: what it changed is put back for the specs after it.)
test.afterAll(async ({ request }) => putAppBack(request))

// The guide's pictures (docs/images) and short videos (docs/videos), taken from the real app with the scripted model,
// light, in a small shop (guide-shop.mjs). Taken on request, after `npm run build` (docs/developer/verify.md), all of the
// file in one run: Chats and Usage show what the tests before them left. An ordinary run leaves the pictures alone.
test.skip(!process.env.KOLONI_SHOTS, 'the guide’s pictures are taken with KOLONI_SHOTS=1')
test.use({
  viewport: { width: 1280, height: 800 },
  // (Talk's picture: Chromium's own stand-in for a microphone)
  permissions: ['microphone'],
  launchOptions: {
    args: ['--disable-audio-output', '--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream'],
  },
})
test.beforeEach(({ page }) =>
  page.addInitScript(() => {
    localStorage.setItem('koloni-theme', 'light')
    // (On a chat with no message they show the project's folder, which is under this machine's user.)
    localStorage.setItem('koloni-first-steps', 'hidden')
  }),
)

/** A shop of its own: a git repository named "shop" with one commit, `change` its files (null: not there). */
async function newShop(request: APIRequestContext, change: Record<string, string | null> = {}) {
  const root = path.join(mkdtempSync(path.join(os.tmpdir(), 'koloni-guide-')), 'shop') // (the Workspace shows its name)
  mkdirSync(root)
  for (const [name, text] of Object.entries({ ...SHOP, ...change }))
    if (text !== null) writeFileSync(path.join(root, name), text)
  const git = gitOf(root, 'shop', 'Open the shop')
  const made = await request.post('/api/projects', { headers: OWN, data: { root_path: root, name: 'shop' } })
  expect(made.status()).toBe(201)
  const id = (await made.json()).id as string
  // (KOLONİ's record of it goes; the folder is the system's temp folder's to clear)
  const drop = () => request.delete(`/api/projects/${id}`, { headers: OWN })
  return { root, git, id, drop }
}

/** The shop most pictures are taken in. */
let shared: Awaited<ReturnType<typeof newShop>> | undefined
const shop = async (page: Page) => (shared ??= await newShop(page.request))
const openChat = async (page: Page) => openFreshConversation(page, { root: (await shop(page)).root })
const nameChat = async (page: Page, id: string, title: string) =>
  expect((await page.request.patch(`/api/conversations/${id}`, { headers: OWN, data: { title } })).ok()).toBe(true)

const IMAGES = path.join(REPO_ROOT, 'docs', 'images')
const HOMES = [os.homedir(), os.homedir().replaceAll('\\', '/')].map(one => one.toLowerCase())

/** What a picture shows as text, its fields' values too: none may name this machine's user's folders (the e2e project is under one). */
async function showsNoHome(target: Page | Locator, name: string) {
  const root = 'mainFrame' in target ? target.locator('body') : target
  const seen = await root.evaluate(el =>
    [
      (el as HTMLElement).innerText,
      ...[...el.querySelectorAll('input, textarea')].map(one => (one as HTMLInputElement).value),
    ]
      .join('\n')
      .toLowerCase(),
  )
  for (const home of HOMES) expect(seen, `${name} shows ${home}`).not.toContain(home)
}

/** A source of the shop's as a learning leaves it, laid down (a real one reads the web): read from `from`, so that it is
 *  old where that is not its source now. */
async function learnedOf(page: Page, topic: string, source: string, count: number, from: string) {
  const { root, id } = await shop(page)
  const made = await page.request.post(`/api/projects/${id}/knowledge`, {
    headers: OWN,
    data: { topic, sources: [source] },
  })
  expect(made.ok(), await made.text()).toBe(true)
  const at = path.join(root, (await made.json()).state.folder)
  const said = (what: string) => `- ${what} · ${source} · official`
  mkdirSync(at, { recursive: true })
  writeFileSync(
    path.join(at, 'guide.md'),
    [
      '## What there is',
      said('Checkout is a page Stripe hosts, where the customer pays'),
      said('A payment is a PaymentIntent, from its start to its end'),
      '## Pitfalls',
      said('Amounts are in the smallest unit: 1000 is 10.00 USD'),
      '',
    ].join('\n'),
  )
  const pages = Array.from({ length: count }, (_, nth) => ({ source: `${source}/${nth + 1}`, read: true, why: null }))
  writeFileSync(
    path.join(at, 'learned.json'),
    JSON.stringify({
      learned_at: new Date().toISOString(),
      sources: [from],
      removed: [],
      model: 'Claude Code · haiku',
      pages,
      unread: 0,
      parts: [],
      guide_from: count,
      cost: null,
      labels: {},
      added: [],
    }),
  )
}

/** A picture for the guide, in docs/images. */
async function picture(target: Page | Locator, name: string) {
  await showsNoHome(target, name)
  mkdirSync(IMAGES, { recursive: true })
  await target.screenshot({ path: path.join(IMAGES, `${name}.png`), animations: 'disabled', caret: 'hide' })
}

/** A picture of the part of the page that holds all of `parts`, with a little around it. */
async function cropped(page: Page, name: string, parts: Locator[], around = 12) {
  for (const part of parts) await showsNoHome(part, name)
  const boxes = await Promise.all(parts.map(async part => (await part.boundingBox())!))
  const { width, height } = page.viewportSize()!
  const x = Math.max(0, Math.min(...boxes.map(b => b.x)) - around)
  const y = Math.max(0, Math.min(...boxes.map(b => b.y)) - around)
  const right = Math.min(width, Math.max(...boxes.map(b => b.x + b.width)) + around)
  const bottom = Math.min(height, Math.max(...boxes.map(b => b.y + b.height)) + around)
  mkdirSync(IMAGES, { recursive: true })
  await page.screenshot({
    path: path.join(IMAGES, `${name}.png`),
    clip: { x, y, width: right - x, height: bottom - y },
    animations: 'disabled',
    caret: 'hide',
  })
}

const VIDEOS = path.join(REPO_ROOT, 'docs', 'videos')
const FRAME = { width: 1280, height: 720 }
/** A moment to look, between steps of a video. */
const beat = (page: Page, ms = 1000) => page.waitForTimeout(ms)

/**
 * A video for the guide, in docs/videos (WebM: Playwright's own recording; no ffmpeg here), with its poster (JPEG) taken
 * where `flow` says. It records a page of its own, opened once the scene is set: what set it is not in the video.
 */
async function video(browser: Browser, name: string, flow: (page: Page, poster: () => Promise<void>) => Promise<void>) {
  mkdirSync(VIDEOS, { recursive: true })
  const context = await browser.newContext({
    baseURL: APP_URL,
    viewport: FRAME,
    recordVideo: { dir: path.join(os.tmpdir(), 'koloni-guide-videos'), size: FRAME },
  })
  await context.addInitScript(() => localStorage.setItem('koloni-theme', 'light'))
  const page = await context.newPage()
  await page.goto(LINK)
  await page.getByLabel('Message', { exact: true }).waitFor()
  await flow(page, async () => {
    await showsNoHome(page, name)
    await page.screenshot({
      path: path.join(VIDEOS, `${name}.jpg`),
      type: 'jpeg',
      quality: 80,
      animations: 'disabled',
      caret: 'hide',
    })
  })
  await showsNoHome(page, name)
  await beat(page, 1500)
  await page.close()
  await page.video()!.saveAs(path.join(VIDEOS, `${name}.webm`))
  await context.close()
}

// (First of all: no folder is open yet and nothing is written.)
test('First steps: Claude Code is ready, a folder is next', async ({ page, request }) => {
  type Provider = { id: string; name: string }
  const local = ((await (await request.get('/api/providers')).json()) as Provider[]).find(one => one.name === 'Local')!
  const added = await request.post('/api/providers', {
    headers: OWN,
    data: { name: 'Claude Code', kind: 'claude_cli' },
  })
  expect(added.ok()).toBe(true)
  const claude = (await added.json()) as Provider
  const makeDefault = async (id: string) =>
    expect((await request.post(`/api/providers/${id}/default`, { headers: OWN })).ok()).toBe(true)
  await makeDefault(claude.id)
  const plan = readFileSync(CLAUDE_PLAN, 'utf8')
  try {
    // (Its own list, as measured: the model it runs by itself, and one more.)
    const models = [{ value: 'default', resolvedModel: 'claude-opus-5-5' }, { value: 'haiku' }]
    writeFileSync(CLAUDE_PLAN, JSON.stringify({ ...JSON.parse(plan), models }))
    await page.addInitScript(() => localStorage.removeItem('koloni-first-steps'))
    // (Where a new folder would be made is this computer's own.)
    await page.route(
      url => url.pathname === '/api/first-steps',
      async route => {
        const response = await route.fetch()
        await route.fulfill({ response, json: { ...(await response.json()), make_in: 'C:\\Users\\me\\Documents' } })
      },
    )
    await page.goto(LINK)
    const steps = page.getByRole('region', { name: 'First steps' })
    await expect(steps.getByRole('button', { name: 'Make me an empty one' })).toBeVisible({ timeout: 20_000 })
    await expect(steps.getByText('claude-opus-5-5')).toBeVisible({ timeout: 20_000 })
    await cropped(page, 'first-steps', [steps], 8)
  } finally {
    writeFileSync(CLAUDE_PLAN, plan)
    await makeDefault(local.id)
    await request.delete(`/api/providers/${claude.id}`, { headers: OWN })
  }
})

test('the main screen and the agent window', async ({ page }) => {
  await openChat(page)
  await say(page, 'Review the cart: is the total right?', 'Shall I have a Coder fix that?')
  await page.setViewportSize({ width: 1280, height: 680 })
  await expect(page.locator('.react-flow__node-agent')).toHaveCount(2)
  await settled(page)
  await picture(page, 'main-screen')
  await page.setViewportSize({ width: 1280, height: 800 }) // (the agent's window whole)
  await page
    .getByRole('region', { name: 'Chat' })
    .getByRole('button', { name: /Reviewer.*Read cart\.py/ })
    .click()
  await page.getByRole('complementary', { name: 'Inspector' }).getByRole('button', { name: 'Open window' }).click()
  await expect(page.getByRole('region', { name: 'Agent window' }).getByText('Did', { exact: true })).toBeVisible()
  await picture(page, 'agent-window')
})

test('the Agents page: the cells in their frames, the Reviewer read beside them', async ({ page }) => {
  await openChat(page) // (the Reviewer worked in the test before this one)
  await page.setViewportSize({ width: 1440, height: 880 })
  await rail(page, 'Agents').click()
  await page.getByRole('button', { name: /^Reviewer, on\./ }).click()
  const panel = page.getByRole('complementary', { name: 'Role Reviewer' })
  await expect(panel.getByRole('button', { name: /^Read files/ })).toBeVisible()
  await expect(page.getByRole('button', { name: /^Reviewer, on\./ })).toHaveAccessibleName(/last on /)
  await page.setViewportSize({ width: 1440, height: 1180 }) // (all of it, from the Orchestrator's row on top)
  await page.mouse.move(2, 2) // (on nothing)
  await picture(page, 'agents-page')
})

/** What a set-up machine has beside Local, while `then` runs: Claude Code and Codex on their stand-ins, with what each
 *  says of its plan, and an API key; a tier for each model. */
async function withProviders(page: Page, then: () => Promise<void>) {
  const { request } = page
  const models = (strongest: string, balanced: string, fast: string) =>
    Object.entries({ strongest, balanced, fast }).map(([tier, name]) => ({ name, tier }))
  type Provider = { id: string; name: string; models: unknown[] }
  const local = ((await (await request.get('/api/providers')).json()) as Provider[]).find(one => one.name === 'Local')!
  const list = (saved: unknown[]) =>
    request.patch(`/api/providers/${local.id}`, { headers: OWN, data: { models: saved } }).then(async said => {
      expect(said.ok(), await said.text()).toBe(true)
    })
  await list([{ name: MODEL_NAME, tier: 'balanced' }])
  const ids: string[] = []
  for (const data of [
    { name: 'Claude Code', kind: 'claude_cli', models: models('opus', 'sonnet', 'haiku') },
    { name: 'Codex', kind: 'codex_cli', models: models('gpt-6.2-astra', 'gpt-6.2-sol', 'gpt-6-luna') },
    {
      name: 'OpenAI API',
      kind: 'openai_compat',
      base_url: 'https://api.example.invalid/v1', // (no such address: nothing leaves the machine)
      api_key: 'not-a-key',
      models: [{ name: 'gpt-6-luna', tier: 'fast' }],
    },
  ]) {
    const made = await request.post('/api/providers', { headers: OWN, data: { for_agents: true, ...data } })
    expect(made.ok(), await made.text()).toBe(true)
    ids.push((await made.json()).id)
  }
  try {
    // Claude Code's plan as the user's own session's status line sends it: from a program, no Origin, with the setup's key.
    const setup = await (await request.post('/api/limits/claude-session/setup', { headers: OWN })).json()
    const soon = Math.floor(Date.now() / 1000) + 2 * 3600
    const sent = await fetch(`${APP_URL}/api/limits/claude-session`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Koloni-Key': (setup.command as string).split('--key ')[1] },
      body: JSON.stringify({
        five_hour: { used_percentage: 31, resets_at: soon },
        seven_day: { used_percentage: 58, resets_at: soon + 3 * 86400 },
      }),
    })
    expect(sent.status).toBe(204)
    // Codex's as Check now reads it, from its stand-in.
    expect((await request.post(`/api/providers/${ids[1]}/limits/check`, { headers: OWN })).ok()).toBe(true)
    await then()
  } finally {
    for (const id of ids) await request.delete(`/api/providers/${id}`, { headers: OWN })
    await list(local.models)
  }
}

test('the Models, Settings › When you’re asked and Knowledge pages', async ({ page }) => {
  test.setTimeout(90_000)
  await openChat(page)
  // (As a new project has it, 0.1.5: the harness's own is "everything waits", 10 minutes - and, 0.1.9, Full auto's
  // judge on.)
  await setProject(page, { when_away: 'lead', away_minutes: 5, full_auto_judge: true }, (await shop(page)).root)
  await withProviders(page, async () => {
    await page.reload()
    await rail(page, 'Models').click()
    await expect(page.getByRole('button', { name: /^Limits of Claude Code: 42% left this week/ })).toBeVisible()
    await expect(page.getByRole('button', { name: /^Limits of Codex: 93% left this week/ })).toBeVisible()
    await expect(page.getByRole('button', { name: /^Left on your plans: / })).toBeVisible()
    // (Your word on two of them, as a user writes it.)
    for (const [name, word] of [
      ['haiku', 'Only small things.'],
      ['gpt-6.2-astra', 'Give it the big coding jobs.'],
    ]) {
      await page.getByRole('button', { name, exact: true }).click()
      await page.getByLabel(`Your word on ${name}`).fill(word)
      await page.getByLabel(`Your word on ${name}`).blur()
      await expect(page.getByRole('listitem').filter({ hasText: `You: ${word}` })).toBeVisible()
    }
    await page.setViewportSize({ width: 1440, height: 976 }) // (Local's frame whole)
    await picture(page, 'models')
    // (At When you’re asked - every project's since 0.1.11: Full auto's judge, its model, when you do not answer, and
    // the picture of what they do.)
    const settings = await appSettings(page, 'When you’re asked')
    await expect(settings.getByRole('switch', { name: 'A judge looks at commands' })).toBeChecked()
    await expect(settings.getByLabel('Judge model', { exact: true })).toBeEnabled()
    await expect(settings.getByRole('button', { name: /^Rarely needed/ })).toBeVisible()
    await page.setViewportSize({ width: 1280, height: 900 }) // (the page's foot whole)
    await picture(page, 'settings-project')
    await page.getByRole('button', { name: 'Close settings' }).click()
  })
  for (const [topic, source, pages, now] of [
    ['docs.stripe.com', 'https://docs.stripe.com/payments', 24, source => source],
    ['flask', 'repo: https://github.com/pallets/flask', 61, source => source],
    ['VAT for tea', 'research: VAT for tea', 9, () => 'its sources before'],
  ] satisfies [string, string, number, (source: string) => string][])
    await learnedOf(page, topic, source, pages, now(source))
  await page.reload() // (the plans' line over the page goes with their providers)
  await page.getByRole('button', { name: 'Memory', exact: true }).click()
  await page.getByRole('tab', { name: /^Sources/ }).click()
  await page.getByRole('button', { name: 'docs.stripe.com, 24 pages, learned' }).click()
  await expect(page.getByText('Checkout is a page Stripe hosts')).toBeVisible()
  await page.setViewportSize({ width: 1280, height: 720 })
  await picture(page, 'knowledge')
})

test('a CLI’s window: how it runs, its Setup while the sign-in is missing, its limits', async ({ page }) => {
  test.setTimeout(90_000)
  // (Narrow, so that its lines are read in the page; tall, so that none is cut by the window's own scroll box.)
  await page.setViewportSize({ width: 860, height: 1600 })
  await openChat(page)
  await withProviders(page, async () => {
    await page.reload()
    await rail(page, 'Models').click()
    const codex = await openProvider(page, 'Codex', 'Limits')
    await codex.getByLabel('Step down a tier at … % of the plan').fill('80')
    await codex.getByRole('button', { name: 'Save limits' }).click()
    await expect(codex.getByRole('status').filter({ hasText: 'Saved.' })).toBeVisible()
    await cropped(page, 'cli-limits', [codex], -12) // (inside its round corners)

    const claude = await openProvider(page, 'Claude Code', 'Connection')
    await expect(claude.getByRole('group', { name: 'What each way does' })).toBeVisible()
    await claude.locator('#provider-ways').scrollIntoViewIfNeeded()
    await cropped(
      page,
      'cli-how-it-runs',
      [
        claude.locator('label[for="provider-mode"]'),
        claude.locator('#provider-mode'),
        claude.locator('#provider-ways'),
      ],
      6,
    )

    const plan = readFileSync(CLAUDE_PLAN, 'utf8')
    writeFileSync(CLAUDE_PLAN, JSON.stringify({ ...JSON.parse(plan), signed_out: true }))
    try {
      const setup = (await openProvider(page, 'Claude Code', 'Connection')).getByRole('region', { name: 'Setup' })
      await setup
        .getByRole('button', { name: 'Check again' })
        .or(setup.getByRole('button', { name: /Ready/ }))
        .first()
        .click()
      const again = setup.getByRole('button', { name: 'Check again' })
      if (!(await setup.getByText('1 of 2 done').isVisible())) await again.click()
      await expect(setup).toContainText('1 of 2 done')
      await expect(setup).toContainText('claude auth login')
      await expect(again).toBeVisible()
      await cropped(page, 'cli-setup', [setup])
    } finally {
      writeFileSync(CLAUDE_PLAN, plan)
    }
  })
})

test('To-do’s rough note, split into tasks', async ({ page }) => {
  await openChat(page)
  const half = await todo(page)
  await half.getByRole('button', { name: 'A rough note' }).click()
  const box = half.getByRole('form', { name: 'A rough note' })
  await box.getByLabel('Your rough note').fill('the login page breaks on mobile, and we need a password reset')
  await box.getByRole('button', { name: 'Split into tasks', exact: true }).click()
  const drafts = page.getByRole('region', { name: 'Drafted tasks' })
  await expect(drafts.getByRole('group', { name: 'Draft 2' }).getByLabel('Title')).toHaveValue('Add a password reset')
  await page.setViewportSize({ width: 1280, height: 1250 }) // (both stories whole: the side has a scroll box of its own)
  await expect.poll(() => page.locator('.wk-side').evaluate(el => el.scrollHeight - el.clientHeight)).toBe(0)
  await page.mouse.move(2, 2) // (on nothing)
  await picture(page, 'todo-draft')
})

test('the To-do tree', async ({ page }) => {
  await openChat(page)
  const pid = (await shop(page)).id
  const tree = {
    stories: [
      {
        title: 'Login works on mobile',
        notes: ['The form is shared with the desktop page.'],
        tasks: [
          { title: 'Find the rule that breaks it', priority: 'high', kind: 'task' },
          { title: 'The button slips under the keyboard', kind: 'bug' },
        ],
      },
      {
        title: 'Password reset',
        notes: ['Mails go through the queue.', 'Links last one hour.'],
        tasks: [
          { title: 'Send the reset mail', kind: 'task' },
          { title: 'Rate-limit the reset form', kind: 'task' },
        ],
      },
    ],
    tasks: [{ title: 'The footer shows last year', kind: 'bug' }],
  }
  const added = await (
    await page.request.post(`/api/projects/${pid}/backlog/tree`, { headers: OWN, data: tree })
  ).json()
  const [login, reset] = added.story_ids
  try {
    const [rule, button, mail] = added.task_ids
    for (const id of [rule, button])
      await page.request.patch(`/api/backlog/${id}`, { headers: OWN, data: { status: 'done' } })
    await page.request.patch(`/api/stories/${login}`, { headers: OWN, data: { closed: true } })
    await page.request.patch(`/api/backlog/${mail}`, { headers: OWN, data: { status: 'doing' } })
    const half = await todo(page)
    await expect(half.getByRole('listitem', { name: 'Send the reset mail' })).toContainText('doing')
    // (Every story, the closed one too.)
    await half.getByRole('button', { name: /^All / }).click()
    await expect(half.getByRole('button', { name: 'Login works on mobile: 2 of 2 done' })).toBeVisible()
    await page.setViewportSize({ width: 1280, height: 660 })
    await picture(page, 'ready-todo')
    // (A story opened: beside the list, its facts, its tasks, its notebook.)
    await story(page, 'Password reset')
    await picture(page, 'todo-tree')
  } finally {
    // (Gone again, whatever happened: the pictures after it show their own To-do.)
    for (const id of added.task_ids) await page.request.delete(`/api/backlog/${id}`, { headers: OWN })
    for (const id of [login, reset]) await page.request.delete(`/api/stories/${id}`, { headers: OWN })
    await page.request.delete(`/api/goals/${added.goal_id}`, { headers: OWN })
  }
})

test('a story’s strip over a chat, and its notebook', async ({ page }) => {
  const id = await openChat(page)
  await nameChat(page, id, 'Two-step sign-in')
  const pid = (await shop(page)).id
  const tree = {
    stories: [
      {
        title: 'Two-step sign-in',
        notes: ['Codes go by mail, not SMS.'],
        tasks: [
          { title: 'Send a code by mail', criteria: 'a six-digit code is mailed, valid for ten minutes' },
          { title: 'Check the code on sign-in' },
          { title: 'Turn it on in Settings' },
        ],
      },
    ],
    tasks: [],
  }
  const added = await (
    await page.request.post(`/api/projects/${pid}/backlog/tree`, { headers: OWN, data: tree })
  ).json()
  try {
    // (The Orchestrator marks the first task doing here - change_task: the strip is drawn over the chat.)
    await say(page, 'Start the two-step sign-in.', 'On it: the code by mail comes first.')
    const strip = page.getByRole('region', { name: 'Story' })
    await expect(strip).toContainText('Two-step sign-in · 1 / 3', { timeout: 20_000 })
    await strip.getByRole('button', { name: /notes$/ }).click()
    await expect(page.getByRole('dialog', { name: 'Notebook of Two-step sign-in' })).toBeVisible()
    await settled(page)
    await picture(page, 'story-notebook')
  } finally {
    for (const id of added.task_ids) await page.request.delete(`/api/backlog/${id}`, { headers: OWN })
    for (const id of added.story_ids) await page.request.delete(`/api/stories/${id}`, { headers: OWN })
    await page.request.delete(`/api/goals/${added.goal_id}`, { headers: OWN })
  }
})

test('Stop on a running command’s row', async ({ page }) => {
  await openChat(page)
  await page.setViewportSize({ width: 1280, height: 620 })
  await level(page, 'full_auto') // (the command runs with no card)
  const chat = page.getByRole('region', { name: 'Chat' })
  await page.getByLabel('Message', { exact: true }).fill('Run the checkout test.')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  try {
    const stop = chat.getByRole('button', { name: 'Stop python -u checkout_test.py', exact: true })
    await expect(stop).toBeVisible({ timeout: 15_000 })
    await expect(chat.locator('.tool-row-detail')).toContainText('order 6: 72.00 paid')
    await settled(page)
    await picture(chat, 'command-stop')
    // (That command alone ends: its agent is told and goes on.)
    await stop.click()
    await expect(chat.getByText('killed')).toBeVisible({ timeout: 15_000 })
    await expect(chat.getByText(/I could not finish: .*stopped by the user from its row/)).toBeVisible({
      timeout: 15_000,
    })
  } finally {
    // (The turn ended, so that nothing runs on into the next test.)
    const turn = chat.getByRole('button', { name: 'Stop', exact: true })
    await turn.click({ timeout: 2_000 }).catch(() => {}) // (ended by itself meanwhile)
    await expect(turn).toBeHidden({ timeout: 15_000 })
  }
})

test('the Project page, opened from the project’s tab', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 780 }) // (its last parts, from a heading on)
  await openChat(page)
  const form = await projectPage(page)
  const shown = page.getByRole('dialog', { name: /^Project · / })
  await expect(form.getByRole('heading', { name: 'Commands', exact: true })).toBeVisible()
  // (Its head shows the project's folder: the e2e project's is under this machine's user's folder - a plain one in
  // the picture.)
  await shown.locator('.settings-head .settings-order').evaluate(el => (el.textContent = '~/code/shop'))
  // (Scrolled to New chats here start with, its head still in sight: Commands lists the variables held back from this
  // machine's environment and names its shell, Tests and git whether gh answers - none the same elsewhere.)
  await form
    .getByRole('heading', { name: 'New chats here start with', exact: true })
    .evaluate(el => el.scrollIntoView())
  await picture(page, 'project-page')
  await closeProjectPage(page)
})

/** Everything in effect or waiting goes to Past, and your words are emptied: the pictures after start from an empty memory. */
async function clearMemory(request: APIRequestContext, pid: string) {
  const memory = await (await request.get(`/api/projects/${pid}/memory`)).json()
  for (const one of [...memory.core, ...memory.journal] as { id: string }[])
    await request.post(`/api/memory/${one.id}/reject`, { headers: OWN })
  await request.put(`/api/projects/${pid}/rules`, { headers: OWN, data: { rules: '' } })
  await request.put(`/api/projects/${pid}/project-notes`, { headers: OWN, data: { text: '' } })
  await request.put('/api/preferences', { headers: OWN, data: { text: '' } })
}

test('the Memory page', async ({ page, request, browser }) => {
  test.setTimeout(180_000) // (the hive drawn by the processor)
  await asACard(page)
  await page.emulateMedia({ reducedMotion: 'reduce' }) // (so slow, it would go on with the flat comb)
  await openChat(page)
  const pid = (await shop(page)).id
  const shown = path.join((await shop(page)).root, 'settings.txt')
  const moved = path.join((await shop(page)).root, 'deploy-notes.txt')
  await clearMemory(request, pid)
  writeFileSync(shown, '# settings\nThe service listens on port 8123.\n')
  writeFileSync(moved, '# deploy\nStaging runs on host stage-1.\n')
  const { root } = await shop(page)
  for (const [file, line] of Object.entries(LEARNED_FROM)) {
    mkdirSync(path.dirname(path.join(root, file)), { recursive: true })
    writeFileSync(path.join(root, file), line)
  }
  const write = async (data: object) =>
    expect((await request.post(`/api/projects/${pid}/memory`, { headers: OWN, data })).status()).toBe(201)
  try {
    // Your own on the port, which the agent's note stands beside; one of your words; two more, one whose lines
    // change after it was written.
    await write({ text: 'The service listens on port 8000.', about: 'port', file: 'settings.txt', start_line: 1 })
    await write({ text: 'Commits are signed off.', about: 'commits' })
    await write({ text: 'Docs are Markdown.', about: 'md' })
    await write({
      text: 'The shop is honey and white, nothing else.',
      about: 'colours',
      file: 'web/colours.css',
      start_line: 1,
    })
    await write({
      text: 'Staging runs on host stage-1.',
      about: 'staging host',
      file: 'deploy-notes.txt',
      start_line: 2,
    })
    writeFileSync(moved, '# deploy\nStaging runs on host stage-2.\n')
    await request.put('/api/preferences', { headers: OWN, data: { text: 'Answer in short sentences.' } })
    await request.put(`/api/projects/${pid}/rules`, {
      headers: OWN,
      data: { rules: 'Sign off every commit.\nNever push to main.' },
    })
    await request.put(`/api/projects/${pid}/project-notes`, {
      headers: OWN,
      data: { text: '- The export module is being rewritten: leave export.py alone.' },
    })
    await say(page, 'Note the port in memory.', 'Noted where the port is set.')
    const learned = page.getByRole('note').filter({ hasText: 'Learned: ' })
    await learned.getByRole('button', { name: 'See' }).click()
    await expect(learned).toContainText('settings.txt:2-2')
    await picture(learned, 'memory-learned')
    // (What agents learned in one chat goes together.)
    await openChat(page)
    await say(page, 'Why do payments fail here?', 'CARD_KEY was not set. It is now, and the pay tests pass.')
    await openChat(page)
    await say(page, 'Import the new products.', 'The new products are in, and the search finds them.')
    // (Loaded again: the turn's "Done" is not on the bell in the picture.)
    const shows = async (on: Page, name: string) => {
      await rail(on, 'Memory').click()
      const rows = on.getByRole('list', { name: 'What the project learned' }).getByRole('listitem')
      await expect(rows).toHaveCount(12)
      await rows.getByRole('button', { name: /^Another encoding did not help/ }).click()
      await expect(on.getByRole('list', { name: 'Goes with' }).getByRole('listitem')).toHaveCount(2)
      await on.mouse.move(640, 5) // (on nothing)
      await on.waitForTimeout(1500) // (the hive at rest, for the picture)
      await picture(on, name)
    }
    await page.reload()
    await rail(page, 'Memory').click()
    await expect(page.locator('.hive-solid')).toBeVisible()
    await expect(page.getByRole('button', { name: 'Closer' })).toBeEnabled({ timeout: 60_000 })
    await shows(page, 'memory')
    // The same with no card.
    const flat = await browser.newPage({
      viewport: page.viewportSize()!,
      storageState: await page.context().storageState(),
    })
    await flat.goto(page.url())
    await shows(flat, 'memory-flat')
    await flat.close()
  } finally {
    await clearMemory(request, pid)
    rmSync(moved, { force: true })
    for (const file of Object.keys(LEARNED_FROM))
      rmSync(path.join(root, file.split('/')[0]), { recursive: true, force: true })
  }
})

// k-hafiza-kapsam (0.1.13): a wish for every project, typed alone, added by itself - marked, with Keep as mine.
test('Your rules: a line added by itself, with Keep as mine', async ({ page, request }) => {
  await openChat(page)
  const pid = (await shop(page)).id
  await clearMemory(request, pid)
  await request.put('/api/preferences', { headers: OWN, data: { text: 'Answer in short sentences.' } })
  const preferences = page.getByRole('region', { name: 'You said it in a chat' })
  const kept = preferences.getByRole('group', { name: 'Kept from your words for every project' })
  try {
    await say(page, 'From now on, answers stay plain.', 'Added it for you.')
    // (Loaded again: the turn's "Done" is not on the bell in the picture.)
    await page.reload()
    await rail(page, 'Memory').click()
    await page.getByRole('tab', { name: /^Your rules/ }).click()
    await expect(kept).toContainText('added by itself: not counted where KOLONİ decides')
    await expect(preferences.getByRole('button', { name: 'Keep as mine' })).toBeVisible()
    await picture(preferences, 'memory-kept-by-itself')
    // (Its suggestion's record too: Remove takes exactly that line out, as the page does.)
    await kept.getByRole('button', { name: 'Remove' }).click()
    await expect(kept).toHaveCount(0)
  } finally {
    await clearMemory(request, pid)
  }
})

test('Memory search and Usage', async ({ page, request }) => {
  await asACard(page)
  await page.emulateMedia({ reducedMotion: 'reduce' })
  const id = await openChat(page)
  await say(page, 'The courier collects our parcels at 16:00.', 'Noted: the courier comes at 16:00.')
  await nameChat(page, id, 'Shipping')
  // (Loaded again: the turn's "Done" is not on the bell in the pictures.)
  await page.reload()
  await rail(page, 'Memory').click()
  const search = page.getByRole('region', { name: 'Search', exact: true })
  await page.getByLabel('Search what KOLONİ knows here').fill('courier')
  await search.getByRole('button', { name: 'Search deeper' }).click()
  await expect(search.getByRole('list', { name: 'In earlier messages' }).getByRole('listitem').first()).toBeVisible()
  await page.setViewportSize({ width: 1280, height: 780 }) // (what was found, in one picture)
  await picture(page, 'memory-search')

  // Usage's picture: a price for the model and a monthly budget three times what the month spent at it (the earlier
  // pictures' turns too), so that the summary says what was spent and two thirds of the budget's jar are full. Both are
  // taken away after it, whatever happens: the backend is shared.
  // (KOLONİ's budget, all of its chats: 0.1.11 - shown with All projects)
  const price = { model_id: MODEL_NAME, input: 1000, output: 2000, currency: 'USD' }
  const budget = (monthly_budget: number | null) =>
    request.patch('/api/settings', { headers: OWN, data: { monthly_budget } })
  try {
    expect((await request.put('/api/prices', { headers: OWN, data: price })).ok()).toBe(true)
    const { spent } = await (await request.get('/api/budget')).json()
    expect((await budget(Math.max(Math.ceil(spent * 3), 1))).ok()).toBe(true)
    await withProviders(page, async () => {
      await page.emulateMedia({ reducedMotion: 'reduce' }) // (the honey at its level, not running in)
      await page.reload()
      await rail(page, 'Usage').click()
      await page.getByRole('group', { name: 'Period' }).getByRole('button', { name: 'This month' }).click()
      await page.getByRole('group', { name: 'Projects' }).getByRole('button', { name: 'All projects' }).click()
      await expect(page.getByRole('region', { name: 'Where it went' })).toBeVisible()
      const shelf = page.getByRole('region', { name: 'What is left' })
      await expect(shelf.getByRole('button', { name: /^Monthly budget\./ })).toBeVisible()
      await expect(shelf.getByRole('button', { name: /^Claude Code\. .*42% left/ })).toBeVisible()
      await expect(shelf.getByRole('button', { name: /^Codex\. .*93% left/ })).toBeVisible()
      await page.setViewportSize({ width: 1280, height: 900 })
      await picture(page, 'usage')
    })
  } finally {
    await request.delete(`/api/prices?model_id=${MODEL_NAME}`, { headers: OWN })
    await budget(null)
  }
})

test('the Chats page: the comb of what matters now, and the other chats under it', async ({ page, request }) => {
  test.setTimeout(90_000)
  // (a shop of its own: only its chats are in the list)
  const own = await newShop(request)
  const fresh = () => openFreshConversation(page, { root: own.root })
  const name = (id: string, title: string) => nameChat(page, id, title)
  await name(await fresh(), 'Ideas for the logo')
  const done = await fresh()
  await say(page, 'Review the cart: is the total right?', 'Shall I have a Coder fix that?')
  await name(done, 'Check the cart’s total')
  const asks = await fresh()
  expect(
    (await request.patch(`/api/conversations/${asks}`, { headers: OWN, data: { permission_mode: 'full_auto' } })).ok(),
  ).toBe(true)
  // (0.2.1's k-yol-kartsiz: no file tool waits on a card - the fake Orchestrator asks before it changes .github/AGENTS.md)
  await page.getByLabel('Message', { exact: true }).fill('flip the agents file, shots')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(page.getByRole('region', { name: 'Chat' }).getByRole('form', { name: 'Orchestrator asks' })).toBeVisible(
    {
      timeout: 20_000,
    },
  )
  await name(asks, 'Change the agents file')
  const hello = await fresh()
  await name(hello, 'Say hello to new customers')
  // (Loaded again: the turn's "Done" is not on the bell in the picture.)
  // (Each word of the page's "looking at" that chat answered before the next: sent at once, a late "on screen" was
  // kept after "not" and the chat counted seen.)
  const looking = (on: boolean) =>
    page.waitForResponse(
      said => said.url().endsWith(`/${hello}/looking`) && said.request().postDataJSON()?.looking === on,
    )
  const onScreen = looking(true)
  await page.reload()
  await onScreen
  const offScreen = looking(false)
  await rail(page, 'Chats').click()
  await offScreen
  const list = page.locator('.conv-page')
  const now = list.getByRole('region', { name: 'Now', exact: true })
  await expect(now.getByRole('button', { name: /^Change the agents file/ })).toContainText('Question')
  await expect(list.getByRole('button', { name: /^Check the cart’s total/ })).toContainText('Done')
  // (0.1.11: a turn that ends while you are here, on Chats - not looked at: "not seen", and in the comb.)
  const sent = await request.post(`/api/conversations/${hello}/messages`, { headers: OWN, data: { content: 'hello' } })
  expect(sent.ok()).toBe(true)
  await expect(now.getByRole('button', { name: /^Say hello to new customers/ })).toContainText('Done, not seen', {
    timeout: 20_000,
  })
  await expect(now).toContainText('1 chat waits for you.')
  // (\d: a chat of a spec before, its turn ended after its page closed, is not seen either.)
  await expect(now).toContainText(/\d finished while you were away\./)
  // (Its "Done" on the bell first: the picture the same each time.)
  await expect(page.locator('.topbar').getByRole('button', { name: /^Notifications, \d+ new$/ })).toBeVisible({
    timeout: 20_000,
  })
  await page.setViewportSize({ width: 1280, height: 700 })
  await picture(page, 'chats')
  // (Answered: what runs after finds nothing waiting.)
  await now.getByRole('button', { name: /^Change the agents file/ }).click()
  await answerAsk(page.getByRole('region', { name: 'Chat' }))
  await expect(page.getByText('Okay, I left AGENTS.md unchanged.')).toBeVisible({ timeout: 20_000 })
  await own.drop()
})

test('Work › Decided for you: a decision the Orchestrator noted, with OK and Change', async ({ page }) => {
  const id = await openChat(page)
  // (Named: the picture shows the chat's name, not the stand-in model's word in its message.)
  await nameChat(page, id, 'Keep the cart between visits')
  await say(page, 'Keep the cart between visits.', 'The choice is under Decided for you.')
  await rail(page, 'Work').click()
  const decided = page.getByRole('region', { name: /^Decided for you/ })
  const row = decided.getByRole('listitem').filter({ hasText: 'Use SQLite for the cart' })
  await expect(row).toContainText('Decided: Use SQLite for the cart', { timeout: 20_000 })
  await expect(row).toContainText('Orchestrator')
  // (Opened: its reason, its chat, Change.)
  await row.getByRole('button', { expanded: false }).click()
  await expect(row.getByRole('button', { name: 'Change' })).toBeVisible()
  await page.setViewportSize({ width: 1280, height: 600 }) // (its lower cards whole)
  await picture(page, 'ready-decided')
  // (Seen: the top bar's "decided" is not in the pictures after this one.)
  await row.getByRole('button', { name: 'OK', exact: true }).click()
  await expect(row.getByRole('button', { name: 'OK', exact: true })).toHaveCount(0)
})

test('the Tools page: its servers - one watched, one trusted, one turned off, one not started, one whose trust a reading took back; KOLONİ’s tools; skills', async ({
  page,
  request,
}) => {
  test.setTimeout(120_000)
  // The stand-in MCP server, started as a module of each server's own name, its folder in a variable: no folder of this
  // machine is on a card. Each has its own plan: its own tools, in place of the stand-in's.
  const plans = path.join(os.tmpdir(), `koloni-guide-mcp-${process.env.KOLONI_E2E_PORT ?? 'e2e'}`)
  mkdirSync(plans, { recursive: true })
  const tool = (name: string, description: string) => ({
    name,
    description,
    inputSchema: { type: 'object', properties: {} },
  })
  const OWN_TOOLS = ['echo', 'where', 'boom', 'picture', 'big', 'hang', 'die', 'sample']
  const plan = (name: string, tools: ReturnType<typeof tool>[]) => {
    const file = path.join(plans, `${name}.json`)
    writeFileSync(file, JSON.stringify({ record: path.join(plans, 'record.jsonl'), without: OWN_TOOLS, more: tools }))
    return file
  }
  const standIn = "import runpy\n\nrunpy.run_module('tests.fake_mcp_server', run_name='__main__')\n"
  const serve = async (name: string, tools: ReturnType<typeof tool>[]) => {
    const module = `${name.replace('-', '_')}_mcp`
    writeFileSync(path.join(plans, `${module}.py`), standIn)
    const added = await request.post('/api/mcp-servers', {
      headers: OWN,
      data: {
        name,
        command: ['python', '-m', module],
        env: { PYTHONPATH: [plans, REPO_ROOT].join(path.delimiter), FAKE_MCP_PLAN: plan(name, tools) },
      },
    })
    expect(added.status()).toBe(201)
    const { id } = await added.json()
    const read = await request.post(`/api/mcp-servers/${id}/read`, { headers: OWN, data: { osv: false } })
    expect((await read.json()).server.read_error).toBeNull()
    return id as string
  }
  const trust = (id: string, marks?: Record<string, string>) =>
    request.patch(`/api/mcp-servers/${id}`, { headers: OWN, data: { trusted: true, ...(marks && { marks }) } })
  const browserTools = [
    tool('take_screenshot', 'Takes a picture of the page'),
    tool('read_console', 'Reads the console'),
  ]
  const ids = [
    await serve('browser-tools', browserTools),
    await serve('github', [
      tool('list_issues', 'Lists the issues of a repository'),
      tool('create_issue', 'Opens an issue'),
    ]),
    await serve('postgres', [
      tool('query', 'Runs a read-only SQL query'),
      tool('list_tables', 'Lists the tables'),
      tool('describe', 'Shows a table’s columns'),
      tool('vacuum', 'Reclaims storage'),
    ]),
  ]
  const [browserId, , postgresId] = ids
  expect((await trust(browserId)).ok()).toBe(true)
  expect((await trust(postgresId, { query: 'free', list_tables: 'free', describe: 'ask', vacuum: 'off' })).ok()).toBe(
    true,
  )
  // One turned off, and one only added: nothing of it started.
  const wiki = await serve('wiki', [tool('search', 'Searches the wiki')])
  expect(
    (await request.patch(`/api/mcp-servers/${wiki}`, { headers: OWN, data: { enabled: false, trusted: true } })).ok(),
  ).toBe(true)
  const context7 = await request.post('/api/mcp-servers', {
    headers: OWN,
    data: { name: 'context7', command: ['npx', '-y', '@upstash/context7-mcp@4.9.19'] },
  })
  ids.push(wiki, (await context7.json()).id)
  // Two skills, uploaded (a folder's path would name this machine's folders).
  const upload = (name: string, line: string, text: string) =>
    request.post('/api/skills', {
      headers: OWN,
      data: {
        upload: {
          files: [
            {
              path: `${name}/SKILL.md`,
              data: Buffer.from(`---\nname: ${name}\ndescription: ${line}\n---\n${text}\n`).toString('base64'),
            },
          ],
        },
      },
    })
  const skills = [
    await upload('release-notes', 'Writes a CHANGELOG entry in the user’s words.', 'Added, Changed, Fixed.'),
    await upload('systematic-debugging', 'Finds the root cause before a fix.', 'Read, repeat, find what changed.'),
  ]
  const skillIds = await Promise.all(skills.map(async added => ((await added.json()) as { id: string }).id))
  // The Coder is given postgres: its card names it.
  type Given = { id: string; name: string; mcp: string[] }
  const coder = ((await (await request.get('/api/roles')).json()) as Given[]).find(role => role.name === 'Coder')!
  const give = (mcp: string[]) => request.patch(`/api/roles/${coder.id}`, { headers: OWN, data: { mcp } })
  expect((await give([...coder.mcp, 'postgres'])).ok()).toBe(true)
  try {
    await nameChat(page, await openChat(page), 'Write the release notes')
    // (A server's trust taken back is known from a reading on the page: the plan grows a tool, then it is read there.)
    writeFileSync(
      path.join(plans, 'browser-tools.json'),
      JSON.stringify({
        record: path.join(plans, 'record.jsonl'),
        without: OWN_TOOLS,
        more: [...browserTools, tool('evaluate', 'Runs a script in the page')],
      }),
    )
    await rail(page, 'Tools').click()
    const head = (name: string) => page.getByRole('button', { name: new RegExp(`^${name} `) })
    await head('browser-tools').click()
    await page.getByRole('button', { name: 'Read its tools' }).click()
    await expect(head('browser-tools')).toContainText('Changed: look again')
    await page.getByRole('button', { name: 'See the difference' }).click()
    await expect(page.getByText(/^New: evaluate\./)).toBeVisible()
    await expect(page.getByRole('tab', { name: 'Servers 2 watching' })).toBeVisible()
    // (The open panel whole: its list of roles, open while no agent has the server, folded.)
    await page.getByRole('button', { name: 'Choose which agents', expanded: true }).click()
    await page.mouse.move(2, 2)
    await page.setViewportSize({ width: 1280, height: 780 })
    await picture(page, 'tools-servers')
    // the trusted one's panel: its tools, each with its three marks
    await head('postgres').click()
    await page.getByRole('button', { name: 'Choose which tools' }).click()
    await expect(page.getByRole('table', { name: 'Tools of postgres' })).toBeVisible()
    // (Taller than the window: a window it fits in, so that the page's own scroll box does not cut it.)
    await page.setViewportSize({ width: 1280, height: 1400 })
    await picture(page.locator('#tools-panel-servers .open-panel'), 'tools-server-open')
    await page.setViewportSize({ width: 1280, height: 800 })

    await page.getByRole('tab', { name: /^KOLONİ’s tools/ }).click()
    await expect(page.getByRole('region', { name: 'KOLONİ’s tools' })).toBeVisible()
    const scene = page.getByRole('tab', { name: /^Look things up/ })
    await scene.click()
    await scene.evaluate(it => Promise.all(it.getAnimations({ subtree: true }).map(one => one.finished)).then(() => {}))
    await page.setViewportSize({ width: 1280, height: 640 })
    await picture(page, 'tools-koloni')

    // The Coder and the Orchestrator read release-notes: their bees sit on its jar.
    await rail(page, 'Canvas').click()
    await messageBox(page).fill('Ask a sub-agent in the Coder role to do this: read the release-notes skill')
    await page.getByRole('button', { name: 'Send', exact: true }).click()
    const chat = page.getByRole('region', { name: 'Chat' })
    await expect(chat.getByRole('button', { name: /Coder.*release-notes/ })).toContainText('done', { timeout: 20_000 })
    await say(page, 'Read the release-notes skill', 'The skill is read.')
    await rail(page, 'Tools').click()
    await page.getByRole('tab', { name: /^Skills/ }).click()
    await expect(page.getByRole('button', { name: /^Release notes/ })).toContainText('Coder, Orchestrator')
    await page.getByRole('button', { name: /^Release notes/ }).click()
    await expect(page.getByRole('region', { name: /^Writes a CHANGELOG entry/ })).toBeVisible()
    await page.setViewportSize({ width: 1280, height: 900 })
    await picture(page, 'tools-skills')
  } finally {
    for (const id of ids) await request.delete(`/api/mcp-servers/${id}`, { headers: OWN })
    await give(coder.mcp)
    for (const id of skillIds) await request.delete(`/api/skills/${id}`, { headers: OWN })
    rmSync(plans, { recursive: true, force: true })
  }
})

test.describe('the guide’s videos', () => {
  test.use({ viewport: FRAME })

  test('Work: what waits in two chats, answered on the page', async ({ page, browser }) => {
    test.setTimeout(90_000)
    // (0.2.1: a command waits on no card - a question still does)
    for (const words of ['Which greeting for the front page?', 'Which greeting for the newsletter?']) {
      const id = await openChat(page)
      expect(
        (
          await page.request.patch(`/api/conversations/${id}`, { headers: OWN, data: { permission_mode: 'full_auto' } })
        ).ok(),
      ).toBe(true)
      await say(page, words, 'Which greeting should I use?')
    }
    await video(browser, 'ready', async (shown, poster) => {
      await beat(shown, 500)
      // (the line under the box: what waits elsewhere, and the way to Work)
      await shown.locator('.composer-waits').click()
      const newsletter = await waitingCard(shown, /the newsletter/)
      await poster()
      await beat(shown)
      await newsletter.getByRole('button', { name: 'hello' }).click()
      await expect(newsletter).toHaveCount(0, { timeout: 15_000 })
      const row = await waitingCard(shown, /the front page/)
      await beat(shown)
      await row.getByRole('button', { name: 'Open chat' }).click()
      // (the question's card is under the messages, not among them)
      const chat = shown.getByRole('region', { name: 'Chat', exact: true })
      await beat(shown)
      const card = chat.getByRole('form', { name: 'Orchestrator asks' })
      await card.getByRole('radio', { name: 'hey' }).check()
      await card.getByRole('button', { name: 'Submit' }).click()
      await expect(chat.getByText('Going with hey.')).toBeVisible({ timeout: 15_000 })
    })
  })
})

// --- 0.1.12, Candidates and Evolve from the chat (docs/use/candidates.md) -------------------------------------------------
test.describe('Candidates from the chat (0.1.12)', () => {
  test('the / menu offers candidates and evolve', async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 766 }) // (the menu is half as high: it ends under a whole row)
    await openFreshConversation(page, { leadWrites: false, root: (await shop(page)).root })
    const chat = page.getByRole('region', { name: 'Chat' })
    await page.getByLabel('Message', { exact: true }).fill('/')
    await expect(chat.getByRole('option', { name: /^\/candidates/ })).toBeVisible()
    await expect(chat.getByRole('option', { name: /^\/evolve/ })).toBeVisible()
    await cropped(page, 'candidates-chat', [chat.getByRole('listbox'), chat.locator('.composer')])
  })
})

test('talking while agents work: the answer ends, the Coder works on, the line over the chat', async ({ page }) => {
  // (0.2.0, as 92: the Coder goes on after the answer, on a git branch of its own)
  const id = await openChat(page)
  await page.request.patch(`/api/conversations/${id}`, { data: { permission_mode: 'full_auto' }, headers: OWN })
  // (exact: At work in this chat is a region too)
  const chat = page.getByRole('region', { name: 'Chat', exact: true })
  const box = page.getByRole('textbox', { name: 'Message', exact: true })
  // (a Coder in the background, held till it is stopped: `guideHolds`)
  await box.fill('Have a Coder tidy the checkout.')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(chat.getByText('The Coder is at work on it, on a branch of its own.')).toBeVisible({ timeout: 20_000 })
  // (its answer is over: your word is answered at once, in an answer of its own)
  await box.fill('How far is it?')
  await chat.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(chat.getByText('It is still at work on checkout.py.')).toBeVisible({ timeout: 20_000 })
  const line = chat.getByRole('button', { name: /^1 agent at work/ })
  await line.click()
  await expect(chat.getByRole('region', { name: 'At work in this chat' })).toBeVisible()
  await box.fill('Keep the words on the button as they are.')
  await settled(page)
  await picture(chat, 'talk-while-agents-work')
  await box.fill('')
  await chat.getByRole('region', { name: 'At work in this chat' }).getByRole('button', { name: 'Stop Coder' }).click()
  await expect(line).toBeHidden({ timeout: 15_000 })
})

// --- 0.2.2: what the guide had no picture of ------------------------------------------------------------------------------
const chatOf = (page: Page) => page.getByRole('region', { name: 'Chat', exact: true })
/** The card of a branch that waits to be merged. */
const mergeCards = (page: Page) =>
  chatOf(page)
    .locator('.cmd-approval')
    .filter({ hasText: /Merge koloni\// })

test('the permission level’s menu', async ({ page }) => {
  await openChat(page)
  await setProject(page, { full_auto_judge: true }, (await shop(page)).root)
  await page.reload()
  const chat = chatOf(page)
  const button = chat.getByRole('button', { name: /^Permission level:/ })
  await button.click()
  const menu = chat.getByRole('dialog', { name: 'Permission level' })
  await expect(menu.getByRole('switch', { name: 'Full auto’s judge' })).toBeChecked()
  await page.setViewportSize({ width: 1280, height: 1000 }) // (nothing of the page's head behind it)
  await page.mouse.move(2, 2)
  await settled(page)
  await cropped(page, 'permission-menu', [menu, chat.locator('.composer')], 8)
})

test('a talk at work: the line over the message box', async ({ page }) => {
  const voice = await voiceModels(page)
  await openChat(page)
  const chat = chatOf(page)
  voice.hears = Array(400).fill({ state: 'hearing', partial: 'Is delivery free when the cart holds' })
  await chat.getByRole('button', { name: 'Talk', exact: true }).click()
  const line = chat.getByRole('group', { name: 'Talk' })
  await expect(line).toContainText('Is delivery free when the cart holds')
  await cropped(page, 'voice-talk', [line, chat.locator('.composer')], 6)
  await line.getByRole('button', { name: 'End' }).click()
})

test('Tools › KOLONİ’s tools: the group Computer', async ({ page }) => {
  test.skip(process.platform !== 'win32', 'the guide shows this group as it is on Windows')
  await openChat(page)
  await rail(page, 'Tools').click()
  await page.getByRole('tab', { name: /^KOLONİ’s tools/ }).click()
  await page.setViewportSize({ width: 1280, height: 1000 })
  await page.getByRole('tab', { name: /^Use this computer/ }).click()
  const group = page.locator('.open-panel').filter({ hasText: 'Where it works' })
  await expect(group.getByRole('radio', { checked: true })).toHaveCount(1)
  await picture(group, 'tools-computer')
})

test('a first piece of work: the README’s card, its diff open', async ({ page }) => {
  test.setTimeout(60_000)
  const own = await newShop(page.request, { 'README.md': null })
  try {
    await page.setViewportSize({ width: 1280, height: 940 }) // (the whole answer: no button back to the latest over it)
    await openFreshConversation(page, { root: own.root })
    await say(
      page,
      'Have a Coder add a README that explains how to run this project. I’ll look first.',
      'It waits on its card for you to look at.',
    )
    const card = mergeCards(page)
    await card.locator('summary', { hasText: 'README.md' }).click()
    await expect(card.getByText('python shop.py')).toBeVisible()
    await page.getByRole('tab', { name: 'Canvas', exact: true }).click()
    await card.evaluate(el => el.scrollIntoView({ block: 'end' }))
    await settled(page)
    await picture(page, 'first-merge')
  } finally {
    await own.drop()
  }
})

test('an approved plan’s steps on the canvas: three at work, then one sent back', async ({ page }) => {
  test.setTimeout(90_000)
  const own = await newShop(page.request)
  try {
    letMapOn(1)
    await openFreshConversation(page, { root: own.root })
    await setProject(page, { spawn_max_parallel: 3 }, own.root)
    await say(page, 'Let customers keep a delivery address, but show me a plan first', 'The plan is on its card.')
    await chatOf(page)
      .locator('.cmd-approval')
      .getByRole('button', { name: /^Approve/ })
      .click()
    const canvas = page.locator('.canvas-flow')
    await expect(canvas.locator('.step-agent-run', { hasText: MODEL_NAME })).toHaveCount(3, {
      timeout: 30_000,
    })
    await settled(page)
    await cropped(page, 'canvas-steps', await canvas.locator('.react-flow__node').all())
    letMapOn(4)
    await answerAsk(chatOf(page), 'Yes')
    await expect(canvas.locator('.edge-arc')).toHaveText('2 findings', { timeout: 30_000 })
    await expect(canvas.locator('.plan-step-run')).toHaveCount(1) // (the one that asked is back)
    await settled(page)
    // (a small margin: what stands above the map is not in it)
    await cropped(page, 'canvas-steps-back', await canvas.locator('.react-flow__node, .edge-arc').all(), 4)
    letMapOn(6)
    await expect(canvas).toContainText(/All 6 done, in /, { timeout: 30_000 })
  } finally {
    await own.drop()
  }
})

test('a branch’s card', async ({ page }) => {
  test.setTimeout(60_000)
  const own = await newShop(page.request)
  try {
    await openFreshConversation(page, { root: own.root })
    await page.setViewportSize({ width: 1280, height: 1300 })
    await say(page, 'Add discount codes to the cart, with a test. I want to look first.', 'The work waits on its card.')
    const card = mergeCards(page)
    await card.locator('summary', { hasText: 'test_cart.py' }).click()
    await expect(card.getByText('test_a_discount_code')).toBeVisible()
    await picture(card, 'branch-card')
  } finally {
    await own.drop()
  }
})

test('the candidates of one round, with KOLONİ’s order', async ({ page }) => {
  test.setTimeout(120_000)
  const own = await newShop(page.request)
  try {
    const measured = { measure_command: 'python measure.py' }
    expect((await page.request.patch(`/api/projects/${own.id}`, { headers: OWN, data: measured })).ok()).toBe(true)
    const id = await openFreshConversation(page, { root: own.root })
    await setProject(page, { spawn_max_parallel: 3 }, own.root)
    await page.setViewportSize({ width: 1280, height: 1000 })
    const box = page.getByLabel('Message', { exact: true })
    await box.fill('/candidates 3 make the search faster')
    await box.press('Enter')
    await expect(chatOf(page).getByText('I took in Coder 2’s')).toBeVisible({ timeout: 90_000 })
    await nameChat(page, id, 'Make the search faster')
    await expect(mergeCards(page)).toHaveCount(2)
    await settled(page)
    const order = chatOf(page).getByText(/^KOLONİ.s order of the 3 candidates/)
    await expect(order).toBeVisible()
    // (One card at a time stands over the message box, "1 of 2".)
    await cropped(page, 'candidates-order', [chatOf(page)], 0)
  } finally {
    await own.drop()
  }
})

test('the line of GitHub’s checks KOLONİ watches', async ({ page }) => {
  const own = await newShop(page.request)
  try {
    const id = await openFreshConversation(page, { root: own.root })
    await say(page, 'The courier collects our parcels at 16:00.', 'Noted: the courier comes at 16:00.')
    // (No GitHub and no gh here: the watch is written into the test server's own database, as watch_ci keeps one; the
    // server never read it at its start, so nothing asks GitHub for it.)
    const conv = await (await page.request.get(`/api/conversations/${id}`)).json()
    const watch = [id, conv.runs[0].id, conv.agents[0].id, own.id]
    const insert = [
      'import sqlite3, sys, uuid',
      'db = sqlite3.connect(sys.argv[1], timeout=20)',
      "names = 'id, conversation_id, run_id, agent_id, project_id, repo, pull_request, branch, [commit], status, done, total, created_at'",
      "more = ('shop/shop', 12, 'discount-codes', '0' * 40, 'watching', 8, 49, '2026-01-01 00:00:00.000000')",
      'db.execute(f\'insert into ci_watches ({names}) values ({", ".join("?" * 13)})\', (uuid.uuid4().hex, *sys.argv[2:], *more))',
      'db.commit()',
    ].join('\n')
    execFileSync(PYTHON, ['-c', insert, path.join(E2E_ROOT, 'data', 'koloni.db'), ...watch])
    await page.reload()
    const line = chatOf(page).locator('.ci-line')
    await expect(line).toContainText('Watching GitHub’s checks of #12 · 8 of 49 done')
    await picture(line, 'ci-line')
    await line.getByRole('button', { name: /^Stop watching/ }).click()
    await expect(line).toHaveCount(0)
  } finally {
    await own.drop()
  }
})

test('the Workspace: what changed beside the list, and three lines of a file picked', async ({ page }) => {
  await page.setViewportSize({ width: 1580, height: 800 })
  const own = await newShop(page.request, { 'ideas.md': 'Gift cards\n' })
  const put = (name: string, text: string) => writeFileSync(path.join(own.root, name), text)
  try {
    put('cart.py', DISCOUNTED['cart.py'])
    put('test_cart.py', DISCOUNTED['test_cart.py'])
    put('codes.md', '# Codes\n\nTEN takes ten percent off.\n')
    rmSync(path.join(own.root, 'ideas.md'))
    await openFreshConversation(page, { root: own.root })
    await say(page, 'Review the cart: is the total right?', 'Shall I have a Coder fix that?')
    await page.getByRole('tab', { name: /^Workspace/ }).click()
    const space = page.getByRole('region', { name: 'Workspace' })
    await expect(space.getByText(/^4 files, \d+ lines added, \d+ removed, since the last commit$/)).toBeVisible()
    await page.mouse.move(2, 2)
    await settled(page)
    await picture(page, 'workspace')
    await space.getByRole('treeitem', { name: /^cart\.py/ }).click()
    const number = (line: number) => space.locator(`[data-line="${line}"] .diff-no`).last()
    await number(14).hover()
    await page.mouse.down()
    await number(16).hover()
    await page.mouse.up()
    await expect(space.getByRole('button', { name: 'Ask about these lines' })).toBeVisible()
    await page.mouse.move(2, 2)
    await settled(page)
    await picture(page, 'workspace-file')
  } finally {
    await own.drop()
  }
})

test('Source control: the full page on a ticked file’s lines', async ({ page }) => {
  test.setTimeout(90_000)
  await page.setViewportSize({ width: 1580, height: 800 })
  const own = await newShop(page.request, { 'README.md': '# Tea shop\n' })
  const put = (name: string, text: string) => writeFileSync(path.join(own.root, name), text)
  const git = own.git
  try {
    git('tag', 'opening-day')
    git('switch', '-q', '-c', 'feat/search')
    put('search.py', SHOP['search.py'].replace('def find(products, word):', 'def find(products, word=""):'))
    git('commit', '-q', '-am', 'Search with no word')
    git('switch', '-q', 'main')
    put('README.md', '# Tea shop\n\nA small web shop for tea.\n')
    git('commit', '-q', '-am', 'Say what the shop sells')
    git('merge', '-q', '--no-ff', 'feat/search', '-m', 'Merge feat/search')
    const origin = `${own.root}-origin.git`
    git('init', '-q', '--bare', '-b', 'main', origin)
    git('remote', 'add', 'origin', origin)
    git('push', '-q', '-u', 'origin', 'main')
    put('checkout.py', SHOP['checkout.py'].replace('the cart is empty', 'the cart is empty: nothing to pay'))
    git('commit', '-q', '-am', 'Say why an empty cart cannot be paid')
    put('ideas.md', 'Gift cards\n')
    git('stash', 'push', '-q', '--include-untracked', '-m', 'gift cards')
    put('cart.py', DISCOUNTED['cart.py'])
    put('test_cart.py', DISCOUNTED['test_cart.py'])
    git('add', 'cart.py', 'test_cart.py')
    put('README.md', '# Tea shop\n\nA small web shop for tea, with discount codes.\n')
    put('ideas.md', 'A code for each season\n')
    put('.env', 'TOKEN=made-up-for-the-test\n')
    await openFreshConversation(page, { root: own.root })
    await say(page, 'Review the cart: is the total right?', 'Shall I have a Coder fix that?')
    const READ = { timeout: 15_000 }
    const opener = page.getByRole('button', { name: /^Changes: Source Control/ })
    await expect(opener).toBeVisible(READ)
    if ((await opener.getAttribute('aria-pressed')) !== 'true') await opener.click()
    const small = page.getByRole('complementary', { name: 'Source control' })
    await small.getByRole('textbox', { name: 'Commit message' }).fill('Add discount codes to the cart')
    await small.getByRole('button', { name: 'Full page' }).click()
    const full = page.getByRole('region', { name: 'Source control', exact: true })
    await full.getByRole('button', { name: 'cart.py', exact: true }).click(READ)
    await expect(full.getByRole('region', { name: 'cart.py', exact: true })).toContainText('TEN', READ)
    await page.mouse.move(2, 2)
    await settled(page)
    await picture(page, 'source-control')
    await full.getByRole('button', { name: 'Back to the chat' }).click()
    await opener.click()
  } finally {
    await own.drop()
  }
})
