import { existsSync, mkdirSync, rmSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { expect, test } from './fixtures'
import { OWN, openFreshConversation, putAppBack, rail, repoProject, setProject } from './helpers'
import { OUTSIDE_DIR } from './paths.mjs'

// Tester's command (fake-model.mjs, `LEAVE_GATE`): a script outside the project that ends once the file beside it is
// there - written by this spec, so Tester is held as long as the spec needs it, whatever the machine's pace.
const GATE = path.join(OUTSIDE_DIR, 'k-leave-gate.py')
const OPEN = path.join(OUTSIDE_DIR, 'k-leave-gate.open')
const SCRIPT = `import os, sys, time
gate = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'k-leave-gate.open')
for _ in range(3000):
    if os.path.exists(gate):
        print('the gate opened')
        sys.exit(0)
    time.sleep(0.1)
sys.exit(1)
`

// (The app's settings outlive the spec: what it changed is put back for the specs after it.)
test.afterAll(async ({ request }) => putAppBack(request))
// (Whatever happened, Tester's command is let end: nothing of it runs on into the specs after.)
test.afterEach(() => {
  mkdirSync(OUTSIDE_DIR, { recursive: true })
  writeFileSync(OPEN, '')
})

// 0.2.0 (step 8, S4): ☾ Away is gone - leaving work running is a sentence you type. "do these two, I'm going": the
// Orchestrator opens two agents in the background and its answer ends. Coder's report wakes an answer that takes its work
// in and notes the decision under Decided for you; Tester's command, still running, holds Tester alone - Coder finished
// meanwhile (0.2.1: a command waits on no card; it was one). The stand-in model: fake-model.mjs, `leave`.
test('k-leave: "do these two, I\'m going" - two agents, a wake, take_in, Decided for you, a running command holds its agent alone', async ({
  page,
}) => {
  test.setTimeout(90_000)
  // (a repository: each agent works on a branch of its own, and its work waits on a card to take in)
  const root = repoProject('k-leave')
  const bye = path.join(root, 'bye.py')
  mkdirSync(OUTSIDE_DIR, { recursive: true })
  rmSync(OPEN, { force: true })
  writeFileSync(GATE, SCRIPT)
  await setProject(page, { spawn_approval: 'never' })
  const id = await openFreshConversation(page, { root })
  const patched = await page.request.patch(`/api/conversations/${id}`, {
    data: { permission_mode: 'full_auto' },
    headers: OWN,
  })
  expect(patched.ok()).toBe(true)
  const chat = page.getByRole('region', { name: 'Chat' })
  const box = page.getByRole('textbox', { name: 'Message', exact: true })
  await box.fill("do these two, I'm going")
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(chat.getByText('Coder and Tester are at work; go.')).toBeVisible({ timeout: 15_000 })
  // Coder's report woke an answer that took its work in - while Tester's command still runs
  await expect(chat.getByText('Took in Coder’s bye.py; Tester is still at work.')).toBeVisible({ timeout: 30_000 })
  await expect(chat.getByText('after Coder’s report')).toBeVisible()
  expect(existsSync(bye)).toBe(true)
  const snap = await (await page.request.get(`/api/conversations/${id}`)).json()
  const tester = snap.agents.find((one: { name: string }) => one.name === 'Tester')
  const coder = snap.agents.find((one: { name: string }) => one.name === 'Coder')
  expect(coder.status).toBe('completed')
  expect(tester.status).not.toBe('completed')
  const held = snap.commands.find((one: { command: string }) => one.command === `python -u ${GATE}`)
  expect(held.status).toBe('running')
  // what was decided for you while nobody watched, on Work
  await rail(page, 'Work').click()
  const decided = page.getByRole('region', { name: /^Decided for you/ })
  await expect(decided.getByRole('listitem').filter({ hasText: 'Took bye.py in as Coder wrote it' })).toBeVisible({
    timeout: 20_000,
  })
  // Tester's command ends: it finishes, and its report wakes one more answer
  writeFileSync(OPEN, '')
  await expect
    .poll(
      async () => {
        const now = await (await page.request.get(`/api/conversations/${id}`)).json()
        return now.messages.some((m: { content: string }) => m.content === 'Tester is done too.')
      },
      { timeout: 30_000 },
    )
    .toBe(true)
})
