import { existsSync } from 'node:fs'
import path from 'node:path'
import { expect, test } from './fixtures'
import { OWN, openFreshConversation, putAppBack, rail, repoProject, setProject } from './helpers'

// (The app's settings outlive the spec: what it changed is put back for the specs after it.)
test.afterAll(async ({ request }) => putAppBack(request))

// 0.2.0 (step 8, S4): ☾ Away is gone - leaving work running is a sentence you type. "do these two, I'm going": the
// Orchestrator opens two agents in the background and its answer ends. Coder's report wakes an answer that takes its work
// in and notes the decision under Decided for you; Tester's command waits on its card and holds Tester alone - Coder
// finished meanwhile. The stand-in model: fake-model.mjs, `leave`.
test('k-leave: "do these two, I\'m going" - two agents, a wake, take_in, Decided for you, a card holds its agent alone', async ({
  page,
}) => {
  test.setTimeout(90_000)
  // (a repository: each agent works on a branch of its own, and its work waits on a card to take in)
  const root = repoProject('k-leave')
  const bye = path.join(root, 'bye.py')
  await setProject(page, { spawn_approval: 'never' })
  const id = await openFreshConversation(page, { root })
  // (Tester's command names a secret file: a card at Full auto too - fake-model.mjs, `CARDED`)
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
  // Coder's report woke an answer that took its work in - while Tester's card still waits
  await expect(chat.getByText('Took in Coder’s bye.py; Tester waits on your card.')).toBeVisible({ timeout: 30_000 })
  await expect(chat.getByText('after Coder’s report')).toBeVisible()
  expect(existsSync(bye)).toBe(true)
  const snap = await (await page.request.get(`/api/conversations/${id}`)).json()
  const tester = snap.agents.find((one: { name: string }) => one.name === 'Tester')
  const coder = snap.agents.find((one: { name: string }) => one.name === 'Coder')
  expect(coder.status).toBe('completed')
  expect(tester.status).not.toBe('completed')
  const card = snap.commands.find((one: { command: string }) => one.command === 'python check.py .env')
  expect(card.status).toBe('proposed')
  // what was decided for you while nobody watched, on Work
  await rail(page, 'Work').click()
  const decided = page.getByRole('region', { name: /^Decided for you/ })
  await expect(decided.getByRole('listitem').filter({ hasText: 'Took bye.py in as Coder wrote it' })).toBeVisible({
    timeout: 20_000,
  })
  // your no to Tester's card: it finishes, and its report wakes one more answer
  const refused = await page.request.post(`/api/commands/${card.id}/reject`, { headers: OWN, data: {} })
  expect(refused.ok()).toBe(true)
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
