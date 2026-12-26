import { rmSync } from 'node:fs'
import path from 'node:path'
import type { Page } from '@playwright/test'
import { expect, test } from './fixtures'
import { appSettings, level, openFreshConversation, putAppBack } from './helpers'
import { PROJECT_DIR } from './paths.mjs'

// (The Lead's tiles outlive the spec: put back for the specs after it.)
test.afterAll(async ({ request }) => putAppBack(request))

const tidy = () => rmSync(path.join(PROJECT_DIR, 'farewell.py'), { force: true })
test.beforeEach(tidy)
test.afterEach(tidy)

/** The farewell asked for at Full auto (nothing waits for a decision), and who wrote it: [path, role]. */
async function farewell(page: Page, cid: string) {
  await level(page, 'full_auto')
  await page.getByLabel('Message', { exact: true }).fill('make farewell')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  const written = async () => {
    const snap = await (await page.request.get(`/api/conversations/${cid}`)).json()
    const by = new Map(snap.agents.map((a: { id: string; role_name: string }) => [a.id, a.role_name]))
    return snap.file_changes.map((c: { path: string; agent_id: string }) => [c.path, by.get(c.agent_id)])
  }
  await expect.poll(written, { timeout: 20_000 }).toHaveLength(1)
  return written()
}

test('the Orchestrator as it comes writes a small job itself; its write tiles unticked, it hands it to a Coder', async ({
  page,
}) => {
  const itself = await openFreshConversation(page)
  // (0.2.1: no "Who changes the files" any more - Settings › How agents work points to the tiles, behind Answer in's ⓘ.)
  const settings = await appSettings(page, 'How agents work')
  await expect(settings.getByLabel('Who changes the files')).toHaveCount(0)
  await expect(settings.getByLabel('Answer in')).toHaveAccessibleDescription(
    /Whether the Orchestrator changes files is not a setting here but its Tools tiles/,
  )
  await page.getByRole('button', { name: 'Close settings' }).click()
  expect(await farewell(page, itself)).toEqual([['farewell.py', 'Lead']])
  tidy()

  const handed = await openFreshConversation(page, { leadWrites: false })
  expect(await farewell(page, handed)).toEqual([['farewell.py', 'Coder']])
  await expect(page.locator('.react-flow__node-agent').filter({ hasText: 'Coder' })).toHaveCount(1)
})
