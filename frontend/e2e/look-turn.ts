import { type APIRequestContext, expect, type Page } from './fixtures'
import { OWN, openFreshConversation, repoProject, setProject } from './helpers'

const RECIPE = 'Two tries, looked at first'
const MEASURE = 'measure_lk.py'

/**
 * The look before a pick (0.1.12), played by the fake model: a recipe of one step of two Coder candidates at Full auto,
 * scored by a measure command (lk.py's lines), After a change at Check it. The Coders write lk.py of 90 and 95 lines -
 * past the end check's 80 - so KOLONİ's Reviewer looks at Coder 2's, the provisional first, in its own copy; it says MERGE
 * and the pick goes on with no card. Returns once the turn said "Looked.", with what puts the recipe back. (0.2.0: the
 * team's lead runs the step on its git branch - the project a git repository of its own, so the candidates have copies.)
 */
export async function lookedTurn(page: Page, request: APIRequestContext): Promise<() => Promise<void>> {
  const root = repoProject('look', { [MEASURE]: "print(len(open('lk.py').read().splitlines()))\n" })
  const id = await openFreshConversation(page, { leadWrites: false, root })
  await setProject(
    page,
    {
      spawn_approval: 'never',
      measure_command: `python ${MEASURE}`,
      check_command: 'python check.py',
      after_change: 'check',
    },
    root,
  )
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
