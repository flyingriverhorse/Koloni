import { expect, test } from './fixtures'
import { existsSync, readFileSync } from 'node:fs'
import path from 'node:path'
import { openFreshConversation, answerAsk } from './helpers'
import { PROJECT_DIR } from './paths.mjs'

const hello = () => readFileSync(path.join(PROJECT_DIR, 'hello.py'), 'utf8')

test('ask the agent for an edit, see it on disk at once, then revert it', async ({ page }) => {
  // The Lead writes the file itself here: a conversation with slice 48's default switched off.
  await openFreshConversation(page)

  await page.getByLabel('Message', { exact: true }).fill('say hello instead of hi')
  await page.getByRole('button', { name: 'Send', exact: true }).click()

  // The agent reads the file, then edits it: at Full auto (every chat's level) it is written at once.
  const changes = page.getByRole('region', { name: 'Workspace' })
  await expect(page.getByText('Updated the greeting in hello.py.')).toBeVisible()
  await expect(page.locator('[data-run="completed"]')).toBeVisible()
  // An answer over folds its steps into one line ("Completed 2 steps in <1s") - with the fake model often before any
  // look at them: opened, they show it read the file.
  const steps = page.locator('details.turn-steps')
  await steps.locator('summary').click()
  await expect(
    steps.getByText('read_file hello.py').first(),
    `the answer's steps, opened: ${await steps.evaluateAll(all => all.map(one => [(one as HTMLDetailsElement).open, one.textContent]))}`,
  ).toBeVisible()
  // (In the state's panel: beside the state only while no other chat is at work or waits.)
  await page.locator('.topbar .now').click()
  await expect(page.getByRole('dialog', { name: 'What is going on' })).toContainText('120 in, 54 out')
  await page.keyboard.press('Escape')
  expect(hello()).toBe("print('hello')\n")

  // The canvas shows the work as real records: You and the Agent (its tools and files are in its panel).
  await expect(page.locator('.react-flow__node')).toHaveCount(2)

  // A reload rebuilds the same view from the server.
  await page.reload()
  await expect(page.getByText('Updated the greeting in hello.py.')).toBeVisible()
  await expect(page.locator('.react-flow__node')).toHaveCount(2)

  // Dragging one node by hand moves that node; the other stays, and both stay in sight.
  const nodes = page.locator('.react-flow__node')
  const placed = () =>
    nodes.evaluateAll(all =>
      all.map(n => `${(n as HTMLElement).style.visibility}|${(n as HTMLElement).style.transform}`),
    )
  const viewport = () => page.locator('.react-flow__viewport').evaluate(el => (el as HTMLElement).style.transform)
  // Wait until the view has finished fitting itself to the work.
  let last = ''
  await expect
    .poll(
      async () => {
        const [was, now] = [last, await viewport()]
        last = now
        return was === now
      },
      { intervals: [300] },
    )
    .toBe(true)
  const before = await placed()
  const grabbed = await nodes.nth(1).boundingBox()
  if (!grabbed) throw new Error('the node has no place on screen')
  await page.mouse.move(grabbed.x + grabbed.width / 2, grabbed.y + 12)
  await page.mouse.down()
  await page.mouse.move(grabbed.x + grabbed.width / 2 + 8, grabbed.y + 60, { steps: 6 })
  const held = await placed()
  expect(held.map(p => p.split('|')[0])).toEqual(['visible', 'visible'])
  await page.mouse.up()
  const after = await placed()
  expect(after[1]).not.toBe(before[1])
  expect(after[0]).toBe(before[0])

  await page.getByRole('tab', { name: /^Workspace/ }).click()
  await changes.getByRole('treeitem', { name: /^hello\.py modified/ }).click()
  await changes.getByRole('button', { name: 'Put it back as it was' }).click()
  await expect(changes.locator('.change-actions').getByText('Reverted', { exact: true })).toBeVisible()
  expect(hello()).toBe("print('hi')\n")
})

test('a message sent while the agent waits is queued, and answering lets it run', async ({ page }) => {
  // (The Orchestrator asks before it changes .github/AGENTS.md: the turn waits for the answer - 0.2.1's k-yol-kartsiz,
  // a file tool waits on no card; the first test shows the change a user sees now, written at once with its Revert.)
  const agents = path.join(PROJECT_DIR, '.github', 'AGENTS.md')
  const before = existsSync(agents)
  await openFreshConversation(page)

  await page.getByLabel('Message', { exact: true }).fill('flip the agents file, queued behind it')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(page.locator('[data-run="waiting_approval"]')).toBeVisible()

  await page.getByLabel('Message', { exact: true }).fill('hello there')
  await page.getByRole('button', { name: 'After this answer' }).click()
  const chat = page.getByRole('region', { name: 'Chat' })
  await expect(chat.getByText('Queued', { exact: true })).toBeVisible()

  await answerAsk(chat)
  await expect(chat.getByText('Okay, I left AGENTS.md unchanged.')).toBeVisible()
  // The queued message runs next, on its own.
  await expect(chat.getByText('Hello! Ask me to read or change a file.')).toBeVisible()
  await expect(chat.getByText('Queued', { exact: true })).toHaveCount(0)
  expect(existsSync(agents)).toBe(before)
})
