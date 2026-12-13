import { existsSync, readFileSync } from 'node:fs'
import path from 'node:path'
import { expect, test } from './fixtures'
import { branchOf, level, openFreshConversation, repoProject, shot } from './helpers'

test.use({ viewport: { width: 1440, height: 900 } })

// 0.1.14: each Coder works on a git branch of its own, in a project that is a repository.
let root = ''
test.beforeEach(() => {
  root = repoProject('19a')
})

test('two agents want one file: neither waits for the other - each writes it on its own branch; the first is taken in, and the second’s card says they do not go together', async ({
  page,
}) => {
  const NOTES = path.join(root, 'notes.txt')
  const cid = await openFreshConversation(page, { root })
  const chat = page.getByRole('region', { name: 'Chat' })
  const agents = page.locator('.react-flow__node-agent')
  const box = (name: RegExp) => agents.filter({ has: page.locator('.node-title', { hasText: name }) })
  await expect(page.getByRole('button', { name: /^Permission level:/ })).toBeAttached() // (the chat's level: there with a chat)
  await level(page, 'auto_edit')

  await page.getByLabel('Message', { exact: true }).fill('two coders share a file')
  await page.getByRole('button', { name: 'Send', exact: true }).click()

  // Both have written notes.txt - each on its own branch: nobody waits, no line joins them.
  await expect(box(/^Coder 2$/)).toContainText('1 file', { timeout: 15_000 })
  await expect(box(/^Coder$/)).toContainText('1 file')
  const [first, second] = [await branchOf(page, cid, 'Coder'), await branchOf(page, cid, 'Coder 2')]
  expect(first).not.toBe(second)
  await expect(page.locator('.react-flow__edge.edge-waits')).toHaveCount(0)
  await expect(page.getByText(/waits for Coder/)).toHaveCount(0)
  expect(existsSync(NOTES)).toBe(false)
  await page.waitForTimeout(400) // the canvas moves its view over a fifth of a second
  await shot(page, '19a-agent-waits-for-file')

  // The Orchestrator takes the first in; the second's card says the two changes do not go together - nothing of it
  // is written over the first, and it waits for a word (or an agent to resolve it).
  await expect(page.getByText('DONE', { exact: true })).toBeVisible({ timeout: 30_000 })
  await expect.poll(() => existsSync(NOTES) && readFileSync(NOTES, 'utf8')).toBe('first\n')
  const card = chat.locator('.cmd-approval', { hasText: `Merge ${second} into main? · 1 file` })
  await expect(card).toContainText('Changed on both sides, and git does not put them together: notes.txt')
  await card.getByRole('button', { name: 'Discard' }).click()
  await expect(card).toHaveCount(0, { timeout: 15_000 })
  expect(readFileSync(NOTES, 'utf8')).toBe('first\n')
})
