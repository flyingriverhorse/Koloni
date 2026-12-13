import { existsSync, readFileSync, rmSync } from 'node:fs'
import path from 'node:path'
import { expect, test } from './fixtures'
import { level, openFreshConversation, shot } from './helpers'
import { PROJECT_DIR } from './paths.mjs'

test.use({ viewport: { width: 1440, height: 900 } })

// 0.1.14, the second review of k-dal-her: the e2e project is a folder inside the checkout's repository, where git
// holds no branch - each agent works in the project itself, one place, and two that want one file take turns.
const NOTES = path.join(PROJECT_DIR, 'notes.txt')
/** The file this spec's turn writes is not left behind: the specs share the backend and the project. */
const tidy = () => rmSync(NOTES, { force: true })
test.beforeEach(tidy)
test.afterEach(tidy)

test('two agents in the project itself want one file: the second waits for the first, then reads it again and adds its line', async ({
  page,
}) => {
  await openFreshConversation(page)
  const agents = page.locator('.react-flow__node-agent')
  const box = (name: RegExp) => agents.filter({ has: page.locator('.node-title', { hasText: name }) })
  await expect(page.getByRole('button', { name: /^Permission level:/ })).toBeAttached() // (the chat's level: there with a chat)
  await level(page, 'auto_edit')

  await page.getByLabel('Message', { exact: true }).fill('two coders share a file')
  await page.getByRole('button', { name: 'Send', exact: true }).click()

  // The first Coder wrote notes.txt in the project itself and is still at work; the second reaches for the same
  // file: it waits, and its box says for whom and which file.
  await expect(box(/^Coder 2$/)).toContainText('waits for Coder · notes.txt', { timeout: 15_000 })
  await expect(box(/^Coder$/)).not.toContainText('waits for')
  await expect(page.locator('.react-flow__edge.edge-waits')).toHaveCount(1)
  expect(readFileSync(NOTES, 'utf8')).toBe('first\n') // (in the project as it writes it: no branch, no card)
  await page.waitForTimeout(400) // the canvas moves its view over a fifth of a second
  await shot(page, '19d-in-the-project-waits-for-file')

  // The first is done: the second, told it has not read the file as it is now, reads it and adds its line.
  await expect.poll(() => existsSync(NOTES) && readFileSync(NOTES, 'utf8'), { timeout: 30_000 }).toBe('first\nsecond\n')
  await expect(page.getByText(/waits for Coder/)).toHaveCount(0)
})
