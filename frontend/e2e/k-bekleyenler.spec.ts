import { mkdirSync, existsSync, rmSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { expect, test } from './fixtures'
import { OWN, contrasts, openFreshConversation, setProject, putAppBack } from './helpers'
import { PROJECT_DIR } from './paths.mjs'

// (The app's settings outlive the spec - 0.1.11: what it changed is put back for the specs after it.)
test.afterAll(async ({ request }) => putAppBack(request))

// K-bekleyenler, tek-ev §1: everything that waits for you is on Ready for you - the chat's line over it opens its
// panel (At work in this turn › Open Ready for you), the open chat's first - and answered from there: a question, a decision
// (a command). Nothing leaves the machine: the fake model plays it.
const SHOTS = path.join(os.tmpdir(), 'koloni-docs', 'bekleyen-shots')

for (const theme of ['light', 'dark'] as const) {
  test(`a question and a command are answered from Ready for you, and the work goes on (${theme})`, async ({
    page,
    request,
  }) => {
    test.setTimeout(60_000)
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await page.setViewportSize({ width: 1440, height: 900 })
    const file = path.join(PROJECT_DIR, `bekleyen-${theme}.txt`)
    rmSync(file, { force: true })
    const id = await openFreshConversation(page, { leadWrites: false })
    // (Its command names a secret file: asked about at Full auto - fake-model.mjs CARDED.)
    await setProject(page, { spawn_approval: 'never' })
    const set = await request.patch(`/api/conversations/${id}`, {
      headers: OWN,
      data: { permission_mode: 'full_auto' },
    })
    expect(set.ok()).toBe(true)

    await page.getByLabel('Message', { exact: true }).fill(`make it, kb ${theme}`)
    await page.getByRole('button', { name: 'Send', exact: true }).click()
    const chat = page.getByRole('region', { name: 'Chat' })
    // (Other chats of the run may wait too: the panel's This chat is this one's.)
    const panel = page.getByRole('complementary', { name: /^Ready for you · \d+$/ })
    // (the rail counts what waits anywhere; the chat's own line says its one, and opens the list)
    await expect(page.getByRole('navigation', { name: 'Main' }).locator('.rail-badge')).toHaveText(/^\d+$/, {
      timeout: 20_000,
    })
    const atWork = chat.locator('.at-work-line')
    await expect(atWork).toContainText('1 waits for you', { timeout: 20_000 })
    await atWork.click()
    // (exact: the at-work line's own - under the box, "N more wait elsewhere" opens it too where other chats wait)
    await chat.getByRole('button', { name: 'Open Ready for you', exact: true }).click()
    await expect(panel).toBeFocused()
    await expect(panel.getByRole('heading', { name: 'This chat · 1' })).toBeVisible()

    // A question, said by whom, and answered here. (k-soru, 0.2.1: the Coder's question went to the Orchestrator,
    // which asks you itself - a sub-agent's question is never a card of its own.)
    // (A question and a yes or no are both under Needs your answer: sample A.)
    const questions = panel.getByRole('region', { name: 'Needs your answer' })
    await expect(questions).toContainText('Orchestrator asks')
    await expect(questions).toContainText('Which name for it?')
    mkdirSync(SHOTS, { recursive: true })
    await panel.screenshot({ path: path.join(SHOTS, `question-${theme}.png`) })
    expect((await panel.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
    // (0.2.0: the canvas has no node of Ready for you - the list is the one place.)
    await expect(page.locator('.ready-node')).toHaveCount(0)
    await questions.getByRole('button', { name: 'plain' }).click()

    // Then a decision: the command, run from here.
    const decisions = questions
    await expect(decisions).toContainText('python check.py', { timeout: 20_000 })
    await expect(questions).not.toContainText('Which name for it?')
    await panel.screenshot({ path: path.join(SHOTS, `decision-${theme}.png`) })
    await decisions.getByRole('button', { name: 'Run once' }).click()

    // Then nothing waits: here (a folder inside the checkout's repository: git holds no branch) the Coder works in the
    // project itself, so its write is written at once at Full auto; the work is in at its end.
    await expect.poll(() => existsSync(file), { timeout: 20_000 }).toBe(true)
    await expect(panel.getByText('Nothing waits for you.')).toBeVisible({ timeout: 20_000 })
    await expect(panel.getByRole('heading', { name: 'This chat · 0' })).toBeVisible()
    await panel.screenshot({ path: path.join(SHOTS, `empty-${theme}.png`) })
    rmSync(file, { force: true })
  })
}
