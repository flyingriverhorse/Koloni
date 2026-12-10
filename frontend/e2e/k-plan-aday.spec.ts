// Plan first with /candidates (0.1.12, k-plan-aday): in a chat that plans first, "/candidates 2 plan it, pl1" has the
// Orchestrator open two Coders that write plans and change nothing; the Judge (the fake model on the Fast tier) reads
// their texts; the card shows the plans as tabs (mock-up 1B), opening on KOLONİ's pick, and waits for the user; "Go
// with this plan" approves the visible one, whose work is done once in a new turn - pl1.py in the project - and the
// turn's note says whose plan it was.
import { existsSync, rmSync } from 'node:fs'
import path from 'node:path'
import { expect, test } from './fixtures'
import { OWN, messageBox, openFreshConversation } from './helpers'
import { judgeOnFast } from './judge-turn'
import { PROJECT_DIR } from './paths.mjs'

test.use({ viewport: { width: 1440, height: 900 } })

const FILE = path.join(PROJECT_DIR, 'pl1.py')

test.afterAll(() => rmSync(FILE, { force: true }))

test('/candidates 2 with Plan first on: two plans as tabs, the one picked is worked once', async ({ page }) => {
  test.setTimeout(90_000)
  rmSync(FILE, { force: true })
  const cid = await openFreshConversation(page)
  const putBack = await judgeOnFast(page.request)
  try {
    const patched = await page.request.patch(`/api/conversations/${cid}`, {
      data: { permission_mode: 'auto_edit', plan_first: true },
      headers: OWN,
    })
    expect(patched.ok()).toBe(true)
    const chat = page.getByRole('region', { name: 'Chat' })
    await messageBox(page).fill('/candidates 2 plan it, pl1')
    await messageBox(page).press('Enter')

    const card = chat.locator('.cmd-approval').filter({ hasText: 'Which plan goes on?' })
    await expect(card).toBeVisible({ timeout: 40_000 })
    await expect(card).toContainText('nothing was changed - 2 candidates each wrote a plan')
    await expect(card.getByRole('tab')).toHaveCount(2)
    // The Judge read the plans' texts: Coder 2's the longer, its pick - the tab the card opens on.
    await expect(card.getByRole('tab', { name: 'Coder 2 · 90' })).toHaveAttribute('aria-selected', 'true')
    await expect(card).toContainText("KOLONİ's pick: Coder 2's plan")
    // One plan at a time, rendered as an answer is; the arrow keys go from tab to tab.
    const shown = card.getByRole('tabpanel')
    await expect(shown).toContainText('Read it back')
    await card.getByRole('tab', { selected: true }).focus()
    await page.keyboard.press('ArrowLeft')
    await expect(card.getByRole('tab', { name: 'Coder · 60' })).toBeFocused()
    await expect(card.getByRole('tab', { name: 'Coder · 60' })).toHaveAttribute('aria-selected', 'true')
    await expect(shown).not.toContainText('Read it back')
    expect(existsSync(FILE)).toBe(false)
    // Coder 2's plan, picked by the user: its work starts in a new turn.
    await card.getByRole('tab', { name: 'Coder 2 · 90' }).click()
    await card.getByRole('button', { name: 'Go with this plan' }).click()
    await expect.poll(() => existsSync(FILE), { timeout: 40_000 }).toBe(true)
    await expect(chat.getByText('Approved plan · Coder 2’s, picked by you')).toBeVisible({ timeout: 20_000 })
    await expect(chat.getByText('Did the plan: pl1.py is written.')).toBeVisible({ timeout: 20_000 })
  } finally {
    await putBack()
  }
})
