// Candidates from the chat: "/candidates 2 try it, c1e" is sent as typed, the wish with it (no dialog). The Orchestrator,
// offered `ways` in this turn alone, opens two Coders with it; each works in a copy of its own; with no measure command the
// pick card asks at Auto-edit; Coder 2's work is picked and taken in - c1e.py in the project. More's Evolve puts /evolve in
// the box. Reads at 4.5 in both themes.
import { existsSync, rmSync } from 'node:fs'
import path from 'node:path'
import { expect, test } from './fixtures'
import { OWN, contrasts, messageBox, more, openFreshConversation, shot } from './helpers'
import { PROJECT_DIR } from './paths.mjs'

test.use({ viewport: { width: 1440, height: 900 } })

const FILE = path.join(PROJECT_DIR, 'c1e.py')

test.afterAll(() => rmSync(FILE, { force: true }))

for (const theme of ['light', 'dark'] as const)
  test(`in the ${theme} theme: /candidates 2 opens two Coders, the pick card, Take in; More's Evolve fills the box`, async ({
    page,
  }) => {
    test.setTimeout(90_000)
    rmSync(FILE, { force: true })
    await page.addInitScript(chosen => localStorage.setItem('koloni-theme', chosen), theme)
    const cid = await openFreshConversation(page, { leadWrites: false })
    const patched = await page.request.patch(`/api/conversations/${cid}`, {
      data: { permission_mode: 'auto_edit' },
      headers: OWN,
    })
    expect(patched.ok()).toBe(true)
    const chat = page.getByRole('region', { name: 'Chat' })

    // The `/` menu offers it, with Settings' number; the message goes as typed, the wish with it.
    await messageBox(page).fill('/cand')
    await expect(chat.getByRole('option', { name: /^\/candidates/ })).toContainText(
      'at most 3 - Settings › Limits and money',
    )
    const sent = page.waitForRequest(r => r.method() === 'POST' && r.url().endsWith(`/conversations/${cid}/messages`))
    await messageBox(page).fill('/candidates 2 try it, c1e')
    await messageBox(page).press('Enter')
    const body = (await sent).postDataJSON()
    expect(body.content).toBe('/candidates 2 try it, c1e')
    expect(body.candidates).toEqual({ kind: 'candidates', most: 2 })

    // Two Coders, framed as the turn's Candidates on the canvas; the pick card, as for a recipe's step.
    const card = chat.locator('.cmd-approval').filter({ hasText: 'Which candidate' })
    await expect(card).toBeVisible({ timeout: 40_000 })
    await expect(card).toContainText('Candidates: Try it 2 ways')
    // The line over the box and the canvas's frame say what runs.
    await expect(chat.locator('.composer-status')).toContainText('Candidates · 2 × Coder')
    await expect(page.locator('.react-flow__node-team').filter({ hasText: 'Candidates' })).toHaveCount(1)
    await expect(page.locator('.react-flow__node-agent').filter({ hasText: /^Coder 2/ })).toHaveCount(1)
    expect(existsSync(FILE)).toBe(false)
    expect((await card.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
    if (process.env.KOLONI_SHOTS) await shot(card, `54-candidates-pick-${theme}`)
    await card.getByRole('button', { name: /^Coder 2/ }).click()

    // Teams' work is ready: Take in - or Ask for changes, which opens the candidates again.
    const ready = chat.locator('.cmd-approval').filter({ hasText: "Teams' work is ready" })
    await expect(ready).toBeVisible({ timeout: 40_000 })
    await expect(ready.getByRole('button', { name: 'Ask for changes' })).toBeVisible()
    expect((await ready.evaluate(contrasts)).filter(piece => piece.ratio < 4.5)).toEqual([])
    if (process.env.KOLONI_SHOTS) await shot(ready, `54-candidates-ready-${theme}`)
    await ready.getByRole('button', { name: 'Take in' }).click()
    await expect.poll(() => existsSync(FILE), { timeout: 20_000 }).toBe(true)
    await expect(chat.getByText('Tried it two ways.')).toBeVisible({ timeout: 20_000 })

    // More: Candidates and Evolve where Compare… was; Evolve puts its command in the box.
    await more(page)
    await expect(chat.getByRole('button', { name: 'Compare…' })).toHaveCount(0)
    await chat.getByRole('button', { name: 'Evolve', exact: true }).click()
    await expect(messageBox(page)).toHaveValue('/evolve ')
    await messageBox(page).fill('')
  })

test('in a chat run by its leads: /candidates 2 goes to the Coder’s team’s lead, whose pick card it is; Take in', async ({
  page,
}) => {
  test.setTimeout(90_000)
  rmSync(FILE, { force: true })
  const cid = await openFreshConversation(page, { leadWrites: false })
  const teams: { id: string; name: string; lead_on: boolean }[] = await (await page.request.get('/api/teams')).json()
  const two = teams.filter(team => team.name === 'Web app' || team.name === 'Docs')
  expect(two).toHaveLength(2)
  try {
    for (const team of two)
      expect((await page.request.patch(`/api/teams/${team.id}`, { data: { lead_on: true }, headers: OWN })).ok()).toBe(
        true,
      )
    const patched = await page.request.patch(`/api/conversations/${cid}`, {
      data: { permission_mode: 'auto_edit', teams_mode: 'manual', teams: two.map(team => ({ team_id: team.id })) },
      headers: OWN,
    })
    expect(patched.ok()).toBe(true)
    const chat = page.getByRole('region', { name: 'Chat' })
    // (Not off: a chat run by its leads takes them.)
    await messageBox(page).fill('/candidates 2 try it, c1e')
    await messageBox(page).press('Enter')

    const card = chat.locator('.cmd-approval').filter({ hasText: 'Which candidate' })
    await expect(card).toBeVisible({ timeout: 40_000 })
    await expect(card).toContainText('Web app: Try it 2 ways')
    await expect(chat.locator('.composer-status')).toContainText('Candidates · Web app · 2 × Coder')
    await card.getByRole('button', { name: /^Coder 2/ }).click()
    const ready = chat.locator('.cmd-approval').filter({ hasText: "Teams' work is ready" })
    await expect(ready).toBeVisible({ timeout: 40_000 })
    await ready.getByRole('button', { name: 'Take in' }).click()
    await expect.poll(() => existsSync(FILE), { timeout: 20_000 }).toBe(true)
  } finally {
    for (const team of two)
      await page.request.patch(`/api/teams/${team.id}`, { data: { lead_on: team.lead_on }, headers: OWN })
  }
})
