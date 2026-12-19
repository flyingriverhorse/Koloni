import { existsSync, rmSync } from 'node:fs'
import path from 'node:path'
import { expect, type Page, test } from './fixtures'
import { OWN, contrasts, openFreshConversation, settled, shot, setProject, putAppBack } from './helpers'
import { PROJECT_DIR } from './paths.mjs'

// (The app's settings outlive the spec - 0.1.11: what it changed is put back for the specs after it.)
test.afterAll(async ({ request }) => putAppBack(request))

// Slice 84b-2: a chat team runs its recipe. In Manual, Web app with a one-step recipe: its lead opens the step's Coder;
// on the canvas the team's frame and its step strip. (0.2.0: no Ready for you at its end - the e2e project is a folder
// inside the checkout's repository, where git holds no branch: the lead works in the project itself, so its work is there
// at the end.) Nothing leaves the machine: the fake model plays it.
const RECIPE = 'Build only 84b2'
const lowContrast = async (page: Page, selector: string) =>
  (await page.locator(selector).evaluate(contrasts)).filter(piece => piece.ratio < 4.5)

for (const theme of ['light', 'dark'] as const) {
  test(`a small recipe runs to its end: its frame on the canvas, its work in the project, no Ready for you (${theme})`, async ({
    page,
    request,
  }) => {
    test.setTimeout(60_000)
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    await page.setViewportSize({ width: 1440, height: 900 })
    const file = path.join(PROJECT_DIR, `recipe84-${theme}.txt`)
    rmSync(file, { force: true })
    const id = await openFreshConversation(page, { leadWrites: false })

    // One step, by the Coder, then "ask me, then in" (made once: the e2e's KOLONİ is shared by its specs).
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
    await setProject(page, { spawn_approval: 'never' })
    const set = await request.patch(`/api/conversations/${id}`, {
      headers: OWN,
      data: {
        permission_mode: 'full_auto',
        teams_mode: 'manual',
        teams: [{ team_id: web!.id, recipe_id: recipe!.id }],
      },
    })
    expect(set.ok()).toBe(true)

    await page.getByLabel('Message', { exact: true }).fill(`build it by the recipe, 84b2 ${theme}`)
    await page.getByRole('button', { name: 'Send', exact: true }).click()
    // The team's frame and its recipe's step strip; the work in the project at its end, nothing waiting on the canvas.
    const frame = page.locator('.team-frame')
    await expect(frame.getByRole('list', { name: `${RECIPE}: its steps` })).toContainText('Build it ✓', {
      timeout: 20_000,
    })
    await expect(frame).toContainText('Web app')
    await expect.poll(() => existsSync(file), { timeout: 20_000 }).toBe(true)
    await expect(page.locator('.ready-node')).toHaveCount(0)
    await settled(page)
    await shot(page, `84b2-recipe-end-${theme}`)
    expect(await lowContrast(page, '.team-head')).toEqual([])
    rmSync(file, { force: true })

    // B-107: the chat's teams changed after the turn do not redraw it - here, and loaded afresh.
    const none = await request.patch(`/api/conversations/${id}`, {
      headers: OWN,
      data: { teams_mode: 'none', teams: [] },
    })
    expect(none.ok()).toBe(true)
    for (const afresh of [false, true]) {
      if (afresh) await page.reload()
      await expect(page.getByRole('button', { name: /No teams/ })).toBeVisible()
      await expect(frame).toContainText('Web app')
      await expect(frame.getByRole('list', { name: `${RECIPE}: its steps` })).toContainText('Build it ✓')
    }
  })
}

// k-soru-2: a step marked Ask the Orchestrator asks no card of KOLONİ's - its lead asks the Orchestrator to approve
// the step's work. "askme": the Orchestrator approves it itself, and nothing waits for you; "askyou": it asks you with
// its own question first, and your answer reaches the lead. (T2: no Ready for you after it - the e2e project is a folder
// inside the checkout's repository, where git holds no branch: the lead works in the project itself.)
for (const how of ['askme', 'askyou'] as const) {
  test(`a step marked Ask the Orchestrator is its lead's question to the Orchestrator, and the recipe goes on (${how})`, async ({
    page,
    request,
  }) => {
    test.setTimeout(60_000)
    await page.setViewportSize({ width: 1440, height: 900 })
    const file = path.join(PROJECT_DIR, `recipe84-${how}.txt`)
    rmSync(file, { force: true })
    const id = await openFreshConversation(page, { leadWrites: false })
    const name = 'Ask the Orchestrator 84b2'
    const graph = {
      version: 1,
      steps: [{ id: 'build', name: 'Build it', who: { role: 'Coder' }, ask_me: true }],
      ends: [{ id: 'end', then: 'in' }],
      arrows: [
        { from: 'start', to: 'build' },
        { from: 'build', to: 'end' },
      ],
    }
    await request.post('/api/recipes', { headers: OWN, data: { name, graph } }) // (once: the specs share their KOLONİ)
    const recipe = ((await (await request.get('/api/recipes')).json()).recipes as { id: string; name: string }[]).find(
      r => r.name === name,
    )
    const web = ((await (await request.get('/api/teams')).json()) as { id: string; name: string }[]).find(
      t => t.name === 'Web app',
    )
    await setProject(page, { spawn_approval: 'never' })
    const set = await request.patch(`/api/conversations/${id}`, {
      headers: OWN,
      data: {
        permission_mode: 'full_auto',
        teams_mode: 'manual',
        teams: [{ team_id: web!.id, recipe_id: recipe!.id }],
      },
    })
    expect(set.ok()).toBe(true)

    await page.getByLabel('Message', { exact: true }).fill(`build it by the recipe, 84b2 ${how}`)
    await page.getByRole('button', { name: 'Send', exact: true }).click()
    const chat = page.getByRole('region', { name: 'Chat' })
    if (how === 'askyou') {
      // (The Orchestrator's own question is your card - the lead's is with the Orchestrator, never a card - answered
      // where what waits for you is: Ready for you, opened from the chat's at-work line.)
      await chat.locator('.at-work-line').click({ timeout: 20_000 })
      await chat.getByRole('button', { name: 'Open Ready for you', exact: true }).click()
      const questions = page
        .getByRole('complementary', { name: /^Ready for you · \d+$/ })
        .getByRole('region', { name: 'Needs your answer' })
      await expect(questions).toContainText('Orchestrator asks')
      await expect(questions).toContainText('Is the built file good to go?')
      await questions.getByRole('button', { name: 'Yes', exact: true }).click()
    }
    await expect(chat.getByText('The recipe went on.').last()).toBeVisible({ timeout: 20_000 })
    await expect.poll(() => existsSync(file), { timeout: 20_000 }).toBe(true)
    await expect(chat.getByRole('button', { name: 'Go on', exact: true })).toHaveCount(0)
    await expect(chat.getByText(/^Teams' work is ready/)).toHaveCount(0)
    rmSync(file, { force: true })
  })
}
