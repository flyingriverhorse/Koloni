import { execFileSync } from 'node:child_process'
import { readFileSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { expect, test } from './fixtures'
import { branchOf, openFreshConversation, repoProject, shot } from './helpers'

test.use({ viewport: { width: 1440, height: 900 } })

const NUMBERS = ['one', 'two', 'three', 'four', 'five', 'six', 'seven']
const text = (lines: string[]) => lines.map(line => `${line}\n`).join('')

// 0.2.0: the Coder works on a git branch of its own, in a project that is a repository - lines.txt committed in it,
// and a pytest config of its own (the e2e project's files sit under the checkout, whose pyproject.toml pytest reads).
let root = ''
test.beforeEach(() => {
  root = repoProject('30', { 'lines.txt': text(NUMBERS), 'pytest.ini': '[pytest]\n' })
})

test('your uncommitted change to a file the branch changes stands in the way: Merge merges nothing and says why; once you commit it, the branch merges beside it', async ({
  page,
}) => {
  // (the Coder stays at work a while after each of its two writes)
  test.setTimeout(90_000)
  const LINES = path.join(root, 'lines.txt')
  await openFreshConversation(page, { root })
  const chat = page.getByRole('region', { name: 'Chat' })
  await page.getByLabel('Message', { exact: true }).fill('a clash in lines.txt')
  await page.getByRole('button', { name: 'Send', exact: true }).click()

  // The Coder has changed line two on its branch and is still at work. Meanwhile, by the user's own hand, the
  // project's file changes on another line - not committed.
  await expect(
    page.locator('.react-flow__node-agent').filter({ has: page.locator('.node-title', { hasText: /^Coder$/ }) }),
  ).toContainText('1 file', { timeout: 15_000 })
  writeFileSync(LINES, text(NUMBERS.map(line => (line === 'six' ? 'SIX-user' : line))))

  // One card: its branch and its two files (the change and the Coder's test).
  await expect(chat.getByText('Put 2 files into your folder?').last()).toBeVisible({ timeout: 30_000 })
  // Merge: your change is in the way - nothing is merged, and the card says why and what to do.
  // (the card may say so before the click: its refusal is waited for, or the commit below is there first)
  const refused = page.waitForResponse(answer => answer.url().endsWith('/approve') && answer.status() === 409)
  await chat.getByRole('button', { name: 'Put it in', exact: true }).click()
  await refused
  await expect(chat.getByText('Your folder has changes that are not committed: lines.txt')).toBeVisible({
    timeout: 15_000,
  })
  expect(readFileSync(LINES, 'utf8')).toBe(text(NUMBERS.map(line => (line === 'six' ? 'SIX-user' : line))))
  await shot(page, '30-in-the-way')

  // Committed by the user: back at the window the card knows (K60), and Merge brings the branch in beside it.
  const git = (...args: string[]) => execFileSync('git', args, { cwd: root, stdio: 'pipe' })
  git('commit', '-q', '-am', 'mine')
  const merge = chat.getByRole('button', { name: 'Put it in', exact: true })
  await page.evaluate(() => window.dispatchEvent(new Event('focus')))
  // (at most one look in 10 s a card: this one comes by itself as they are over)
  await expect(chat.getByRole('note', { name: 'It cannot go in yet' })).toHaveCount(0, { timeout: 30_000 })
  await merge.click()
  await expect(chat.getByText('Put 2 files into your folder?')).toHaveCount(0, { timeout: 15_000 })
  await expect
    .poll(() => readFileSync(LINES, 'utf8'))
    .toBe(text(NUMBERS.map(line => ({ two: 'TWO-agent', six: 'SIX-user' })[line] ?? line)))
  expect(readFileSync(path.join(root, 'test_lines.py'), 'utf8')).toContain("assert 'TWO-agent' in said")

  // The answer ends with where the work is. Undo makes a commit that reverts it: the files are as they were before.
  const line = chat.getByRole('group', { name: 'What Coder made' })
  await expect(line).toContainText('2 files went into your folder. Coder changed them: 1 new file, 1 changed file')
  await line.getByRole('button', { name: 'Undo' }).click()
  await expect(line).toContainText('Undone: 2 files were put back as they were before.', { timeout: 15_000 })
  expect(execFileSync('git', ['log', '-1', '--format=%s'], { cwd: root, encoding: 'utf8' }).trim()).toMatch(/^Revert "/)
  expect(readFileSync(path.join(root, 'lines.txt'), 'utf8')).not.toContain('TWO-agent')
})
