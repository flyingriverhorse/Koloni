// Plan first with /candidates (0.2.0): in a chat that plans first, "/candidates 2 plan it, pl1" is a plan turn whose
// Orchestrator opens two Coders that only read, each answering with a plan, and waits for both; KOLONİ says that both
// reported, picks nothing and ranks nothing; the Orchestrator's answer is the plan it took - Coder 2's - which waits on
// the plan card as any plan does. Approved, its work is done once in a new turn: pl1.py in the project.
import { existsSync, rmSync } from 'node:fs'
import path from 'node:path'
import { expect, test } from './fixtures'
import { OWN, messageBox, openFreshConversation } from './helpers'
import { PROJECT_DIR } from './paths.mjs'

test.use({ viewport: { width: 1440, height: 900 } })

const FILE = path.join(PROJECT_DIR, 'pl1.py')

test.afterAll(() => rmSync(FILE, { force: true }))

test('/candidates 2 with Plan first on: two plans read, one plan to approve, its work done once', async ({ page }) => {
  test.setTimeout(90_000)
  rmSync(FILE, { force: true })
  const cid = await openFreshConversation(page)
  const patched = await page.request.patch(`/api/conversations/${cid}`, {
    data: { permission_mode: 'auto_edit', plan_first: true },
    headers: OWN,
  })
  expect(patched.ok()).toBe(true)
  const chat = page.getByRole('region', { name: 'Chat' })
  await messageBox(page).fill('/candidates 2 plan it, pl1')
  await messageBox(page).press('Enter')

  const card = chat.locator('.cmd-approval').filter({ hasText: 'Approve this plan?' })
  await expect(card).toBeVisible({ timeout: 40_000 })
  await expect(chat.getByText('2 of 2 plan candidates reported')).toBeVisible()
  await expect(chat.getByText("I take Coder 2's plan")).toBeVisible()
  expect(existsSync(FILE)).toBe(false)
  await card.getByRole('button', { name: 'Approve', exact: true }).click()
  await expect.poll(() => existsSync(FILE), { timeout: 40_000 }).toBe(true)
  await expect(chat.getByText('Did the plan: pl1.py is written.')).toBeVisible({ timeout: 20_000 })
})
