import { mkdirSync } from 'node:fs'
import path from 'node:path'
import { expect, test, type Locator, type Page } from './fixtures'
import { OWN, contrasts, openFreshConversation, rail, waitingCard } from './helpers'

// The Work page (0.2.3; one card at a time since 0.2.4). Two chats wait for you, each on the Orchestrator's question - one which greeting, one whether to
// change .github/AGENTS.md (0.2.1's k-yol-kartsiz: a file tool waits on no card, so the fake Orchestrator asks first);
// the line under the box leads to Work, which has both first, and an answer there is the chat's own decision: the card is
// answered in its chat too. Nothing leaves the machine: the fake model plays it.
// (READY_SHOTS: a folder to keep the page's pictures in.)
const SHOTS = process.env.READY_SHOTS

/** A chat at Full auto that waits on what `message` makes the fake Lead ask: `shown` once it does. */
async function asking(page: Page, message: string, shown: (chat: Locator) => Locator) {
  const id = await openFreshConversation(page)
  // (Its first message names it: its row is found by these words.)
  const set = await page.request.patch(`/api/conversations/${id}`, {
    headers: OWN,
    data: { permission_mode: 'full_auto' },
  })
  expect(set.ok()).toBe(true)
  await page.getByLabel('Message', { exact: true }).fill(message)
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(shown(page.getByRole('region', { name: 'Chat' }))).toBeVisible({ timeout: 20_000 })
  return id
}

const QUESTION = 'Which greeting should I use?'
/** The status of a chat's first question, or of its first change. */
const statusOf = async (page: Page, id: string, of: 'questions' | 'file_changes') =>
  ((await (await page.request.get(`/api/conversations/${id}`)).json())[of] as { status: string }[])[0]?.status

