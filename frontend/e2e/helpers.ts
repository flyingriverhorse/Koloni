// What several specs share. Not a spec itself: Playwright runs only *.spec.ts.
import { execFileSync } from 'node:child_process'
import { cpSync, mkdirSync, readdirSync, rmSync, writeFileSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { type APIRequestContext, expect, type Locator, type Page } from '@playwright/test'
import { APP_PORT, APP_URL, PAGE_KEY, PROJECT_DIR, REPO_ROOT } from './paths.mjs'

/** What only the user may change is taken only from the app's own page, which says where it is from. */
export const OWN = { Origin: APP_URL }

/** The page as the link in KOLONİ's window opens it, with the key (slice 94). */
export const LINK = `/#key=${PAGE_KEY}`

/** The e2e's project, made one as the folder button makes it (slice 86a: there is no setup page); one that is already is answered with. */
export async function e2eProject(page: Page, root = PROJECT_DIR): Promise<string> {
  const made = await page.request.post('/api/projects', { data: { root_path: root }, headers: OWN })
  expect(made.ok()).toBe(true)
  return (await made.json()).id
}

/**
 * A project that is a git repository of its own, made anew: the e2e project's files committed on `main`, in a folder
 * outside the checkout (0.2.0: every agent the Orchestrator opens works on a git branch of its own, which git holds
 * only at a repository's top folder - the e2e project is a folder inside the checkout's, where each agent works in the
 * project itself). For a spec whose agents' work waits on a branch card; `files`: more of its own, committed too.
 */
export function repoProject(name: string, files: Record<string, string> = {}): string {
  const stem = `koloni-e2e-${name}-${APP_PORT}-`
  // (A folder of an earlier test may still be held by the backend's watch: each call has a folder of its own, and
  // what is left of earlier runs goes where it can.)
  for (const old of readdirSync(os.tmpdir()).filter(one => one.startsWith(stem)))
    try {
      rmSync(path.join(os.tmpdir(), old), { recursive: true, force: true })
    } catch {
      // (still held: the next run's)
    }
  const root = path.join(os.tmpdir(), `${stem}${Date.now()}`)
  cpSync(PROJECT_DIR, root, { recursive: true, filter: from => path.basename(from) !== '.koloni' })
  for (const [name, text] of Object.entries(files)) writeFileSync(path.join(root, name), text)
  gitOf(root, 'e2e', 'first')
  return root
}

/** The folder `root` made a git repository, its files committed on `main` by `who`. Returns git in it. */
export function gitOf(root: string, who: string, first: string) {
  // (Nothing of this machine's own git settings - a signing key, a hook - in its commits; KOLONİ commits as it.)
  const git = (...args: string[]) => void execFileSync('git', args, { cwd: root, stdio: 'pipe' })
  git('init', '-q', '-b', 'main')
  for (const [key, value] of [
    ['user.email', `${who}@example.com`],
    ['user.name', who],
    ['commit.gpgsign', 'false'],
    ['core.autocrlf', 'false'], // (a merge writes the bytes it was given)
    ['core.hooksPath', path.join(root, '.git', 'no-hooks')],
  ])
    git('config', key, value)
  git('add', '-A')
  git('commit', '-q', '-m', first)
  return git
}

/** The git branch an agent of the chat `cid` works on (`koloni/coder-3f2a91`), once it has one. */
export async function branchOf(page: Page, cid: string, name: string): Promise<string> {
  let branch = ''
  await expect
    .poll(
      async () => {
        const { agents } = await (await page.request.get(`/api/conversations/${cid}`)).json()
        branch = agents.find((one: { name: string }) => one.name === name)?.copy?.on_branch ?? ''
        return branch
      },
      { timeout: 15_000 },
    )
    .toMatch(/^koloni\//)
  return branch
}

/** A role of the user's own, there for one spec: `dropRole` takes it away again. */
export async function addRole(request: APIRequestContext, name: string, kind: string, tools = ['read_file']) {
  const made = await request.post('/api/roles', { headers: OWN, data: { name, tools } })
  const { id } = (await made.json()) as { id: string }
  expect((await request.patch(`/api/roles/${id}`, { headers: OWN, data: { kind } })).ok()).toBe(true)
}

export async function dropRole(request: APIRequestContext, name: string) {
  const all = (await (await request.get('/api/roles')).json()) as { id: string; name: string }[]
  for (const role of all.filter(one => one.name === name))
    expect((await request.delete(`/api/roles/${role.id}`, { headers: OWN })).ok()).toBe(true)
}

/** K-bilgi: a knowledge of the e2e's project taken off its Knowledge page (and its roles), by its topic. */
export async function dropKnowledge(request: APIRequestContext, topic: string) {
  const made = await request.post('/api/projects', { data: { root_path: PROJECT_DIR }, headers: OWN })
  const pid: string = (await made.json()).id
  for (const one of (await (await request.get(`/api/projects/${pid}/knowledge`)).json()) as {
    id: string
    project_id: string | null
    knowledge: { topic: string }
  }[])
    if (one.project_id === pid && one.knowledge.topic === topic)
      expect((await request.delete(`/api/knowledge/${one.id}?project_id=${pid}`, { headers: OWN })).ok()).toBe(true)
}

/** The app's settings (0.1.11, every project's and chat's): `PATCH /api/settings` - a project's PATCH refuses them. */
const APP = new Set([
  'full_auto_judge',
  'when_away',
  'away_minutes',
  'longest_command',
  'canary',
  'monthly_budget',
  'turn_token_limit',
  'max_agents',
  'spawn_max_parallel',
  'spawn_max_depth',
  'spawn_max_agents',
  'discussion_budget',
  'candidates_most',
  'evolve_rounds',
  'search_url',
  'search_order',
  'search_agy',
  'notify_desktop',
  'new_chat_mode',
  'new_chat_plan_first',
  'new_chat_provider_id',
  'new_chat_model_id',
])

/** The e2e project's settings, as Settings saves them: the app's to The app's PATCH (0.1.11), the rest to the project's
 *  (tek-ev: a chat follows them, and is refused them). */
export async function setProject(page: Page, data: Record<string, unknown>, root = PROJECT_DIR) {
  const id = await e2eProject(page, root)
  // (0.1.7: Test before adding is gone - an old `check_command` is the root part's own test command, as the map sets it)
  const { check_command: check, ...rest } = data
  if (typeof check === 'string') {
    const set = check.trim()
      ? await page.request.put(`/api/projects/${id}/map/test`, {
          data: { path: './', command: check.trim() },
          headers: OWN,
        })
      : await page.request.delete(`/api/projects/${id}/map/test?path=./`, { headers: OWN })
    expect(set.ok()).toBe(true)
  }
  const app = Object.fromEntries(Object.entries(rest).filter(([key]) => APP.has(key)))
  const own = Object.fromEntries(Object.entries(rest).filter(([key]) => !APP.has(key)))
  if (Object.keys(app).length)
    expect((await page.request.patch('/api/settings', { data: app, headers: OWN })).ok()).toBe(true)
  if (Object.keys(own).length)
    expect((await page.request.patch(`/api/projects/${id}`, { data: own, headers: OWN })).ok()).toBe(true)
}

/** The app's settings as every spec starts with them (0.1.11: the app's, not the e2e project's - so what one spec
 *  changes would reach the next: each fresh chat puts them back, and a spec that opens none after a change calls
 *  `putAppBack`). Every one the app has (`AppSettings`), each as a
 *  new KOLONİ has it unless said why not. The sub-agent settings as a new project had them before 0158 (0147). */
const APP_DEFAULTS = {
  longest_command: 0,
  canary: true,
  spawn_max_depth: 2,
  spawn_max_agents: 6,
  spawn_max_parallel: 2,
  // (a new KOLONİ's are the Orchestrator after 5 minutes; the specs written before 0.1.11 wait for the user's word)
  when_away: 'waits',
  away_minutes: 10,
  discussion_budget: null,
  candidates_most: 3,
  evolve_rounds: 4,
  monthly_budget: null,
  max_agents: null,
  turn_token_limit: null,
  search_url: '',
  search_order: 'builtin',
  search_agy: false,
  notify_desktop: false,
  // (Full auto's judge, 0.1.9: off - a command then runs with no look and no record (0.2.1: never a card); the specs
  // written before it read those chats; the judge's own, 109 and 02, turn it on with a Judge model - `judgeOn`.)
  full_auto_judge: false,
  // (slice 4: what a new chat starts with - as a new KOLONİ has it; `openFreshConversation` makes its chat after putting
  // them back)
  new_chat_mode: 'full_auto',
  new_chat_plan_first: 'off',
  new_chat_provider_id: null,
  new_chat_model_id: null,
}

/** The Orchestrator's write tiles. */
const WRITES = ['write_file', 'edit_file', 'diagram_image']

/** Full auto's judge on, its Judge model the fake model (given the Fast tier it is chosen from): the stand-in judge
 *  (fake-model.mjs) finds a command with JUDGE-RISKY risky, any other fine. Returns what puts it all back. */
export async function judgeOn(request: APIRequestContext) {
  type Model = { name: string; tier: string | null }
  const providers = (await (await request.get('/api/providers')).json()) as {
    id: string
    name: string
    models: Model[]
  }[]
  const local = providers.find(p => p.name === 'Local')!
  const models = [...local.models.filter(m => m.name !== 'fake-qwen'), { name: 'fake-qwen', tier: 'fast' }]
  expect((await request.patch(`/api/providers/${local.id}`, { headers: OWN, data: { models } })).ok()).toBe(true)
  const judge = { provider_id: local.id, model_id: 'fake-qwen' }
  expect((await request.put('/api/judge', { headers: OWN, data: judge })).ok()).toBe(true)
  expect((await request.patch('/api/settings', { headers: OWN, data: { full_auto_judge: true } })).ok()).toBe(true)
  return async () => {
    const none = { provider_id: null, model_id: null }
    expect((await request.put('/api/judge', { headers: OWN, data: none })).ok()).toBe(true)
    const back = { models: local.models }
    expect((await request.patch(`/api/providers/${local.id}`, { headers: OWN, data: back })).ok()).toBe(true)
    expect((await request.patch('/api/settings', { headers: OWN, data: { full_auto_judge: false } })).ok()).toBe(true)
  }
}

/** The Lead role's write tiles on (as it comes) or off - 0.2.1: its Tools tiles say whether the Orchestrator writes, and
 *  unticked it hands every change on. Kept on the role: each fresh chat says which it wants. */
export async function leadWritesTiles(request: APIRequestContext, on: boolean) {
  const roles = (await (await request.get('/api/roles')).json()) as { id: string; name: string; tools: string[] }[]
  const lead = roles.find(role => role.name === 'Lead')!
  const tools = on ? [...new Set([...lead.tools, ...WRITES])] : lead.tools.filter(tool => !WRITES.includes(tool))
  if (tools.length === lead.tools.length) return
  expect((await request.patch(`/api/roles/${lead.id}`, { data: { tools }, headers: OWN })).ok()).toBe(true)
}

/**
 * A new conversation in the e2e's project - or the project at `root` (`repoProject`) -, opened: KOLONİ opens on the chat with the latest activity, which this one is made.
 * `leadWrites`: the fake Lead writes files itself in most specs, as the Orchestrator as it comes does; a spec whose Lead
 * hands every change on asks for its write tiles unticked (`leadWritesTiles`).
 */
export async function openFreshConversation(page: Page, { leadWrites = true, root = PROJECT_DIR } = {}) {
  const pid = await e2eProject(page, root)
  // Every chat follows the app's settings: an earlier spec's are put back to the defaults.
  await setProject(page, APP_DEFAULTS, root)
  await leadWritesTiles(page.request, leadWrites)
  const made = await page.request.post('/api/conversations', { data: { project_id: pid }, headers: OWN })
  expect(made.ok()).toBe(true)
  const id: string = (await made.json()).id
  // Under load an earlier test's work (a turn ending) can touch its chat after this one was made, and the page
  // opens that one instead: so ours is touched again - any change but putting away is activity - and the page
  // opened again, a few times.
  for (let tries = 1; ; tries++) {
    // (before anything is sent; a project's chat is refused its project's settings, so a setting of its own)
    const patched = await page.request.patch(`/api/conversations/${id}`, { data: { plan_first: false }, headers: OWN })
    expect(patched.ok()).toBe(true)
    // The open chat is the one whose views are listed: a plain GET of a chat is no sign, the page reads every
    // other chat where something waits too, while Work or Chats is shown - and a spec once took one of those for its own.
    const opened = page.waitForResponse(
      r =>
        r.request().method() === 'GET' && /^\/api\/conversations\/[0-9a-f]{32}\/views$/.test(new URL(r.url()).pathname),
    )
    // (Away first: on the app already, the link differs only by its #key and would not load the page again.)
    await page.goto('about:blank')
    await page.goto(LINK)
    const first = await opened
    if (new URL(first.url()).pathname === `/api/conversations/${id}/views` && first.ok()) break
    expect(tries, `the page opened ${first.url()}, not ${id}`).toBeLessThan(3)
  }
  // (Its views listed: what an agent shows from now on is new, and opens Workspace by itself - slice 42c.)
  await messageBox(page).waitFor()
  return id
}

/** The app's settings put back as every spec starts with them (`APP_DEFAULTS`), the Lead writing itself: by each spec
 *  that changes one (`test.afterAll`, or `afterEach`) - they outlive the spec, where a project's did not. */
export async function putAppBack(request: APIRequestContext) {
  const back = await request.patch('/api/settings', { data: APP_DEFAULTS, headers: OWN })
  expect(back.ok(), await back.text()).toBe(true)
  await leadWritesTiles(request, true)
}

/** The message box, by its own name alone: an agent's **Message {name}** button (0.1.11) holds the word too. */
export const messageBox = (scope: Page | Locator) => scope.getByLabel('Message', { exact: true })

/** Wait until the canvas has finished fitting itself to the turn. */
export async function settled(page: Page) {
  const viewport = () => page.locator('.react-flow__viewport').evaluate(el => (el as HTMLElement).style.transform)
  let last = ''
  await expect
    .poll(
      async () => {
        const [was, now] = [last, await viewport()]
        last = now
        return was === now
      },
      { intervals: [300] },
    )
    .toBe(true)
}

export async function say(page: Page, message: string, answer: string | RegExp) {
  await messageBox(page).fill(message)
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(page.getByRole('region', { name: 'Chat' }).getByText(answer).last()).toBeVisible({ timeout: 20_000 })
}

/** The chat's permission level, chosen in its menu by the comb's button under the message box (0.1.5). */
export async function level(page: Page, mode: 'full_auto' | 'full_access') {
  const chat = page.getByRole('region', { name: 'Chat' })
  const name = { full_auto: 'Full auto', full_access: 'Full access' }[mode]
  await chat.getByRole('button', { name: /^Permission level:/ }).click()
  // (It is checked once the server has the level, as the button then says.)
  await chat.getByRole('dialog', { name: 'Permission level' }).getByRole('menuitemradio', { name }).click()
  // (Full access the first time in this browser: its one-time confirm)
  const confirm = chat.getByRole('alertdialog').getByRole('button', { name: 'Use Full access' })
  if (mode === 'full_access') await confirm.click({ timeout: 3000 }).catch(() => {}) // (asked before: none)
  await page.keyboard.press('Escape')
  await expect(chat.getByRole('button', { name: `Permission level: ${name}` })).toBeVisible()
}

/** Opens every finished turn's folded steps in the chat ("Completed N steps", 0.1.5), so what they hold can be read. */
export async function steps(chat: Locator) {
  for (const summary of await chat.locator('details.turn-steps:not([open]) > summary').all()) await summary.click()
}

/** `row` in sight in the chat: a turn may end and fold its steps at any moment, so the folds are opened until it is. */
export async function seeRow(chat: Locator, row: Locator, timeout = 20_000) {
  await expect(async () => {
    await steps(chat)
    await expect(row.first()).toBeVisible({ timeout: 1000 })
  }).toPass({ timeout })
}

/** The open project's tab, over the canvas. */
export const projectTab = (page: Page) =>
  page.getByRole('tablist', { name: 'Open projects' }).getByRole('tab', { selected: true })

/** What the open project's tab opens (0.2.3): its folder, branch, the chat's other folders, the part to work in. */
export async function projectPanel(page: Page) {
  await projectTab(page).click()
  return page.getByRole('dialog', { name: 'This project' })
}

/** The open chat's Project page (0.1.11), opened from its project's panel in a window over the chat: its form.
 *  Its ✕ (`closeProjectPage`) or Esc closes it. */
export async function projectPage(page: Page) {
  await (await projectPanel(page)).getByRole('button', { name: 'Project page', exact: true }).click()
  return page.getByRole('dialog', { name: /^Project · / }).getByRole('form', { name: 'Project page' })
}

/** The Project page's window closed by its ✕ - nothing changed in it, so nothing is asked. */
export async function closeProjectPage(page: Page) {
  await page.getByRole('button', { name: 'Close the project page' }).click()
  await expect(page.getByRole('dialog', { name: /^Project · / })).toHaveCount(0)
}

/** Settings › Voice (this browser's), opened from ⚙ on the rail; ⚙ again closes it. */
export async function voiceSettings(page: Page) {
  await appSettings(page, 'Voice')
  return page.getByRole('region', { name: 'Voice', exact: true })
}

/** Settings' sections, in their order (0.1.11: one list, no levels). */
export type Section =
  'How agents work' | 'When you’re asked' | 'Limits and money' | 'Memory and web' | 'Voice' | 'Your data'

/** Settings at a section, opened from ⚙ on the rail; that section. ⚙ again closes it. */
export async function appSettings(page: Page, section: Section) {
  await page.getByRole('navigation', { name: 'Main' }).getByRole('button', { name: 'Settings' }).click()
  await page
    .getByRole('navigation', { name: 'Settings sections' })
    .getByRole('button', { name: section, exact: true })
    .click()
  return page.getByRole('region', { name: section, exact: true })
}

/** The settings of a section few need, opened where they are folded. */
export async function rarelyNeeded(section: Locator) {
  const fold = section.getByRole('button', { name: /^Rarely needed/ })
  if ((await fold.getAttribute('aria-expanded')) !== 'true') await fold.click()
}

/** What was changed in Settings is saved (a field as it is left, the rest at once), and none of it was refused. */
export async function settingsSaved(page: Page) {
  const settings = page.getByRole('region', { name: 'Settings', exact: true })
  await settings.evaluate(() => (document.activeElement as HTMLElement | null)?.blur())
  await expect(settings.getByText(/^Saved\. /)).toBeVisible()
  await expect(settings).toHaveAttribute('aria-busy', 'false')
  await expect(settings.getByText(/^Not saved/)).toHaveCount(0)
}

/** What was changed in Settings is saved, and Settings closed: back on the canvas. */
export async function saveSettings(page: Page) {
  await settingsSaved(page)
  await page.getByRole('button', { name: 'Close settings' }).click()
  await expect(page.getByRole('region', { name: 'Settings', exact: true })).toHaveCount(0)
}

/** What runs without asking in the open chat with a folder: on its Project page (0.1.11), the rules shown. */
export async function projectRules(page: Page) {
  const form = await projectPage(page)
  await form.getByRole('button', { name: 'Show the rules' }).click()
  return form
}

/** Recent, opened from its button in the canvas's row where it is not open (slice 38b; 107). */
export async function openTurns(page: Page) {
  const button = page.getByRole('button', { name: /^Recent/ })
  if ((await button.getAttribute('aria-expanded')) !== 'true') await button.click()
  return page.getByRole('complementary', { name: 'Recent' })
}

/**
 * The part of the canvas the chat and the canvas's buttons (bottom right, K-66-kalan) do not cover, on the
 * screen: the largest of what is beside the chat left of the buttons, beside it above them, and above the
 * chat (slice 38b). The canvas fits and centres its turn there.
 */
export async function freeOfChat(page: Page) {
  const [stage, chat, buttons] = await Promise.all(
    ['.canvas-flow', '.chat', '.react-flow__controls'].map(async s => (await page.locator(s).boundingBox())!),
  )
  const right = chat.x + chat.width
  const pieces = [
    { x: right, y: stage.y, width: buttons.x - right, height: stage.height },
    { x: right, y: stage.y, width: stage.x + stage.width - right, height: buttons.y - stage.y },
    { x: stage.x, y: stage.y, width: stage.width, height: Math.min(chat.y, buttons.y) - stage.y },
  ]
  return pieces.reduce((best, piece) => (piece.width * piece.height > best.width * best.height ? piece : best))
}

/** A click on the empty canvas, at its top just right of the chat: open, the chat is a column over its left edge (0.1.4). */
export async function clickCanvas(page: Page) {
  const [canvas, chat] = await Promise.all(
    ['.canvas-flow', '.chat'].map(async s => (await page.locator(s).boundingBox())!),
  )
  await page.locator('.canvas-flow').click({ position: { x: chat.x + chat.width - canvas.x + 5, y: 5 } })
}

export const rail = (
  page: Page,
  name: 'Agents' | 'Canvas' | 'Chats' | 'Memory' | 'Models' | 'Settings' | 'Tools' | 'Usage' | 'Work',
) => page.getByRole('navigation', { name: 'Main' }).getByRole('button', { name, exact: true })

/** On Work, the waiting card of this name, brought up by its cell: one card is shown at a time (0.2.4), the rest are drawn,
 *  hidden. Ready to be pressed: a card that came a moment ago takes no press. */
export async function waitingCard(page: Page, name: RegExp) {
  const waits = page.getByRole('region', { name: 'Waits for you now' })
  const card = waits.locator('.wk-cards').getByRole('group', { name, includeHidden: true })
  await expect(async () => {
    const at = await card.evaluate(li => [...li.parentElement!.children].indexOf(li))
    if (!(await card.isVisible())) await waits.locator('.wk-pips button').nth(at).click()
    await expect(card).toBeVisible({ timeout: 1_000 })
  }).toPass({ timeout: 20_000 })
  await expect(waits.locator('.wk-now')).toHaveAttribute('aria-busy', 'false')
  return card
}

/** On the Models page, a provider's settings beside its frame, at one of their tabs. */
export async function openProvider(page: Page, name: string, tab = 'Models') {
  await page.getByRole('button', { name: `Settings of ${name}`, exact: true }).click()
  const beside = page.getByRole('complementary', { name, exact: true })
  await beside.getByRole('tab', { name: tab, exact: true }).click()
  return beside
}

/** What of the Models page is too faint. A cell's face is drawn over its edge, which is what its background reads as: those
 *  are in theme/contrast.test.ts. */
export async function faintModels(page: Page) {
  const faint = []
  for (const part of await page.locator('.mp-top, .mp-lead, .mp-bar, .mp-key, .mp-reserve, .mp-reading').all())
    faint.push(...(await part.evaluate(contrasts)).filter(piece => piece.ratio < 4.5))
  return faint
}

/** On the Models page, Add a provider at one of its ways ("What do you have?"); a CLI's own settings unfolded. */
export async function addProvider(page: Page, way: string) {
  await page.getByRole('button', { name: 'Add a provider', exact: true }).click()
  const beside = page.getByRole('complementary', { name: 'Add a provider' })
  await beside.getByRole('button', { name: new RegExp(`^${way}`) }).click()
  await beside.getByLabel('Kind').waitFor()
  const more = beside.getByText('More settings (optional)')
  if (await more.isVisible()) await more.click()
  return beside
}

/** To-do (0.1.10): the Work page's To-do tab, from the rail's Work - its region. */
export async function todo(page: Page) {
  await rail(page, 'Work').click()
  await page.getByRole('tab', { name: /^To-do/ }).click()
  const half = page.getByRole('region', { name: /^To-do/ })
  await half.getByRole('heading', { name: /^To-do/ }).waitFor()
  return half
}

/** A card of To-do, opened: its story's panel (the tasks of no story are the card "Without a story"), beside the
 *  list. Another one's, a story's or a task's, is closed first. */
export async function story(page: Page, name: string) {
  const panel = page.getByRole('complementary', { name, exact: true })
  if (await panel.isVisible()) return panel
  const other = page.locator('.todo-panel')
  if (await other.isVisible())
    await other
      .locator('.todo-panel-head')
      .getByRole('button', { name: /^Close / })
      .click()
  const card = new RegExp(`^${name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}: \\d+ of \\d+ done$`)
  await page.getByRole('button', { name: card }).click()
  await panel.waitFor()
  return panel
}

/** On the Agents page (slice 63b): a role's card, or the Lead's strip. */
export const roleRow = (page: Page, name: string) =>
  name === 'Lead'
    ? page.getByRole('button', { name: 'Open the Orchestrator' })
    : page
        .getByRole('region', { name: 'Roles', exact: true })
        .getByRole('button', { name: new RegExp(`^${name}, o(n|ff)\\.`) })

/**
 * On the Agents page (slice 81b): a role opened, then one part of it - every answer about its model opened, on its
 * Overview -, or its Instructions or Tools tab. (Each change there is kept at once; only its words have a Save.)
 */
export async function editRole(page: Page, name: string, part: 'tiers' | 'Instructions' | 'Tools') {
  await roleRow(page, name).click()
  const panel = page.getByRole('complementary', { name: `Role ${name === 'Lead' ? 'Orchestrator' : name}` })
  await panel.getByRole('tab', { name: part === 'tiers' ? 'Overview' : part }).click()
  if (part === 'tiers')
    await panel
      .locator('details.ag-answer')
      .evaluateAll(all => all.forEach(one => ((one as HTMLDetailsElement).open = true)))
}

/** How much the first provider's own model reads, as the user's number for it; null takes it away. */
export async function sayWindow(request: APIRequestContext, tokens: number | null) {
  const [local] = await (await request.get('/api/providers')).json()
  const said = await request.put('/api/model-windows', {
    headers: OWN,
    data: { provider_id: local.id, model_id: local.default_model ?? '', context_window: tokens },
  })
  expect(said.ok()).toBe(true)
}

/**
 * A long note shows its first sentence; the rest is folded under "More" (slice 31). Opens
 * the fold that holds this text, as a reader would to read it.
 */
export async function unfold(root: Page | Locator, text: string | RegExp) {
  await root.locator('details.more', { hasText: text }).locator('summary').click()
}

/** Usage's "Where it went" as its table of numbers: of the chats, the models or who started it. */
export async function usageTable(page: Page, tab: 'Chats' | 'Models' | 'Who started it') {
  await page.getByRole('tab', { name: tab }).click()
  const where = page.getByRole('region', { name: 'Where it went' })
  // (Once a table, each tab is one.)
  await where.getByRole('button', { name: /^As (a table|bars)$/ }).waitFor()
  const asTable = where.getByRole('button', { name: 'As a table' })
  if (await asTable.isVisible()) await asTable.click()
  return where.getByRole('table')
}

/** A model's own reading on Usage, from the summary: where its price is written. */
export async function usagePrice(page: Page, model: string) {
  const reading = page.getByRole('region', { name: 'Reading' })
  await reading.getByRole('button', { name: 'Set prices' }).click()
  await reading.getByRole('button', { name: new RegExp(`^${model} `) }).click()
  return reading
}

/** Screenshots for a person to look at after a run: under runtime/, which git ignores and no run clears. */
const SHOTS = path.join(REPO_ROOT, 'runtime', 'shots')

export async function shot(target: Page | Locator, name: string) {
  mkdirSync(SHOTS, { recursive: true })
  await target.screenshot({ path: path.join(SHOTS, `${name}.png`) })
}

/**
 * Every piece of text inside `root`, with its colour, the background it is drawn on and
 * the contrast between the two by the WCAG 2 formula: relative luminance
 * L = 0.2126 R + 0.7152 G + 0.0722 B over linearised sRGB, ratio (L1 + 0.05) / (L2 + 0.05).
 * Colours are the browser's resolved ones; a see-through layer is laid over what is under it.
 * (Run in the page: it may use nothing from outside itself.)
 */
export function contrasts(root: Element) {
  type Rgba = [number, number, number, number]
  const parse = (value: string): Rgba => {
    const numbers = (value.match(/-?\d*\.?\d+(e-?\d+)?%?/g) ?? []).map(n =>
      n.endsWith('%') ? Number(n.slice(0, -1)) / 100 : Number(n),
    )
    // "color(srgb r g b / a)" is how the browser resolves color-mix(): channels from 0 to 1.
    if (value.startsWith('color(srgb')) return [numbers[0] * 255, numbers[1] * 255, numbers[2] * 255, numbers[3] ?? 1]
    if (value.startsWith('rgb')) return [numbers[0], numbers[1], numbers[2], numbers[3] ?? 1]
    throw new Error(`a colour this test cannot read: ${value}`)
  }
  const over = (top: Rgba, under: Rgba): Rgba => [
    top[0] * top[3] + under[0] * (1 - top[3]),
    top[1] * top[3] + under[1] * (1 - top[3]),
    top[2] * top[3] + under[2] * (1 - top[3]),
    1,
  ]
  const luminance = ([r, g, b]: Rgba) => {
    const linear = (channel: number) => {
      const c = channel / 255
      return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
    }
    return 0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b)
  }
  const backgroundOf = (element: Element): Rgba => {
    const layers: Rgba[] = []
    for (let at: Element | null = element; at; at = at.parentElement)
      layers.push(parse(getComputedStyle(at).backgroundColor))
    // From the page outwards in: the canvas is white where nothing at all is painted.
    return layers.reverse().reduce<Rgba>((under, layer) => over(layer, under), [255, 255, 255, 1])
  }
  const found: { text: string; cls: string; color: string; background: string; ratio: number }[] = []
  for (const element of [root, ...root.querySelectorAll('*')]) {
    const text = Array.from(element.childNodes)
      .filter(node => node.nodeType === Node.TEXT_NODE)
      .map(node => node.textContent ?? '')
      .join('')
      .trim()
    // A control that is switched off is not text to be read (WCAG 1.4.3 leaves it out).
    if (!text || element.closest(':disabled') || !(element as HTMLElement).offsetParent) continue
    const background = backgroundOf(element)
    const color = over(parse(getComputedStyle(element).color), background)
    const [light, dark] = [luminance(color), luminance(background)].sort((a, b) => b - a)
    found.push({
      text: text.slice(0, 40),
      cls: `${element.tagName.toLowerCase()}.${element.className}`,
      color: color.slice(0, 3).map(Math.round).join(','),
      background: background.slice(0, 3).map(Math.round).join(','),
      ratio: Math.round(((light + 0.05) / (dark + 0.05)) * 100) / 100,
    })
  }
  return found
}

/**
 * The colours a stylesheet names itself, apart from the theme's variables: none, for a
 * page that is to be right in both themes. Returns what it found.
 */
export function ownColours(css: string): string[] {
  const plain = css.replace(/\/\*[\s\S]*?\*\//g, '')
  const fixed = plain.match(/#[0-9a-f]{3,8}\b|\b(rgba?|hsla?|oklch|oklab|color)\([^)]*\)/gi) ?? []
  const values = Array.from(
    plain.matchAll(/(?:^|[\s;{])(?:color|background(?:-color)?|border(?:-[a-z]+)?|box-shadow|outline)\s*:\s*([^;}]+)/g),
  ).map(m => m[1])
  const named = values.filter(value =>
    /\b(white|black|gr[ae]y|red|green|blue|yellow|orange|purple|silver)\b/.test(value.replace(/var\(--[\w-]+\)/g, '')),
  )
  return [...fixed, ...named]
}

/** The agent the side panel shows, in its own window (Open window pressed): its whole story and Details are there. */
export async function windowFromPanel(page: Page): Promise<Locator> {
  await page.getByRole('complementary', { name: 'Inspector' }).getByRole('button', { name: 'Open window' }).click()
  return page.getByRole('region', { name: 'Agent window' })
}

/** One of an agent's folds, in the panel or its window, by the words its own line starts with (not a fold inside it). */
export const agentFold = (root: Locator, name: string) =>
  root.locator('details.agent-fold > summary', { hasText: name }).locator('..')

/** That fold, opened if it is not: what is in it is seen. One inside the window's Details (its raw steps) opens Details first. */
export async function openAgentFold(root: Locator, name: string) {
  if (name !== 'Details' && (await agentFold(root, name).count()) === 0) await openAgentFold(root, 'Details')
  const it = agentFold(root, name)
  if (!(await it.evaluate(d => (d as HTMLDetailsElement).open))) await it.locator('xpath=./summary').click()
  await expect(it).toHaveAttribute('open', '')
  return it
}

/**
 * The lines drawn behind a card (the owner's, 9 Dec: the candidates' lines ran under the row, a round's line stepped back behind
 * the cards under it): each line, and the card - not a frame - that a point along it lies inside of, past its edge.
 */
export const underCards = (page: Page) =>
  page.locator('.react-flow__edges').evaluate(() => {
    const cards = [...document.querySelectorAll('.react-flow__node:not(.react-flow__node-team)')].map(card => ({
      id: card.getAttribute('data-id'),
      box: card.getBoundingClientRect(),
    }))
    return [...document.querySelectorAll<SVGPathElement>('.react-flow__edge path.react-flow__edge-path')].flatMap(
      path => {
        const [ctm, length] = [path.getScreenCTM()!, path.getTotalLength()]
        const points = Array.from({ length: Math.ceil(length / 3) + 1 }, (_, k) => {
          const p = path.getPointAtLength(Math.min(length, k * 3))
          return new DOMPoint(p.x, p.y).matrixTransform(ctm)
        })
        const inside = (box: DOMRect) =>
          points.some(p => p.x > box.left + 3 && p.x < box.right - 3 && p.y > box.top + 3 && p.y < box.bottom - 3)
        const line = path.closest('.react-flow__edge')?.getAttribute('data-id')
        return cards.filter(({ box }) => inside(box)).map(({ id }) => `${line} under ${id}`)
      },
    )
  })

/** Answers the Orchestrator's own question in `scope` (its card in the chat, or the Work page's row of it): the e2e
 * fake's "flip the agents file" asks "Change .github/AGENTS.md?" before it writes, and its turn waits for the answer -
 * how a spec holds a turn at work since 0.2.1's k-yol-kartsiz, where KOLONİ's own file tools wait on no card. */
export async function answerAsk(scope: Locator, choice = 'Leave it') {
  const card = scope.getByRole('form', { name: 'Orchestrator asks' })
  await card.getByRole('radio', { name: choice }).check()
  await card.getByRole('button', { name: 'Submit' }).click()
}

/** A card's Discard, and its yes: work that is nowhere else is asked about once more. */
export async function discard(card: Locator) {
  await card.getByRole('button', { name: 'Discard', exact: true }).click()
  await card.getByRole('button', { name: 'Discard it' }).click()
}

/** The tabs over the middle: Canvas, Workspace, then a file each. */
export const middleTabs = (page: Page) => page.getByRole('tablist', { name: 'Canvas, Workspace and open files' })

/** Opens Workspace at the change of the open chat's last answer, as a user does once it is over: the answer's
 * "details ▸", then "View changes" - which opens that file on its tab. (0.2.1's k-yol-kartsiz: an agent's write runs at once - its turn holds nothing to wait on.) */
export async function viewChanges(page: Page) {
  const chat = page.getByRole('region', { name: 'Chat' })
  await expect(chat.getByRole('button', { name: 'Stop', exact: true })).toBeHidden({ timeout: 20_000 })
  await chat.getByRole('button', { name: 'details ▸' }).last().click()
  await chat.getByRole('button', { name: 'View changes' }).last().click()
}

/** A real WAV of silence, `ms` long (16 kHz, one channel, 16 bit). */
function silence(ms: number) {
  const data = 32 * ms
  const wav = Buffer.alloc(44 + data)
  wav.write('RIFF', 0)
  wav.writeUInt32LE(36 + data, 4)
  wav.write('WAVEfmt ', 8)
  wav.writeUInt32LE(16, 16)
  wav.writeUInt16LE(1, 20) // PCM
  wav.writeUInt16LE(1, 22) // one channel
  wav.writeUInt32LE(16000, 24)
  wav.writeUInt32LE(32000, 28)
  wav.writeUInt16LE(2, 32)
  wav.writeUInt16LE(16, 34)
  wav.write('data', 36)
  wav.writeUInt32LE(data, 40)
  return wav
}

type Heard = {
  state?: string
  partial?: string
  said?: { text: string; over: boolean; order: string; unsure: boolean }[]
  cut?: boolean
}

/** The speech models as the page sees them: here or not, what they hear next, what they were given to read. */
export async function voiceModels(page: Page, { here = true, sound = 100 } = {}) {
  const voice = { said: [] as string[], hears: [] as Heard[], bytes: 0, reading: false, asked: [] as string[] }
  const part = (name: string, size: number, disk: number) => ({
    name,
    state: here ? 'here' : 'none',
    got: 0,
    size,
    disk,
    error: null,
  })
  const models = {
    package: true,
    parts: [
      part('reading', 128_774_318, 145_295_768),
      part('listening', 564_434_061, 1_037_257_645),
      part('card', 618_000_000, 618_000_000),
    ],
    writer: { choice: 'auto', by: 'processor', card: '', why: '', failed: false },
  }
  const writes = (choice: string) => {
    const card = here && choice !== 'processor'
    const why = here || choice === 'processor' ? '' : 'what the graphics card needs is not downloaded'
    models.writer = { choice, by: card ? 'card' : 'processor', card: card ? 'A card' : '', why, failed: false }
  }
  writes('auto')
  await page.route('**/api/voice/**', async route => {
    const url = new URL(route.request().url())
    const what = url.pathname.replace('/api/voice/', '')
    if (what === 'say') {
      voice.said.push(route.request().postDataJSON().text)
      return route.fulfill({ status: 200, contentType: 'audio/wav', body: silence(sound) })
    }
    if (what === 'listen') return route.fulfill({ json: { listener: 'l1' } })
    if (what === 'hear') {
      voice.bytes += route.request().postDataBuffer()?.length ?? 0
      voice.reading = url.searchParams.get('reading') === 'true'
      const quiet = { state: 'quiet', open: true, partial: '', said: [], cut: false, holds: false, note: null }
      return route.fulfill({ json: { ...quiet, ...voice.hears.shift() } })
    }
    voice.asked.push(`${route.request().method()} ${what}`)
    if (what === 'writer') writes(route.request().postDataJSON().choice)
    return route.fulfill({ json: models })
  })
  return voice
}

/** A browser that draws by the processor says it has a graphics card: the Memory page shows its hive only with one. */
export async function asACard(page: Page) {
  await page.addInitScript(() => {
    const told = WebGL2RenderingContext.prototype.getParameter
    WebGL2RenderingContext.prototype.getParameter = function (what) {
      return what === 0x9246 ? 'A graphics card' : told.call(this, what)
    }
    // (Asked for a fast one only, some browsers give none that the processor draws.)
    const given = HTMLCanvasElement.prototype.getContext as (kind: string, how?: object) => unknown
    HTMLCanvasElement.prototype.getContext = function (this: HTMLCanvasElement, kind: string, how?: object) {
      return given.call(this, kind, { ...how, failIfMajorPerformanceCaveat: false })
    } as typeof HTMLCanvasElement.prototype.getContext
  })
}
