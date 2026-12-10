import { rmSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { type APIRequestContext, expect, type Page } from './fixtures'
import { OWN, openFreshConversation, setProject } from './helpers'
import { PROJECT_DIR } from './paths.mjs'

const RECIPE = 'Two tries, looked at first'
const MEASURE = 'measure_lk.py'

/**
 * The look before a pick (0.1.12), played by the fake model: a recipe of one step of two Coder candidates at Full auto,
 * scored by a measure command (lk.py's lines), KOLONİ's checks at its end. The Coders write lk.py of 90 and 95 lines -
 * past the end check's 80 - so KOLONİ's Reviewer looks at Coder 2's, the provisional first, in its own copy; it says MERGE
 * and the pick goes on with no card. Returns once the turn said "Looked.", with what puts the recipe and the project back.
 */
export async function lookedTurn(page: Page, request: APIRequestContext): Promise<() => Promise<void>> {
  const id = await openFreshConversation(page, { leadWrites: false })
  writeFileSync(path.join(PROJECT_DIR, MEASURE), "print(len(open('lk.py').read().splitlines()))\n")
  await setProject(page, {
    spawn_approval: 'never',
    measure_command: `python ${MEASURE}`,
    check_command: 'python check.py',
    after_change: 'check',
  })
  const graph = {
    version: 1,
    steps: [{ id: 'try', name: 'Try it', who: { candidates: 'Coder', most: 2 } }],
    ends: [{ id: 'end', then: 'in' }],
    arrows: [
      { from: 'start', to: 'try' },
      { from: 'try', to: 'end' },
    ],
  }
  expect((await request.post('/api/recipes', { headers: OWN, data: { name: RECIPE, graph } })).ok()).toBe(true)
  const recipes = (await (await request.get('/api/recipes')).json()).recipes as { id: string; name: string }[]
  const recipe = recipes.find(r => r.name === RECIPE)!
  const web = ((await (await request.get('/api/teams')).json()) as { id: string; name: string }[]).find(
    t => t.name === 'Web app',
  )
  const set = await request.patch(`/api/conversations/${id}`, {
    headers: OWN,
    data: { permission_mode: 'full_auto', teams_mode: 'manual', teams: [{ team_id: web!.id, recipe_id: recipe.id }] },
  })
  expect(set.ok()).toBe(true)
  const putBack = async () => {
    expect((await request.delete(`/api/recipes/${recipe.id}`, { headers: OWN })).ok()).toBe(true)
    await setProject(page, { measure_command: '', check_command: '', after_change: 'nothing' })
    for (const file of [MEASURE, 'lk.py']) rmSync(path.join(PROJECT_DIR, file), { force: true })
  }
  try {
    await page.getByLabel('Message', { exact: true }).fill('look it, lk1')
    await page.getByRole('button', { name: 'Send', exact: true }).click()
    await expect(page.getByRole('region', { name: 'Chat' }).getByText('Looked.').last()).toBeVisible({
      timeout: 90_000,
    })
  } catch (error) {
    await putBack()
    throw error
  }
  return putBack
}
