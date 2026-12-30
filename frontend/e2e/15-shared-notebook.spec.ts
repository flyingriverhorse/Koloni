import { mkdirSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { expect, test, type Page } from './fixtures'
import { openAgentFold, openFreshConversation, settled } from './helpers'

const B26 = path.join(os.tmpdir(), 'koloni-docs', 'b26-shots')

/** Whether any two of the nodes that stand on the canvas itself (not inside a box) lie on each other. */
async function overlapping(page: Page) {
  return page.locator('.react-flow__node').evaluateAll(all => {
    const outside = all.filter(n => !(n as HTMLElement).dataset.id?.match(/^(tools|owntools|command|file|subagent):/))
    const rects = outside.map(n => n.getBoundingClientRect())
    return rects.some((a, i) =>
      rects.some((b, j) => i < j && a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom),
    )
  })
}

test('two agents at work leave notes: they are in Talk, among the tasks and the reports, and on the canvas', async ({
  page,
}) => {
  await openFreshConversation(page)
  const chat = page.getByRole('region', { name: 'Chat' })
  const notes = chat.locator('.channel-message').filter({ hasText: '→ everyone · note' })
  const asks = chat.getByRole('form', { name: 'Orchestrator asks' })

  await page.getByLabel('Message', { exact: true }).fill('use the notebook')
  await page.getByRole('button', { name: 'Send', exact: true }).click()

  // Both reviewers have noted and reported; the lead asks before it reports, so the turn is still at work.
  await expect(asks.getByText('Anything to add before I report?')).toBeVisible({ timeout: 15_000 })
  // What the lead was handed from the notebook is not chat.
  await expect(chat.getByText('hello.py is mine.')).toHaveCount(0)

  // Talk has both notes, each with who wrote it, beside the two tasks and the two reports, in the order of time.
  await expect(chat.getByRole('tab', { name: /Notes/ })).toHaveCount(0)
  const tab = chat.getByRole('tab', { name: /^Talk/ })
  await expect(tab).toContainText('6')
  await tab.click()
  await expect(chat.locator('.channel-message')).toHaveCount(6)
  await expect(notes).toHaveCount(2)
  const hello = notes.filter({ hasText: 'hello.py is mine.' })
  await expect(hello.locator('.channel-head')).toContainText(/^Reviewer → everyone · note\d\d/)
  await expect(notes.filter({ hasText: 'check.py is mine.' }).locator('.channel-head')).toContainText(
    /^Reviewer 2 → everyone · note\d\d/,
  )
  await expect(chat.locator('.channel-message').first()).toContainText('· task')
  await expect(chat.locator('.channel-message').last()).toContainText('· report')

  // The lead goes on once it is answered. (KOLONİ's own note of where the turn ended is for the next answer: in no tab.)
  await chat.getByRole('tab', { name: 'Chat' }).click()
  await asks.getByRole('radio', { name: 'no', exact: true }).check()
  await page.keyboard.press('Enter')
  await expect(chat.getByText('The notes are in.')).toBeVisible()
  await tab.click()
  await expect(chat.locator('.channel-message')).toHaveCount(6)
  await chat.getByRole('tab', { name: 'Chat' }).click()

  // On the canvas the notes are on cards (K-shared-bagli; batch-26): each reviewer's on its own, level with its box and
  // joined to it by one line. Clear of every box.
  await expect(page.locator('.react-flow__node-shared')).toHaveCount(2)
  const block = (who: string) => page.getByRole('region', { name: `${who}: shared, noted, remembered`, exact: true })
  await expect(block('Reviewer')).toContainText('“hello.py is mine.”')
  await expect(block('Reviewer 2')).toContainText('“check.py is mine.”')
  await expect(page.locator('.react-flow__node-agent')).toHaveCount(3)
  await expect.poll(() => overlapping(page)).toBe(false)
  // A line runs to the card of each reviewer; with the request and the two hand-offs, five.
  await expect(page.locator('.react-flow__edge')).toHaveCount(5)
  await settled(page)
  mkdirSync(B26, { recursive: true })
  await page.screenshot({ path: path.join(B26, 'cards-no-teams-light.png') })

  // A note's row opens Talk at that note.
  await block('Reviewer 2')
    .getByRole('button', { name: /check\.py is mine\.” - open it on the Talk tab$/ })
    .click()
  await expect(tab).toHaveAttribute('aria-selected', 'true')
  await expect(notes.filter({ hasText: 'check.py is mine.' })).toBeInViewport()

  // The lead's own window shows each note it was handed as a note from the notebook, with
  // who wrote it - not as a message sent to it. (The lead is selected first, so that the double
  // click lands twice on a node that has stopped moving.)
  const inspector = page.getByRole('complementary', { name: 'Inspector' })
  const lead = page
    .locator('.react-flow__node-agent')
    .filter({ has: page.locator('.node-title', { hasText: /^Orchestrator$/ }) })
    .locator('.node-title')
  await lead.click()
  await expect(inspector).toContainText('Orchestrator')
  await lead.dblclick()
  const own = page.getByRole('region', { name: 'Agent window' })
  await openAgentFold(own, 'Every step as recorded')
  await expect(own.getByText('note from the notebook, written by Reviewer', { exact: true })).toBeVisible()
  await expect(own.getByText('note from the notebook, written by Reviewer 2')).toBeVisible()

  // A reload shows the same notes from the records. (In the dark theme: its picture too.)
  await page.evaluate(() => localStorage.setItem('koloni-theme', 'dark'))
  await page.reload()
  await page.getByRole('region', { name: 'Chat' }).getByRole('tab', { name: /^Talk/ }).click()
  await expect(chat.locator('.channel-message')).toHaveCount(6)
  await expect(notes).toHaveCount(2)
  await expect(block('Reviewer 2')).toContainText('“check.py is mine.”')
  await page.getByRole('region', { name: 'Chat' }).getByRole('tab', { name: 'Chat' }).click()
  await expect.poll(() => overlapping(page)).toBe(false)
  await settled(page)
  await page.screenshot({ path: path.join(B26, 'cards-no-teams-dark.png') })
})

test('a turn that used nothing has no card, and Talk says what it is for', async ({ page }) => {
  await openFreshConversation(page)
  const chat = page.getByRole('region', { name: 'Chat' })
  await page.getByLabel('Message', { exact: true }).fill('hello')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(chat.getByText('Hello! Ask me to read or change a file.')).toBeVisible()
  await expect(page.locator('.react-flow__node-agent')).toHaveCount(1)
  await expect(page.locator('.react-flow__node-shared')).toHaveCount(0)
  await chat.getByRole('tab', { name: 'Talk', exact: true }).click()
  await expect(chat.getByText(/^What agents say to each other, and the notes they leave/)).toBeVisible()
})
