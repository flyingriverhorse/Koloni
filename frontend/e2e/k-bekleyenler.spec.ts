import { mkdirSync, existsSync, rmSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { expect, test } from './fixtures'
import { OWN, contrasts, openFreshConversation, putAppBack } from './helpers'
import { PROJECT_DIR } from './paths.mjs'

// (The app's settings outlive the spec - 0.1.11: what it changed is put back for the specs after it.)
test.afterAll(async ({ request }) => putAppBack(request))

// K-bekleyenler (0.2.3: the Work page): what waits for you is first on Work - the chat's line over it leads there (At
// work in this turn › Open Work) - and is answered from it; then the work goes on, and what it did stands under
// Finished. Nothing leaves the machine: the fake model plays it.
const SHOTS = path.join(os.tmpdir(), 'koloni-docs', 'bekleyen-shots')

for (const theme of ['light', 'dark'] as const) {
  test(`a question is answered from the Work page, and the work goes on: at work now, then finished (${theme})`, async ({
    page,
    request,
  }) => {
    test.setTimeout(60_000)
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await page.setViewportSize({ width: 1440, height: 900 })
    const file = path.join(PROJECT_DIR, `bekleyen-${theme}.txt`)
    rmSync(file, { force: true })
    const id = await openFreshConversation(page, { leadWrites: false })
    const set = await request.patch(`/api/conversations/${id}`, {
      headers: OWN,
      data: { permission_mode: 'full_auto' },
    })
    expect(set.ok()).toBe(true)

    await page.getByLabel('Message', { exact: true }).fill(`make it, kb ${theme}`)
    await page.getByRole('button', { name: 'Send', exact: true }).click()
    const chat = page.getByRole('region', { name: 'Chat' })
    const work = page.locator('.ready-page')
    // (the rail counts what waits anywhere; the chat's own line says its one, and opens the list)
    await expect(page.getByRole('navigation', { name: 'Main' }).locator('.rail-badge')).toHaveText(/^\d+$/, {
      timeout: 20_000,
    })
    const atWork = chat.locator('.at-work-line')
    await expect(atWork).toContainText('1 waits for you', { timeout: 20_000 })
    await atWork.click()
    // (exact: the at-work line's own - under the box, "N more wait elsewhere" opens it too where other chats wait)
    await chat.getByRole('button', { name: 'Open Work', exact: true }).click()
    await expect(work.getByRole('heading', { name: 'Work', exact: true })).toBeFocused()

    // A question, said by whom, and answered here. (k-soru, 0.2.1: the Coder's question went to the Orchestrator,
    // which asks you itself - a sub-agent's question is never a card of its own. Other chats of the run may wait too:
    // this chat's is the one that names it.)
    const waits = work.getByRole('region', { name: 'Waits for you' })
    const question = waits.getByRole('group', { name: new RegExp(`^Question: .*make it, kb ${theme}`) })
    await expect(question).toContainText('Orchestrator asks')
    await expect(question).toContainText('Which name for it?')
    mkdirSync(SHOTS, { recursive: true })
    await page.screenshot({ path: path.join(SHOTS, `question-${theme}.png`) })
    expect((await work.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
    await question.getByRole('button', { name: 'plain' }).click()

    // Then nothing of it waits - its command runs as it comes: here (a folder inside the checkout's repository: git
    // holds no branch) the Coder works in the project itself, so its write is written at once at Full auto. Its row
    // under Finished opens to its report and its files.
    await expect(question).toHaveCount(0, { timeout: 20_000 })
    await expect.poll(() => existsSync(file), { timeout: 20_000 }).toBe(true)
    // (The run has a Coder a theme: this chat's own.)
    const { agents } = await (await request.get(`/api/conversations/${id}`)).json()
    const done = work.locator(`#ready-${agents.find((one: { name: string }) => one.name === 'Coder').id}`)
    await expect(done).toContainText('in the project', { timeout: 20_000 })
    await done.getByRole('button', { name: /^Coder / }).click()
    await expect(done.getByRole('list', { name: 'Its files' })).toContainText(`bekleyen-${theme}.txt`)
    expect((await work.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
    await page.screenshot({ path: path.join(SHOTS, `finished-${theme}.png`) })
    rmSync(file, { force: true })
  })
}
