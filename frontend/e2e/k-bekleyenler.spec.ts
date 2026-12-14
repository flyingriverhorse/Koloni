import { mkdirSync, existsSync, rmSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { expect, test } from './fixtures'
import { OWN, contrasts, openFreshConversation, setProject, putAppBack } from './helpers'
import { PROJECT_DIR } from './paths.mjs'

// (The app's settings outlive the spec - 0.1.11: what it changed is put back for the specs after it.)
test.afterAll(async ({ request }) => putAppBack(request))

// K-bekleyenler, tek-ev §1: everything that waits for you is on Ready for you - the chat's line over it opens its
// panel (At work in this turn › Open Ready for you), the open chat's first - and answered from there: a question, a decision (a command). (T2: a recipe's work
// waits for no Take in there - on its lead's branch card, or here, in the project.) Nothing leaves the machine: the fake model plays it.
const RECIPE = 'Waits for you kb'
const SHOTS = path.join(os.tmpdir(), 'koloni-docs', 'bekleyen-shots')

for (const theme of ['light', 'dark'] as const) {
  test(`a question and a command are answered from Ready for you, and the recipe goes on (${theme})`, async ({
    page,
    request,
  }) => {
    test.setTimeout(60_000)
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await page.setViewportSize({ width: 1440, height: 900 })
    const file = path.join(PROJECT_DIR, `bekleyen-${theme}.txt`)
    rmSync(file, { force: true })
    const id = await openFreshConversation(page, { leadWrites: false })
    const graph = {
      version: 1,
      steps: [{ id: 'build', name: 'Build it', who: { role: 'Coder' } }],
      ends: [{ id: 'end', then: 'in' }],
      arrows: [
        { from: 'start', to: 'build' },
        { from: 'build', to: 'end' },
      ],
    }
    await request.post('/api/recipes', { headers: OWN, data: { name: RECIPE, graph } })
    const recipe = ((await (await request.get('/api/recipes')).json()).recipes as { id: string; name: string }[]).find(
      r => r.name === RECIPE,
    )
    const web = ((await (await request.get('/api/teams')).json()) as { id: string; name: string }[]).find(
      t => t.name === 'Web app',
    )
    // (Ask before changes: the command is asked about.)
    await setProject(page, { spawn_approval: 'never' })
    const set = await request.patch(`/api/conversations/${id}`, {
      headers: OWN,
      data: { permission_mode: 'ask', teams_mode: 'manual', teams: [{ team_id: web!.id, recipe_id: recipe!.id }] },
    })
    expect(set.ok()).toBe(true)

    await page.getByLabel('Message', { exact: true }).fill(`make it by the recipe, kb ${theme}`)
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

    // A question, said by whom, and answered here.
    // (A question and a yes or no are both under Needs your answer: sample A.)
    const questions = panel.getByRole('region', { name: 'Needs your answer' })
    await expect(questions).toContainText('Coder asks')
    await expect(questions).toContainText('Which name for it?')
    mkdirSync(SHOTS, { recursive: true })
    await panel.screenshot({ path: path.join(SHOTS, `question-${theme}.png`) })
    expect((await panel.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
    // The canvas's Ready for you says the same, in one line, and only points to the list (mockup Y, option 1).
    const node = page.locator('.ready-node')
    await expect(node).toContainText('1 question')
    await expect(node.locator('.tag')).toHaveText('1')
    await expect(node.getByRole('button', { name: 'Take in' })).toHaveCount(0)
    await questions.getByRole('button', { name: 'plain' }).click()

    // Then a decision: the command, run from here.
    const decisions = questions
    await expect(decisions).toContainText('python check.py', { timeout: 20_000 })
    await expect(questions).not.toContainText('Which name for it?')
    await panel.screenshot({ path: path.join(SHOTS, `decision-${theme}.png`) })
    await decisions.getByRole('button', { name: 'Run once' }).click()

    // T2: then no Ready for you for a recipe - here (a folder inside the checkout's repository: git holds no branch)
    // its lead works in the project itself, so its Coder's write is a change asked about at Ask, as any agent's
    // there; once let through, the work is in at its end and nothing waits. (The canvas's node for it: T2b.)
    let write = ''
    await expect
      .poll(
        async () => {
          const { file_changes } = await (await request.get(`/api/conversations/${id}`)).json()
          write = file_changes.find((one: { status: string }) => one.status === 'proposed')?.id ?? ''
          return write
        },
        { timeout: 20_000 },
      )
      .not.toBe('')
    expect((await request.post(`/api/file-changes/${write}/approve`, { headers: OWN })).ok()).toBe(true)
    await expect.poll(() => existsSync(file), { timeout: 20_000 }).toBe(true)
    await expect(panel.getByText('Nothing waits for you.')).toBeVisible({ timeout: 20_000 })
    await expect(panel.getByRole('heading', { name: 'This chat · 0' })).toBeVisible()
    await panel.screenshot({ path: path.join(SHOTS, `empty-${theme}.png`) })
    rmSync(file, { force: true })
  })
}
