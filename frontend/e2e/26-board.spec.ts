import { expect, test, type Page } from './fixtures'
import { openFreshConversation, appSettings, putAppBack, shot } from './helpers'

test.use({ viewport: { width: 1440, height: 900 } })

// The backend is shared: the limit (the app's since 0.1.11) is not left for whatever runs after.
test.afterEach(async ({ request }) => putAppBack(request))

/** A conversation opened from the Chats list, by its title. */
async function open(page: Page, title: string) {
  await page.getByRole('navigation', { name: 'Main' }).getByRole('button', { name: 'Chats', exact: true }).click()
  await page.getByRole('searchbox', { name: 'Search conversations' }).fill(title)
  await page
    .getByRole('button', { name: new RegExp(`^${title}`) })
    .first()
    .click()
  await expect(page.getByRole('region', { name: 'Chat' }).getByText(title, { exact: true })).toBeVisible()
}

async function ask(page: Page, message: string) {
  await page.getByLabel('Message', { exact: true }).fill(message)
  await page.getByRole('button', { name: 'Send', exact: true }).click()
}

// 0.2.1's k-yol-kartsiz: KOLONİ's own write of a file in .github/ no longer waits on a card (Full auto's judge
// decides it, and with no judge model in e2e it runs at once). A change that waits now comes only from a CLI's
// own tools (Native) - kept out of k-yol-kartsiz by its brief; e2e's Claude stand-in follows one plan for the whole
// run (start-backend.mjs), with no change card in it: this waits for a second plan, or goes when a CLI's change is
// judged. (A file held while its change waits is its subject.)
const WAITS_GONE = 'k-yol-kartsiz: a waiting change comes only from a CLI now - no e2e stand-in raises one'

test('two conversations of one project: the limit, and the file both want', async ({ page }) => {
  test.fixme(true, WAITS_GONE)
  const FIRST = 'flip the agents file, a first time'
  const SECOND = 'flip the agents file, a second time'
  const WANTED = `.github/AGENTS.md: held by Orchestrator in «${FIRST}», waited for by Orchestrator in «${SECOND}»`
  const strip = page.getByRole('status', { name: 'Another conversation wants the same file' })
  const changes = page.getByRole('region', { name: 'Workspace' })

  // KOLONİ lets one agent work at a time (all its chats together since 0.1.11).
  await openFreshConversation(page)
  const settings = await appSettings(page, 'Limits and money')
  // (Under More limits since 0.1.10, closed until opened.)
  await settings.getByText(/^More limits/).click()
  await settings.getByLabel('At most this many agents at work').fill('1')
  await settings.getByRole('button', { name: 'Save' }).click()
  // (Saved, the page stays and says so. ⚙ closes it.)
  await expect(settings.getByRole('status')).toHaveText('Saved')
  await page.getByRole('navigation', { name: 'Main' }).getByRole('button', { name: 'Settings' }).click()
  await expect(settings).toHaveCount(0)

  // Its lead proposes a change to .github/AGENTS.md - a file that steers agents: it waits on its card at Full auto.
  await ask(page, FIRST)
  await expect(changes.getByRole('button', { name: 'Approve' })).toBeVisible()

  // It waits for you, so it holds no place: with a limit of one, the second conversation's lead
  // works all the same - until it wants the file the first one holds.
  await openFreshConversation(page)
  await ask(page, SECOND)
  await expect(strip).toHaveText(WANTED, { timeout: 15_000 })
  await shot(page, '26-strip')

  // The first conversation shows the same warning; its change is turned down. (0.1.10: no Board page - the Chats
  // list opens it.)
  await open(page, FIRST)
  await expect(strip).toHaveText(WANTED)
  await page.getByRole('button', { name: /^Workspace/ }).click()
  await changes.getByRole('button', { name: 'Reject' }).click()
  await expect(page.getByRole('region', { name: 'Chat' }).getByText('Okay, I left AGENTS.md unchanged.')).toBeVisible()
  // The file is the second lead's now: nobody waits for anybody, and the strip goes by itself.
  await expect(strip).toHaveCount(0)

  // The second one's change is turned down too.
  await open(page, SECOND)
  await expect(strip).toHaveCount(0)
  await page.getByRole('button', { name: /^Workspace/ }).click()
  await changes.getByRole('button', { name: 'Reject' }).click()
  await expect(page.getByRole('region', { name: 'Chat' }).getByText('Okay, I left AGENTS.md unchanged.')).toBeVisible()
})
