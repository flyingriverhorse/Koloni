import { existsSync, readFileSync } from 'node:fs'
import path from 'node:path'
import { expect, test } from './fixtures'
import { agentFold, branchOf, openFreshConversation, rail, repoProject, shot } from './helpers'

test.use({ viewport: { width: 1440, height: 900 } })

// 0.2.0: each agent the Orchestrator opens works on a git branch of its own - in a project that is a repository.
let root = ''
test.beforeEach(() => {
  root = repoProject('19b')
})

test('two agents work on branches of their own: nothing is in the project until you say so, once per agent', async ({
  page,
}) => {
  const ALPHA = path.join(root, 'alpha.txt')
  const BETA = path.join(root, 'beta.txt')
  const cid = await openFreshConversation(page, { root })
  const chat = page.getByRole('region', { name: 'Chat' })
  const agents = page.locator('.react-flow__node-agent')
  const box = (name: RegExp) => agents.filter({ has: page.locator('.node-title', { hasText: name }) })
  const inspector = page.getByRole('complementary', { name: 'Inspector' })
  // The Workspace window (slice 42c): the project's tree, and what this conversation changed in it.
  const counter = page.getByRole('button', { name: /^Workspace/ })
  const files = page.getByRole('region', { name: 'Workspace' })
  const tree = files.getByRole('tree', { name: 'Files' })
  await expect(page.getByRole('button', { name: /^Permission level:/ })).toBeAttached() // (the chat's level: there with a chat)

  await page.getByLabel('Message', { exact: true }).fill('two coders in their own copies')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  // (0.2.1: no card asks before an agent opens - both open at once.)

  // Each wrote its file - on its branch. Nothing was asked change by change; the quick one is
  // done, and ONE card asks whether its branch is merged. The other is at work.
  // (0.2.0: a finished agent's work is committed on its branch and waits on its card, for you or the Orchestrator.)
  const second = await branchOf(page, cid, 'Coder 2')
  const kept = (branch: string) => chat.locator('.cmd-approval', { hasText: `Merge ${branch} into main?` })
  const heading = (branch: string) => `Merge ${branch} into main? · 1 file`
  await expect(chat.getByText(heading(second))).toBeVisible({ timeout: 15_000 })
  // (Where each works, and whose copy a file is in, the side panel says: the node is three lines - the user's, 5 Nov.)
  await expect(box(/^Coder$/)).toContainText('1 file')
  await expect(box(/^Coder 2$/)).toContainText('1 file')
  // (Its work is over: what it changed waits on the card, not the agent - 0.2.0.)
  await expect(box(/^Coder 2$/)).toContainText('Done')
  await expect(chat.getByRole('button', { name: 'Approve' })).toHaveCount(0)
  await expect(chat.getByRole('button', { name: 'Merge', exact: true })).toHaveCount(1)
  // The turn does not wait for the card (0.2.0): the top bar names the agent still at work, and the chat's line
  // counts what waits for you beside it.
  await expect(page.locator('[data-run="running"]')).toHaveText(/^WORKING · Coder$/)
  await expect(chat.getByRole('button', { name: '1 agent at work · 1 waits for you' })).toBeVisible()
  // Neither file is in the project, and Workspace marks what is.
  expect(existsSync(ALPHA)).toBe(false)
  expect(existsSync(BETA)).toBe(false)
  await counter.click()
  await expect(tree.getByRole('treeitem', { name: /^hello\.py/ })).toBeVisible()
  await expect(tree.getByRole('treeitem', { name: /^(alpha|beta)\.txt/ })).toHaveCount(0)
  await files.getByRole('button', { name: 'Close workspace' }).click()

  // The inspector shows the same card with the agent it is of: the file, with its diff.
  await box(/^Coder 2$/)
    .locator('.node-head')
    .click()
  await expect(inspector.getByText(heading(second))).toBeVisible()
  await inspector.getByText('beta.txt').first().click()
  await expect(inspector.locator('.diff-add')).toContainText('beta')
  await page.waitForTimeout(400) // the canvas moves its view over a fifth of a second
  await shot(page, '19b-one-card-for-an-agent')

  // The Work page (0.2.3): the branch waits for you, first; its card is in the agent's row under Finished, once. Merge
  // there: the project has the file, as a commit of the branch's, and nothing of it waits.
  await rail(page, 'Work').click()
  const work = page.locator('.ready-page')
  await work.getByRole('button', { name: 'Show it below' }).click()
  const row = work.getByRole('listitem', { name: /^Coder 2: / })
  await expect(row).toBeFocused()
  await expect(row).toContainText('on its branch')
  await expect(work.getByText(heading(second))).toHaveCount(1)
  await row.getByRole('button', { name: 'Merge', exact: true }).click()
  await expect.poll(() => existsSync(BETA) && readFileSync(BETA, 'utf8')).toBe('beta\n')
  await expect(row).toContainText('in the project', { timeout: 15_000 })
  await expect(work.getByRole('region', { name: 'Waits for you' })).toHaveCount(0)
  await rail(page, 'Canvas').click()
  await counter.click()
  await expect(tree.getByRole('treeitem', { name: /^beta\.txt/ })).toBeVisible()
  await expect(tree.getByRole('treeitem', { name: /^alpha\.txt/ })).toHaveCount(0)
  await files.getByRole('button', { name: 'Close workspace' }).click()
  // (its Changes are open from the start, on its card)
  await expect(agentFold(inspector, 'Changes').locator('.chat-change', { hasText: 'beta.txt' })).toContainText('Merged')
  expect(existsSync(ALPHA)).toBe(false)

  // The other one is done later, and is asked about by itself. Discard: nothing of it is taken.
  const first = await branchOf(page, cid, 'Coder')
  await expect(chat.getByText(heading(first))).toBeVisible({ timeout: 15_000 })
  await kept(first).getByRole('button', { name: 'Discard' }).click()
  await expect(chat.getByText('Both coders are done; not all of it was applied.')).toBeVisible({ timeout: 15_000 })
  await expect(page.getByText('DONE', { exact: true })).toBeVisible()
  expect(existsSync(ALPHA)).toBe(false)
  expect(readFileSync(BETA, 'utf8')).toBe('beta\n')
})
