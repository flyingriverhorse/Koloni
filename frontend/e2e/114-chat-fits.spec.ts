// K364 (the user, 31 December 2026): a "taken in" card whose notes hold a long path made the whole chat wider than its
// column - a scrollbar under it, and every line's left edge cut. Only a browser lays it out: the card is put into the
// chat as the server sends it, and measured at the widths a chat has.
import type { Page } from '@playwright/test'
import { expect, test } from './fixtures'
import { openFreshConversation, say } from './helpers'

test.use({ viewport: { width: 1440, height: 900 } })

const TREE =
  'C:\\Users\\Somebody\\Desktop\\Project\\.koloni\\worktrees\\4af2c1819154\\502c89cf461f411fb8d97425438d6de1\\tree'
const NOTE = `Its worktree is kept in ${TREE}: it holds what the merge did not take (frontend/dist/assets/index-C7Da0gzW.js, frontend/dist/assets/index-Bq81kLmzPQ.css)`
const HOLDS = ` frontend/package-lock.json | 1930 ${'+'.repeat(60)}${'-'.repeat(8)}\n frontend/src/components/dashboard/SomethingLong.tsx |  12 +-\n 2 files changed, 1900 insertions(+), 42 deletions(-)`

/** What the server says of a card, put into every read of the chat: `agent`'s work, taken in by the Orchestrator. */
async function takenIn(page: Page) {
  await page.route(/\/api\/conversations\/[0-9a-f]{32}(\?.*)?$/, async route => {
    if (route.request().method() !== 'GET') return route.fallback()
    const answer = await route.fetch()
    const chat = await answer.json()
    const agent = chat.agents?.find((one: { depth: number }) => one.depth === 1)
    if (!agent) return route.fulfill({ response: answer })
    const card = (id: string, state: string, sha: string | null) => ({
      id,
      run_id: agent.run_id,
      agent_id: agent.id,
      status: 'applied',
      files: [
        { path: 'frontend/dist/assets/index-C7Da0gzW.js', kind: 'changed', state, additions: 1900, deletions: 42 },
      ],
      kept_in: null,
      branch: { name: 'koloni/coder-3f2a91', into: 'main', conflicts: [], dirty: [], note: null },
      taken: { waits: false, by: 'orchestrator', said: null },
      commit: { state: 'committed', message: 'Add the dashboard', sha, holds: HOLDS, notes: [NOTE] },
      created_at: agent.created_at ?? chat.runs[0].created_at,
      decided_at: chat.runs[0].ended_at,
    })
    chat.merges = [card('a'.repeat(32), 'applied', 'b'.repeat(40)), card('c'.repeat(32), 'left_out', 'd'.repeat(40))]
    // (the same long path in what the agent reported: Talk's rows hold it)
    const body = JSON.stringify(chat).replaceAll(
      /The reviewer found no problems\.|Looks fine\./g,
      `$& ${JSON.stringify(NOTE).slice(1, -1)}`,
    )
    await route.fulfill({ response: answer, body })
  })
}

/** What makes the column scroll sideways, each with how far it reaches past its own box; none where all of it fits. */
const tooWide = (page: Page) =>
  page.locator('.chat-pane').evaluate(pane => {
    const wide = (one: Element) => one.scrollWidth > one.clientWidth && one.clientWidth > 0
    if (![pane, ...pane.querySelectorAll('.msg-list')].some(wide)) return []
    return [pane, ...pane.querySelectorAll('*')]
      .filter(wide)
      .map(one => `${one.tagName.toLowerCase()}.${one.className} +${one.scrollWidth - one.clientWidth}`)
  })

test('a long path in a card or a report wraps: the chat and Talk never scroll sideways', async ({ page }) => {
  test.setTimeout(90_000)
  await openFreshConversation(page)
  const chat = page.getByRole('region', { name: 'Chat' })
  await say(page, 'review the greeting', 'The reviewer found no problems.')
  await takenIn(page)
  for (const width of ['340', '400', '480']) {
    await page.evaluate(px => localStorage.setItem('koloni-chat-width', px), width)
    await page.reload()
    await expect(chat.getByText(/^Taken in by the Orchestrator/).first()).toBeAttached({ timeout: 15_000 })
    for (const fold of await chat.locator('.chat-pane details:not([open]) > summary').all())
      await fold.click({ timeout: 1000 }).catch(() => {})
    await expect(chat.getByText(/Its worktree is kept in/).first()).toBeVisible()
    if (process.env.SHOTS) await page.locator('.chat').screenshot({ path: `${process.env.SHOTS}-chat-${width}.png` })
    expect.soft(await tooWide(page), `Chat at ${width} px`).toEqual([])
    await chat.getByRole('tab', { name: /^Talk/ }).click()
    for (const fold of await chat.locator('.chat-pane details:not([open]) > summary').all())
      await fold.click({ timeout: 1000 }).catch(() => {})
    if (process.env.SHOTS) await page.locator('.chat').screenshot({ path: `${process.env.SHOTS}-talk-${width}.png` })
    expect.soft(await tooWide(page), `Talk at ${width} px`).toEqual([])
    await chat.getByRole('tab', { name: /^Chat/ }).click()
  }
})
