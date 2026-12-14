import { type APIRequestContext, expect, type Page } from './fixtures'
import { OWN, openFreshConversation, repoProject, setProject } from './helpers'

const RECIPE = 'Two tries, one goes on'

/**
 * The Judge on the canvas (0.1.12), played by the fake model: a recipe of one step of two Coder candidates, no measure
 * command, at Full auto; the fake model the Fast tier's first, so the Judge has a model to ask. (0.2.0: the team's lead runs
 * the step on its git branch - the project a git repository of its own, so the candidates have copies of it.)
 * The Coders write jt.py - Coder 2's the longer, which the stand-in Judge puts first in both orders: it goes on with no
 * card. Returns once the turn said "Judged.", with what puts the models, the recipe and the project back.
 */
export async function judgedTurn(page: Page, request: APIRequestContext): Promise<() => Promise<void>> {
  const root = repoProject('judge')
  const id = await openFreshConversation(page, { leadWrites: false, root })
  await setProject(page, { spawn_approval: 'never', measure_command: '' }, root)
  type Local = { id: string; models: { name: string }[] }
  const local: Local = (await (await request.get('/api/providers')).json()).find(
    (one: { name: string }) => one.name === 'Local',
  )
  const models = async (data: unknown[]) =>
    expect((await request.patch(`/api/providers/${local.id}`, { headers: OWN, data: { models: data } })).ok()).toBe(
      true,
    )
  await models([...local.models.filter(one => one.name !== 'fake-qwen'), { name: 'fake-qwen', tier: 'fast' }])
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
    await models(local.models)
    expect((await request.delete(`/api/recipes/${recipe.id}`, { headers: OWN })).ok()).toBe(true)
  }
  try {
    await page.getByLabel('Message', { exact: true }).fill('judge it, jt1')
    await page.getByRole('button', { name: 'Send', exact: true }).click()
    await expect(page.getByRole('region', { name: 'Chat' }).getByText('Judged.').last()).toBeVisible({
      timeout: 60_000,
    })
  } catch (error) {
    await putBack()
    throw error
  }
  return putBack
}

/**
 * The fake model the Fast tier's first, so the Judge has a model to ask (`judgedTurn` sets it so too); returns what puts
 * the Local provider's models back.
 */
export async function judgeOnFast(request: APIRequestContext): Promise<() => Promise<void>> {
  type Local = { id: string; models: { name: string }[] }
  const local: Local = (await (await request.get('/api/providers')).json()).find(
    (one: { name: string }) => one.name === 'Local',
  )
  const models = async (data: unknown[]) =>
    expect((await request.patch(`/api/providers/${local.id}`, { headers: OWN, data: { models: data } })).ok()).toBe(
      true,
    )
  await models([...local.models.filter(one => one.name !== 'fake-qwen'), { name: 'fake-qwen', tier: 'fast' }])
  return () => models(local.models)
}
