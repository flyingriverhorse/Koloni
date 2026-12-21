// Full auto's judge (0.1.9) in the browser: the Judge model chosen in Settings › When you’re asked, the app's switch
// turned on in the level menu - a command the list does not stop is first sent to the stand-in judge, which finds one
// with JUDGE-RISKY risky: it is refused with no card (0.2.1: no command card at all), its row says why, the agent goes
// on - and, with no "Not done" list (0.2.1), the user asks for it again in words and the judge, reading them, lets it
// run. A line KOLONİ found a fact on (a file named like a secret) is told to the judge, and its row says what KOLONİ
// saw; with no Judge model the judge could not look, and the line runs on the agent's own reading - its row says so.
// With the switch turned off, the same command runs with no record. Last, a decision the Orchestrator noted puts the
// chat's "N decided for you" beside its tabs. Nothing leaves the machine: the fake model is the judge.
import { mkdirSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { expect, test, type Page } from './fixtures'
import {
  appSettings,
  contrasts,
  e2eProject,
  level,
  OWN,
  openFreshConversation,
  saveSettings,
  setProject,
} from './helpers'

type Model = { name: string; tier: string | null }
let local: { id: string; models: Model[] }
const COMMAND = 'python hello.py JUDGE-RISKY'
// (hello.py reads no argument: the name is only a fact KOLONİ finds on the line)
const SECRET = 'python hello.py .env'
const SAW = 'KOLONİ saw: it names a file named like a secret: [".env"]'
const SHOTS = path.join(os.tmpdir(), 'koloni-docs', '109-shots')

test.beforeEach(async ({ request }) => {
  local = (await (await request.get('/api/providers')).json()).find((p: { name: string }) => p.name === 'Local')
  // The fake model given a tier: one of the models the Judge model may be chosen from.
  const models = [...local.models.filter(m => m.name !== 'fake-qwen'), { name: 'fake-qwen', tier: 'fast' }]
  expect((await request.patch(`/api/providers/${local.id}`, { headers: OWN, data: { models } })).ok()).toBe(true)
})

test.afterEach(async ({ page, request }) => {
  const none = { provider_id: null, model_id: null }
  expect((await request.put('/api/judge', { headers: OWN, data: none })).ok()).toBe(true)
  const models = local.models
  expect((await request.patch(`/api/providers/${local.id}`, { headers: OWN, data: { models } })).ok()).toBe(true)
  await setProject(page, { full_auto_judge: false })
})

/** The level menu's switch for Full auto's judge, clicked; the app's setting then (every project's), as the server has it. */
async function flipJudge(page: Page, pid: string, now: boolean) {
  const chat = page.getByRole('region', { name: 'Chat' })
  await chat.getByRole('button', { name: /^Permission level:/ }).click()
  const judge = chat.getByRole('switch', { name: 'Full auto’s judge' })
  await expect(judge).toBeChecked({ checked: !now })
  await judge.click()
  await expect.poll(async () => (await (await page.request.get('/api/settings')).json()).full_auto_judge).toBe(now)
  await page.keyboard.press('Escape')
}

/** A line sent to the fake Orchestrator, which runs it; its answer, once there are `n` of it. */
async function run(page: Page, command: string, answer: string, n = 1) {
  await page.getByLabel('Message', { exact: true }).fill(`Judge 109: run ${command}`)
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(page.getByRole('region', { name: 'Chat' }).getByText(answer, { exact: true })).toHaveCount(n, {
    timeout: 20_000,
  })
}

test('a command the judge finds risky is refused, the agent goes on, and asked for again in words it runs; a fact is told and shown; with no Judge model it runs on its agent’s reading; with the switch off, it runs with no record', async ({
  page,
  request,
}) => {
  test.setTimeout(150_000)
  await openFreshConversation(page)
  const pid = await e2eProject(page)
  const chat = page.getByRole('region', { name: 'Chat' })

  // Settings › When you’re asked: the Judge model, beside the judge (0.1.11), kept as it is chosen - and no row of
  // what it does with a risky command any more (0.2.1: refused, never a card).
  const app = await appSettings(page, 'When you’re asked')
  const model = app.getByLabel('Judge model', { exact: true })
  await expect(model).toBeEnabled()
  await model.selectOption({ label: 'Local · fake-qwen (fast)' })
  await expect.poll(async () => (await (await request.get('/api/judge')).json()).model_id).toBe('fake-qwen')
  await expect(app.getByLabel('When the judge finds a command risky')).toHaveCount(0)
  await page.getByRole('button', { name: 'Close settings' }).click()

  await level(page, 'full_auto')
  // Full auto on this machine: the level says that commands run without asking - a mark on it, its title, its
  // description, a line of its menu; no line of its own over the message box (0.1.11).
  const unasked = 'Commands run on this machine without asking.'
  const levelButton = chat.getByRole('button', { name: /^Permission level: Full auto/ })
  await expect(levelButton.locator('.composer-level-warn')).toBeVisible()
  await expect(levelButton).toHaveAccessibleDescription(unasked)
  await expect(levelButton).toHaveAttribute('title', new RegExp(`^${unasked} Full auto: `))
  await expect(chat.getByRole('note').filter({ hasText: unasked })).toHaveCount(1)
  await expect(chat.locator('.composer-warning')).toHaveCount(0)
  await levelButton.click()
  const levels = chat.getByRole('dialog', { name: 'Permission level' })
  await expect(levels.getByText(unasked)).toBeVisible()
  for (const dark of [false, true]) {
    await page.evaluate(on => document.documentElement.classList.toggle('dark', on), dark)
    expect((await levels.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
  }
  await page.evaluate(() => document.documentElement.classList.remove('dark'))
  await page.keyboard.press('Escape')
  await flipJudge(page, pid, true)
  // Risky: no card - the row says refused, with the judge's sentence, and the agent goes on; no "Not done" list and no
  // Allow and go on (0.2.1, as in a Claude Code session).
  const refused = "KOLONİ's judge refused: The stand-in judge was told it is risky."
  await run(page, COMMAND, 'Went another way, 109.')
  await expect(chat.getByText('Run this command?')).toHaveCount(0)
  await expect(chat.locator('.tool-row-note', { hasText: refused })).toHaveCount(1)
  await expect(chat.locator('.tool-row', { hasText: refused })).toContainText('refused')
  await expect(page.getByRole('list', { name: 'Not done', exact: true })).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Allow and go on' })).toHaveCount(0)
  // Asked for again in the user's own words: the judge reads them, as it reads any message, and the line runs; the
  // refusal's row stays as it was.
  await page.getByLabel('Message', { exact: true }).fill(`Judge 109: yes, run ${COMMAND}`)
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(chat.getByText('Ran it, as you asked again.', { exact: true })).toBeVisible({ timeout: 20_000 })
  await expect(chat.locator('.tool-row-note', { hasText: refused })).toHaveCount(1)

  // A fact KOLONİ found on the line (0.2.1: it was a card's reason) is told to the judge: found fine, the line ran,
  // and its row says what KOLONİ saw.
  await run(page, SECRET, 'Ran it, 109.')
  await expect(chat.locator('.tool-row-note', { hasText: SAW })).toHaveCount(1)

  // No Judge model: the judge could not look - the line runs on its agent's own reading, and its row says so.
  const none = { provider_id: null, model_id: null }
  expect((await request.put('/api/judge', { headers: OWN, data: none })).ok()).toBe(true)
  expect(
    (await request.patch(`/api/providers/${local.id}`, { headers: OWN, data: { models: local.models } })).ok(),
  ).toBe(true)
  await run(page, SECRET, 'Ran it, 109.', 2)
  const unlooked = chat.locator('.tool-row-note', { hasText: "KOLONİ's judge could not look" })
  await expect(unlooked).toHaveCount(1)
  await expect(unlooked).toHaveText(
    /^KOLONİ's judge could not look \(no judge model answered[^)]*\): it ran on the agent's own reading$/,
  )
  await expect(chat.locator('.tool-row-note', { hasText: SAW })).toHaveCount(2)

  // The switch off: the same risky line runs, with no record and no note under its row.
  await flipJudge(page, pid, false)
  const notes = await chat.locator('.tool-row-note').count()
  await run(page, COMMAND, 'Ran it, 109.', 3)
  await expect(chat.getByText('Run this command?')).toHaveCount(0)
  await expect(chat.locator('.tool-row-note')).toHaveCount(notes)

  // A choice the Orchestrator noted (note_decision) waits for your OK: the chat's line says the project's count.
  await page.getByLabel('Message', { exact: true }).fill('Pick the cart’s storage, k-karar-notu')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(chat.getByText('The cart keeps its items in SQLite - noted under Decided for you.')).toBeVisible({
    timeout: 20_000,
  })
  // (K1: the project's count, read with its board every 5 s - other chats of the e2e project may have theirs; the
  // chat's line says it, and is the way to it: the top bar has no pill for it any more)
  await expect(page.locator('.ready-pill')).toHaveCount(0)
  // Beside the chat's tabs, not a line of its own: "N decided for you", the whole sentence its title and description.
  const decidedChip = chat.locator('.chat-top').getByRole('button', { name: /^\d+ decided for you$/ })
  await expect(decidedChip).toBeVisible({ timeout: 15_000 })
  await expect(decidedChip).toHaveAccessibleDescription(
    /^\d+ things? (was|were) decided for you in this project.*\. Open in Ready for you$/,
  )
  await expect(chat.locator('.decided-line')).toHaveCount(0)
  // The tabs keep their one row, with it at the row's right, down to a narrow window; narrowest, it is its number.
  mkdirSync(SHOTS, { recursive: true })
  await chat.screenshot({ path: path.join(SHOTS, 'chat-light.png') })
  for (const dark of [false, true]) {
    await page.evaluate(on => document.documentElement.classList.toggle('dark', on), dark)
    expect((await chat.locator('.chat-top').evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
    expect((await levelButton.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
  }
  await page.evaluate(() => document.documentElement.classList.remove('dark'))
  for (const width of [700, 375, 1280]) {
    await page.setViewportSize({ width, height: 800 })
    const row = await chat.locator('.chat-top').evaluate(top => {
      const box = (el: Element) => el.getBoundingClientRect()
      const tabs = [...top.querySelectorAll('[role=tab]')].map(tab => Math.round(box(tab).top))
      const chip = box(top.querySelector('.decided-chip') as Element)
      return {
        oneRow: new Set(tabs).size === 1,
        inside: chip.right <= box(top).right && chip.left >= box(top.querySelector('[role=tablist]') as Element).left,
        spills: top.scrollWidth > top.clientWidth,
        chipWide: Math.round(chip.width),
        wide: Math.round(box(top).width),
      }
    })
    expect(row, `at ${width}px`).toMatchObject({ oneRow: true, inside: true, spills: false })
    await expect(decidedChip, `at ${width}px`).toBeVisible()
    if (width === 375) await chat.screenshot({ path: path.join(SHOTS, 'chat-375.png') })
  }
  await decidedChip.click()
  // Ready for you's Decided for you: the noted choice - and no "Not done" list of what the judge refused.
  const decided = page.getByRole('region', { name: /^Decided for you/ })
  await expect(decided.getByRole('listitem').filter({ hasText: 'Use SQLite for the cart' }).first()).toBeVisible()
  await expect(decided.getByRole('list', { name: 'Not done', exact: true })).toHaveCount(0)
  await expect(decided).not.toContainText('Not done')
})