for (const theme of ['light', 'dark'] as const) {
  test(`Work (${theme}): the chat leads to it; an answer there answers the chat's own card, the other chat's too`, async ({
    page,
  }) => {
    test.setTimeout(90_000)
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await page.setViewportSize({ width: 1440, height: 900 })
    const first = `ready one ${theme} ${Date.now()}`
    const second = `ready two ${theme} ${Date.now()}`
    const one = await asking(page, `which greeting, ${first}`, chat =>
      chat.getByRole('form', { name: 'Orchestrator asks' }).getByText(QUESTION),
    )
    const two = await asking(page, `flip the agents file, ${second}`, chat =>
      chat.getByRole('form', { name: 'Orchestrator asks' }),
    )
    const chat = page.getByRole('region', { name: 'Chat' })

    // The rail's badge: how many wait anywhere, two or more (other specs' chats may wait too); the chat's line says the
    // rest are elsewhere, and opens Work.
    const badge = rail(page, 'Work').locator('.rail-badge')
    await expect.poll(async () => Number(await badge.textContent())).toBeGreaterThanOrEqual(2)
    await expect(chat.locator('.composer-waits')).toHaveAccessibleName(/^Open Work: \d+ more waits? elsewhere$/, {
      timeout: 15_000,
    })
    // The top bar, from a chat that waits itself: the others that wait stand under it.
    const top = page.locator('.topbar .now')
    await expect(top).toHaveAccessibleName(/^Orchestrator waits for you/)
    await top.click()
    await expect(page.getByRole('dialog', { name: 'What is going on' })).toContainText(/other chats? waits? for you/)
    if (SHOTS) await page.screenshot({ path: path.join(SHOTS, `top-${theme}.png`) })
    await page.keyboard.press('Escape')
    // From a chat that does not wait: several do - how many, none of them listed; its button leads to them all, on Chats.
    await openFreshConversation(page)
    await expect(top).toHaveAccessibleName(/^\d+ chats wait for you$/, { timeout: 15_000 })
    await top.click()
    const panel = page.getByRole('dialog', { name: 'What is going on' })
    await expect(panel).not.toContainText(second.slice(0, 20))
    await panel.getByRole('button', { name: 'See them in Chats' }).click()
    await expect(panel).toHaveCount(0)
    const chats = page.locator('.conv-page')
    await expect(chats.getByRole('combobox', { name: 'Projects' })).toHaveValue('all')
    await chats
      .getByRole('button', { name: new RegExp(second.slice(0, 20)) })
      .first()
      .click()
    await expect(chat.getByRole('form', { name: 'Orchestrator asks' })).toBeVisible()
    await chat.locator('.composer-waits').click()
    const work = page.locator('.ready-page')
    await expect(work.getByRole('heading', { name: 'Work', exact: true })).toBeFocused()
    const other = await waitingCard(page, new RegExp(second))
    const mine = await waitingCard(page, new RegExp(first))
    await expect(mine).toContainText(QUESTION)
    // (One card, one set of buttons: the other is there, hidden.)
    await expect(other).toBeHidden()
    await expect(work.getByRole('heading', { name: /^At work now/ })).toBeVisible()
    // The page, and To-do on its tab: every word on each reads at 4.5, and nothing is wider than the window.
    const reads = async () => expect((await work.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
    const fits = async () => {
      for (const width of [2540, 1800, 1280, 1024, 800, 640, 390]) {
        await page.setViewportSize({ width, height: 900 })
        const wide = await work.evaluate(
          p => p.scrollWidth > p.clientWidth || document.documentElement.scrollWidth > window.innerWidth,
        )
        expect(wide, `sideways at ${width} px`).toBe(false)
      }
      await page.setViewportSize({ width: 1440, height: 900 })
    }
    await reads()
    if (SHOTS) {
      mkdirSync(SHOTS, { recursive: true })
      await page.screenshot({ path: path.join(SHOTS, `page-${theme}.png`) })
    }
    await fits()
    await work.getByRole('tab', { name: /^To-do/ }).click()
    await expect(work.getByRole('region', { name: /^To-do/ })).toBeVisible()
    await reads()
    await fits()
    await work.getByRole('tab', { name: 'Agents’ work' }).click()

    await waitingCard(page, new RegExp(second))
    // "Leave it" on the other chat's question: it is that chat's decision.
    await other.getByRole('button', { name: 'Leave it' }).click()
    await expect(other).toHaveCount(0, { timeout: 15_000 })
    await expect.poll(() => statusOf(page, two, 'questions')).toBe('answered')
    await waitingCard(page, new RegExp(first))
    // And the first chat's: gone from its chat as well, where the answer goes on.
    await mine.getByRole('button', { name: 'hello' }).click()
    await expect(mine).toHaveCount(0, { timeout: 15_000 })
    await expect.poll(() => statusOf(page, one, 'questions')).toBe('answered')
    await rail(page, 'Chats').click()
    await page.getByRole('button', { name: new RegExp(`^${`which greeting, ${first}`.slice(0, 30)}`) }).click()
    await expect(chat.getByText('Going with hello.')).toBeVisible({ timeout: 15_000 })
    await expect(chat.getByRole('form', { name: 'Orchestrator asks' })).toHaveCount(0)
  })
}

/** The project's work as the server would say it, `count` agents at work - no chat of the run has that many. */
async function atWork(page: Page, count: () => number) {
  const agent = (i: number) => ({
    id: `w${i}`,
    run_id: 'r',
    conversation_id: 'x',
    chat: 'Checkout on one page',
    name: 'Coder',
    depth: 1,
    task: `Piece ${i}`,
    status: 'running',
    model_id: null,
    started_at: null,
    stoppable: true,
  })
  await page.route(/\/api\/projects\/[^/]+\/work(\?.*)?$/, route =>
    route.fulfill({
      json: {
        at_work: Array.from({ length: count() }, (_, i) => agent(i)),
        watches: [],
        finished: [],
        more: false,
        waiting_more: 0,
        landed: 0,
      },
    }),
  )
}

test('At work now holds four, seven or ten by its own width, the rest behind Show all; the answer box stays where it is', async ({
  page,
}) => {
  test.setTimeout(90_000)
  let count = 1
  await atWork(page, () => count)
  // One of the page's reads held back, till `free`.
  let held = { of: /^$/, till: Promise.resolve() }
  let free = () => {}
  const hold = (of: RegExp) => (held = { of, till: new Promise<void>(go => (free = go)) })
  await page.route(/\/api\//, async route => {
    if (route.request().method() === 'GET' && held.of.test(route.request().url())) await held.till
    await route.fallback()
  })
  await page.setViewportSize({ width: 1800, height: 1000 })
  const name = `ready still ${Date.now()}`
  const id = await asking(page, `which greeting, ${name}`, chat =>
    chat.getByRole('form', { name: 'Orchestrator asks' }),
  )
  const { project_id } = (await (await page.request.get(`/api/conversations/${id}`)).json()).conversation
  const said = page.locator('.wk-since-said')
  /** Where the answer box stands with the read held back, then with it there: the sentence, and all it counts. */
  const places = async (of: RegExp, last: string | null) => {
    hold(of)
    await page.reload()
    // (Leaving the page is a look: the one told of is put back before Work is opened.)
    await page.evaluate(
      ([key, at]) => (at ? localStorage.setItem(key!, at) : localStorage.removeItem(key!)),
      [`koloni-work-seen-${project_id}`, last],
    )
    await rail(page, 'Work').click()
    const box = (await waitingCard(page, new RegExp(name))).getByRole('textbox')
    if (last) {
      await expect(page.getByText(/^Since you last looked, /)).toBeVisible()
      await expect(said).toHaveText('')
    } else await expect(said).toHaveCount(0)
    await page.evaluate(async () => void (await document.fonts.ready))
    const before = await box.boundingBox()
    free()
    await expect(page.getByRole('region', { name: 'At work now' }).getByRole('listitem').first()).toBeVisible()
    if (last) await expect(said).toHaveText(new RegExp(`${count} agents? (is|are) at work\\.$`))
    expect(await box.boundingBox()).toEqual(before)
    return before
  }
  const WORK = /\/work(\?.*)?$/
  const DECIDED = /\/decisions\?/
  const looked = new Date(Date.now() - 6_000_000).toISOString()
  for (const width of [1800, 390]) {
    await page.setViewportSize({ width, height: 1000 })
    count = 1
    const alone = await places(WORK, looked)
    expect(await places(DECIDED, looked)).toEqual(alone)
    count = 12
    expect(await places(WORK, looked)).toEqual(alone)
  }
  await page.setViewportSize({ width: 1800, height: 1000 })
  // The first look: there is no sentence, and no place kept for one.
  await places(WORK, null)

  const now = page.getByRole('region', { name: 'At work now' })
  for (const [width, cells] of [
    [1280, 4],
    [1800, 7],
    [2540, 10],
  ]) {
    await page.setViewportSize({ width, height: 1000 })
    await expect(now.getByRole('listitem'), `at ${width} px`).toHaveCount(cells)
  }
  await now.getByRole('button', { name: 'Show all 12' }).click()
  await expect(now.getByRole('listitem')).toHaveCount(12)
  // Under a thousand pixels, one column: what waits, who is at work, what finished, what was decided.
  await page.setViewportSize({ width: 800, height: 1000 })
  const tops: number[] = []
  for (const region of ['Waits for you now', 'At work now', 'Finished', /^Decided for you/])
    tops.push((await page.getByRole('region', { name: region }).boundingBox())!.y)
  expect(tops).toEqual([...tops].sort((a, b) => a - b))
  // (Answered: no other spec finds it waiting.) In the user's own words, half of them typed before another page: they are
  // there again and, sent, they are said to be - not put in the chat's message box, to be sent twice.
  const own = async () => (await waitingCard(page, new RegExp(name))).getByRole('textbox', { name: 'Your answer' })
  await (await own()).fill('hel')
  await rail(page, 'Chats').click()
  await expect(page.getByRole('region', { name: 'Waits for you now' })).toHaveCount(0)
  await rail(page, 'Work').click()
  await expect(await own()).toHaveValue('hel')
  await (await own()).fill('hello')
  await (await own()).press('Enter')
  await expect(page.getByRole('group', { name: new RegExp(name) })).toHaveCount(0, { timeout: 15_000 })
  await expect(page.getByText('Answered: hello')).toBeVisible()
  await expect(page.getByText(/^It no longer waits/)).toHaveCount(0)
})
