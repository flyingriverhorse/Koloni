import { mkdirSync } from 'node:fs'
import path from 'node:path'
import { expect, test, type Locator, type Page } from './fixtures'
import { OWN, contrasts, openFreshConversation, rail } from './helpers'

// The Work page (0.2.3). Two chats wait for you, each on the Orchestrator's question - one which greeting, one whether to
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
    const badge = page.getByRole('navigation', { name: 'Main' }).locator('.rail-badge')
    await expect.poll(async () => Number(await badge.textContent())).toBeGreaterThanOrEqual(2)
    await expect(chat.locator('.composer-waits')).toHaveAccessibleName(/^Open Work: \d+ more waits? elsewhere$/, {
      timeout: 15_000,
    })
    await chat.locator('.composer-waits').click()
    const work = page.locator('.ready-page')
    await expect(work.getByRole('heading', { name: 'Work', exact: true })).toBeFocused()
    const waits = work.getByRole('region', { name: 'Waits for you' })
    const mine = waits.getByRole('group', { name: new RegExp(first) })
    const other = waits.getByRole('group', { name: new RegExp(second) })
    await expect(mine).toContainText(QUESTION, { timeout: 15_000 })
    await expect(other).toBeVisible()
    await expect(work.getByRole('heading', { name: /^At work now/ })).toBeVisible()
    // The page, and To-do on its tab: every word on each reads at 4.5, and nothing is wider than the window.
    const reads = async () => expect((await work.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
    const fits = async () => {
      for (const width of [1024, 800, 390]) {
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

    // "Leave it" on the other chat's question: it is that chat's decision.
    await other.getByRole('button', { name: 'Leave it' }).click()
    await expect(other).toHaveCount(0, { timeout: 15_000 })
    await expect.poll(() => statusOf(page, two, 'questions')).toBe('answered')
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
