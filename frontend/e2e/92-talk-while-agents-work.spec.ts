import { readdirSync, readFileSync } from 'node:fs'
import path from 'node:path'
import { expect, test } from './fixtures'
import { OWN, openFreshConversation, repoProject, steps, putAppBack } from './helpers'

// (The app's settings outlive the spec - 0.1.11: what it changed is put back for the specs after it.)
test.afterAll(async ({ request }) => putAppBack(request))

/** The project's files and what each holds: the same before and after, as nothing of the Coder reached it. */
const files = () =>
  Object.fromEntries(
    readdirSync(root)
      .filter(name => name.endsWith('.py'))
      .map(name => [name, readFileSync(path.join(root, name), 'utf8')]),
  )
// 0.2.0: an agent goes on after its answer on a git branch of its own - in a project that is a repository; where git
// holds no branch it works in the project itself and is waited for.
let root = ''
test.beforeEach(() => {
  root = repoProject('92')
})

// 0.2.0: the Orchestrator's answer ends while the agent it opened in the background works on - the line over the chat
// says who is at work with no answer running, your next message is answered at once, Stop on the agent's node stops it
// alone, and your message after that is answered knowing you stopped it. The stand-in model holds the Coder's step till
// it is stopped (fake-model.mjs, `talk92`).
test('92: the answer ends and the agent works on, the line over the chat, and Stop on one agent', async ({ page }) => {
  const id = await openFreshConversation(page, { root })
  const patched = await page.request.patch(`/api/conversations/${id}`, {
    data: { permission_mode: 'full_auto' },
    headers: OWN,
  })
  expect(patched.ok()).toBe(true)
  const before = files()
  const chat = page.getByRole('region', { name: 'Chat' })
  await page.getByRole('textbox', { name: 'Message', exact: true }).fill('talk while agents work')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(chat.getByText('Coder is at work on it.')).toBeVisible()
  const line = chat.getByRole('button', { name: /^1 agent at work/ })
  await expect(line).toBeVisible()

  // Your word while the Coder works: its answer is over, so your message is answered at once in an answer of its own.
  await page.getByRole('textbox', { name: 'Message', exact: true }).fill('how is it going?')
  await chat.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(chat.getByText('Coder is still at work.')).toBeVisible()
  await expect(line).toBeVisible()
  // A reloaded page still lists it with its Stop: an agent at work is never hidden.
  await page.reload()
  await expect(line).toBeVisible()

  await line.click()
  const panel = chat.getByRole('region', { name: 'At work in this chat' })
  await expect(panel).toContainText(/Coder · working · since \d\d:\d\d/)
  await expect(panel.getByRole('button', { name: 'Message Coder' })).toBeVisible()

  // Stop on the Coder's node stops it alone: the chat says so (under the answer that opened it, folded - opened here).
  const coder = page
    .locator('.react-flow__node-agent')
    .filter({ has: page.locator('.node-title', { hasText: /^Coder$/ }) })
  await coder.getByRole('button', { name: 'Stop Coder' }).click()
  await expect(line).toBeHidden()
  await steps(chat)
  // (the stand-in's Coder is held before it writes anything: its stop leaves no card)
  await expect(
    chat.getByText(/^You stopped Coder\. It left no change: there is no work of it to take in\.$/),
  ).toBeVisible()
  // Nothing wakes the Orchestrator by itself: your next message's answer reads that you stopped it.
  await page.getByRole('textbox', { name: 'Message', exact: true }).fill('and now?')
  await chat.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(chat.getByText('Coder is stopped; I will not open it again.')).toBeVisible()
  expect(files()).toEqual(before)
  const snap = await (await page.request.get(`/api/conversations/${id}`)).json()
  expect(snap.runs).toHaveLength(3) // (each message its own answer)
})

// 0.2.0 (S3): a background Coder that ends after the answer wakes a new answer of the Orchestrator's - no message of
// yours above it, "Coder reported" in its place; it is still there after a reload, and a woken answer is stopped
// like any answer.
test('92: a finished Coder’s report wakes an answer, and a woken answer is stopped like any', async ({ page }) => {
  const id = await openFreshConversation(page, { root })
  const patched = await page.request.patch(`/api/conversations/${id}`, {
    data: { permission_mode: 'full_auto' },
    headers: OWN,
  })
  expect(patched.ok()).toBe(true)
  const chat = page.getByRole('region', { name: 'Chat' })
  const box = page.getByRole('textbox', { name: 'Message', exact: true })
  await box.fill('wake me when it is done')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(chat.getByText('Coder is at work on it.')).toBeVisible()
  await expect(chat.getByText('Coder counted the words of hello.py: 3.')).toBeVisible({ timeout: 15_000 })
  await expect(chat.getByRole('note').filter({ hasText: /^Coder reported · / })).toBeVisible()
  // One request, one picture (0.2.3): your message, its answer, the Coder and the answer its report woke - one row in
  // Recent -, and under the last answer the whole of it.
  const boxes = page.locator('.react-flow__node')
  await expect(boxes).toHaveCount(4)
  await expect(boxes.locator('.node-title')).toHaveText(['You', 'Orchestrator', 'Coder', 'Orchestrator'])
  await page.getByRole('button', { name: /^Recent/ }).click()
  const recent = page.getByRole('complementary', { name: 'Recent' })
  await expect(recent.getByRole('listitem')).toHaveCount(1)
  await expect(recent.getByRole('listitem')).toContainText('wake me when it is done')
  await page.keyboard.press('Escape')
  await expect(chat.getByText(/^your request: 2 answers in /)).toBeVisible()
  await page.reload()
  await expect(chat.getByRole('note').filter({ hasText: /^Coder reported · / })).toBeVisible()
  await expect(chat.getByText('Coder counted the words of hello.py: 3.')).toBeVisible()

  // A woken answer that keeps working: Stop on the chat stops it, as any answer.
  await box.fill('wake me and hold it')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(chat.getByRole('note').filter({ hasText: /^Coder reported · / })).toHaveCount(2, { timeout: 15_000 })
  await chat.getByRole('button', { name: 'Stop', exact: true }).click()
  await expect
    .poll(async () => {
      const snap = await (await page.request.get(`/api/conversations/${id}`)).json()
      return snap.runs.at(-1).woken && snap.runs.at(-1).status
    })
    .toBe('cancelled')
})
