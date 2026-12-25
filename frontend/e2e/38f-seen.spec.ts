import { expect, test, type Locator, type Page } from './fixtures'
import { OWN, contrasts, openFreshConversation, rail, shot, answerAsk } from './helpers'

test.use({ viewport: { width: 1440, height: 900 } })

// A failed test leaves its turn asking to run a command: stopped, so the specs after it see nothing running.
test.afterEach(async ({ request }, info) => {
  if (info.status === info.expectedStatus) return
  await request.post('/api/hold', { headers: OWN })
  await request.post('/api/hold/resume', { headers: OWN })
})

/** What the rail's badge says waits now. The backend is shared with the specs before this one: it is read, never assumed. */
async function waiting(page: Page) {
  const id = await rail(page, 'Work').getAttribute('aria-describedby')
  return id ? Number((await page.locator(`#${id}`).textContent())?.split(' ')[0]) : 0
}

/** The badge once it stopped changing: after every chat's board, each other chat where something waits is read on its own. */
async function steady(page: Page) {
  let last = NaN
  await expect
    .poll(
      async () => {
        const [was, now] = [last, await waiting(page)]
        last = now
        return was === now
      },
      { intervals: [1000], timeout: 15_000 },
    )
    .toBe(true)
  return last
}

/** Every piece of text in it against what it stands on: 4.5 or more. */
async function readable(root: Locator) {
  const pieces = await root.evaluate(contrasts)
  expect(pieces.length).toBeGreaterThan(0)
  expect(pieces.filter(piece => piece.ratio < 4.5)).toEqual([])
}

for (const theme of ['light', 'dark'] as const) {
  test(`what waits out of sight, ${theme}: the badge counts it, the bell lists it once and opens it; archived, a conversation comes back whole`, async ({
    page,
  }) => {
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    // (Ends in "slowly": the scripted model takes a moment over each step, and asks before it changes .github/AGENTS.md,
    // so the turn waits for you - 0.2.1's k-yol-kartsiz: a file tool waits on no card.)
    const title = `seen ${theme} ${Date.now()} flip the agents file slowly`
    const chat = page.getByRole('region', { name: 'Chat' })
    const bell = page.locator('.topbar').getByRole('button', { name: /^Notifications/ })
    const list = page.getByRole('dialog', { name: 'Recent notifications' })
    const mine = list.getByRole('listitem').filter({ hasText: title })
    await openFreshConversation(page)
    // How things stand before: what waits everywhere, read again every few seconds.
    // (The badge counts every project's: /api/board, not this project's /projects/…/board.)
    await page.waitForResponse(r => new URL(r.url()).pathname === '/api/board' && r.ok())
    const before = await steady(page)

    // The turn starts here, and the user goes to another page before it asks.
    await page.getByLabel('Message', { exact: true }).fill(title)
    await page.getByRole('button', { name: 'Send', exact: true }).click()
    await rail(page, 'Usage').click()
    // (Counted on the bell; nothing is drawn but the bell.)
    await expect(bell).toHaveAccessibleName(/^Notifications, \d+ new$/, { timeout: 15_000 })
    await expect(page.locator('.toast')).toHaveCount(0)
    await expect.poll(() => waiting(page)).toBe(before + 1)
    await expect(rail(page, 'Work')).toHaveAccessibleName('Work')
    // This chat's note, once (the backend is shared: another chat's agent may still report and be noted on its own).
    // (The open list takes a note that comes after it was opened: another chat's may have made the count.)
    await bell.click()
    await expect(mine).toHaveCount(1, { timeout: 15_000 })
    // (0.2.1's k-yol-kartsiz: the turn waits on the Orchestrator's own question, so its note says it asks)
    await expect(mine).toHaveText(new RegExp(`Orchestrator asks you · ${title}`))
    await readable(list)
    await readable(rail(page, 'Work').locator('.rail-badge'))
    await shot(page, `38f2-bell-${theme}`)

    // Open goes there; the card is decided, and what waits goes down again.
    await mine.getByRole('button', { name: 'Open' }).click()
    await answerAsk(chat)
    await expect(chat.getByText('Okay, I left AGENTS.md unchanged.')).toBeVisible({ timeout: 15_000 })
    await expect.poll(() => waiting(page)).toBe(before)
    // Its turn ended on screen: no note for it.
    await bell.click()
    await expect(mine).toHaveCount(1)
    await page.keyboard.press('Escape')
    // (0.2.1's k-yol-kartsiz: the turn asked you a question - nothing changed, nobody opened -, and What it did says
    // that alone.)
    await expect(chat.getByRole('region', { name: 'What it did' })).toHaveText(/^1 question/)

    // Archived, it leaves the list for its "Archived" part; nothing of it goes, and it comes back.
    await page.getByRole('navigation', { name: 'Main' }).getByRole('button', { name: 'Chats', exact: true }).click()
    await page.getByRole('searchbox', { name: 'Search conversations' }).fill(title)
    await page.getByRole('button', { name: `Archive ${title}` }).click()
    const archived = page.getByRole('region', { name: 'Archived' })
    await expect(archived.getByRole('button', { name: new RegExp(`^${title}`) })).toBeVisible()
    await readable(page.locator('.conv-page'))
    await shot(page, `38f2-archived-${theme}`)
    await archived.getByRole('button', { name: `Unarchive ${title}` }).click()
    await expect(archived).toHaveCount(0)
    await page.getByRole('button', { name: new RegExp(`^${title}`) }).click()
    await expect(chat.getByText(title, { exact: true })).toBeVisible()
  })
}
