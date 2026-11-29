import { rmSync } from 'node:fs'
import path from 'node:path'
import { expect, test } from './fixtures'
import { level, openFreshConversation, saveSettings, appSettings, putAppBack } from './helpers'
import { PROJECT_DIR } from './paths.mjs'

// (The app's settings outlive the spec - 0.1.11: what it changed is put back for the specs after it.)
test.afterAll(async ({ request }) => putAppBack(request))

const tidy = () => rmSync(path.join(PROJECT_DIR, 'farewell.py'), { force: true })
test.beforeEach(tidy)
test.afterEach(tidy)

test('in a new conversation the Lead hands code to a Coder; switched to doing it itself and saved, that is kept', async ({
  page,
  request,
}) => {
  const url = `/api/conversations/${await openFreshConversation(page, { leadWrites: false })}`
  // Files are written without asking: neither the Coder nor its change waits for a decision.
  await level(page, 'auto_edit')

  // (Every chat follows it: Settings › The app › How agents work - 0.1.11.)
  const settings = await appSettings(page, 'How agents work')
  await expect(settings.getByLabel('Who changes the files')).toHaveValue('delegates')
  await page.getByRole('button', { name: 'Close settings' }).click()

  await page.getByLabel('Message', { exact: true }).fill('make farewell')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(page.getByRole('region', { name: 'Chat' }).getByText('The coder added a farewell.')).toBeVisible({
    timeout: 20_000,
  })
  await expect(page.locator('.react-flow__node-agent').filter({ hasText: 'Coder' })).toHaveCount(1)

  const snap = await (await request.get(url)).json()
  const coder = snap.agents.find((a: { role_name: string }) => a.role_name === 'Coder')
  expect(snap.file_changes.map((c: { path: string; agent_id: string }) => [c.path, c.agent_id])).toEqual([
    ['farewell.py', coder.id],
  ])

  await appSettings(page, 'How agents work')
  await settings.getByLabel('Who changes the files').selectOption('itself')
  await saveSettings(page, 'How agents work')
  await expect.poll(async () => (await (await request.get('/api/settings')).json()).lead_work).toBe('itself')
  // opened again, it starts from what is saved
  await appSettings(page, 'How agents work')
  await expect(settings.getByLabel('Who changes the files')).toHaveValue('itself')
})
