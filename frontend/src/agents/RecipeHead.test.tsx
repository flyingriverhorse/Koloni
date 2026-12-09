import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { Recipe, Recipes, Team } from '../api/types'
import { RecipeHead } from './RecipeHead'
import { type RecipeActions, RecipesTab } from './RecipesTab'

beforeEach(() => {
  // React Flow watches its pane and its nodes; jsdom has nothing to watch with.
  vi.stubGlobal(
    'ResizeObserver',
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  )
})
afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

const graph: Recipe['graph'] = {
  version: 1,
  steps: [
    {
      id: 'build',
      name: 'Build it',
      who: { role: 'Coder' },
      done_when: 'done',
      if_fails: 'ask',
      ask_me: false,
      group: null,
    },
  ],
  groups: [],
  ends: [{ id: 'end', then: 'in' }],
  arrows: [
    { from: 'start', to: 'build' },
    { from: 'build', to: 'end' },
  ],
  loops: [],
}
const recipe = (id: string, name: string, more: Partial<Recipe> = {}): Recipe => ({
  id,
  name,
  ready: false,
  project_id: null,
  file: null,
  graph,
  ...more,
})
const FEATURE = recipe('feature', 'Feature', { ready: true })
const MINE = recipe('mine', 'Mine')
const team = (id: string, name: string, recipeId: string | null) =>
  ({ id, name, stages: [], default_recipe_id: recipeId }) as unknown as Team
const TEAMS = [team('web', 'Web app', 'feature'), team('docs', 'Docs', 'docs'), team('art', 'Art', 'feature')]

const head = (from: Recipe | null, onDelete = vi.fn()) => {
  render(
    <RecipeHead
      name={from?.name ?? 'New recipe'}
      from={from}
      teams={TEAMS}
      projectId={null}
      inFolder={false}
      onInFolder={vi.fn()}
      onName={vi.fn()}
      onDelete={onDelete}
      onCopy={vi.fn()}
      onSave={vi.fn()}
    />,
  )
  return onDelete
}

test('a ready recipe has a Delete button, asked again first: the teams that lose their default and how it comes back', () => {
  const onDelete = head(FEATURE)
  expect(screen.queryByRole('button', { name: 'Save recipe' })).toBeNull()
  expect(screen.getByLabelText('Recipe’s name')).toBeDisabled()
  fireEvent.click(screen.getByRole('button', { name: 'Delete' }))
  expect(
    screen.getByText(
      'Delete Feature? Web app and Art will have no default recipe. You can add it again from More ready recipes.',
    ),
  ).toBeVisible()
  fireEvent.click(screen.getByRole('button', { name: 'Cancel' }))
  expect(onDelete).not.toHaveBeenCalled()
  expect(screen.queryByText(/^Delete Feature\?/)).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Delete' }))
  fireEvent.click(screen.getByRole('button', { name: 'Delete recipe' }))
  expect(onDelete).toHaveBeenCalledWith(FEATURE)
})

test('the ask names what goes with it: nothing for a recipe no team runs by, the file for a folder’s; a new one has no Delete', () => {
  const asked = (from: Recipe) => {
    head(from)
    fireEvent.click(screen.getByRole('button', { name: 'Delete' }))
    const said = screen.getByText(/^Delete .*\?/).textContent
    cleanup()
    return said
  }
  expect(asked(MINE)).toBe('Delete Mine?')
  expect(asked({ ...MINE, id: 'docs', name: 'Docs' })).toBe('Delete Docs? Docs will have no default recipe.')
  // (A folder's file is no team's default, whatever its id.)
  expect(asked(recipe('feature', 'Fix', { project_id: 'p', file: 'fix' }))).toBe(
    'Delete Fix? Its file in .koloni/recipes goes too.',
  )
  head(null)
  expect(screen.queryByRole('button', { name: 'Delete' })).toBeNull()
  expect(screen.getByRole('button', { name: 'Save recipe' })).toBeEnabled()
})

function actions(more: Partial<RecipeActions> = {}): RecipeActions {
  return {
    recipes: vi.fn(),
    saveRecipe: vi.fn(),
    deleteRecipe: vi.fn().mockResolvedValue(undefined),
    bringBackRecipes: vi.fn().mockResolvedValue({ added: ['Feature'], skipped: {} }),
    draftRecipe: vi.fn(),
    ...more,
  }
}
const listOf = (recipes: Recipe[], gone: Recipe[] = []): Recipes => ({
  recipes,
  ready_gone: gone,
  broken: [],
  writer: { why: null },
})
const tab = (list: Recipes, given = actions(), reload = vi.fn()) => {
  const shown = render(
    <RecipesTab roles={[]} teams={TEAMS} list={list} projectId={null} actions={given} reload={reload} />,
  )
  return { given, reload, shown }
}
const named = () => screen.getByLabelText('Recipe’s name')

test('deleting the first recipe opens the next one, never the deleted one; the last one leaves no board', async () => {
  const { given, reload } = tab(listOf([FEATURE, MINE]))
  expect(named()).toHaveValue('Feature')
  fireEvent.click(screen.getByRole('button', { name: 'Delete' }))
  fireEvent.click(screen.getByRole('button', { name: 'Delete recipe' }))
  await waitFor(() => expect(named()).toHaveValue('Mine'))
  expect(given.deleteRecipe).toHaveBeenCalledWith(FEATURE)
  expect(reload).toHaveBeenCalled()
  expect(screen.getByRole('status')).toHaveTextContent('Feature deleted.')
  cleanup()
  // (The list is read again only later: until then it still holds the one just deleted.)
  tab(listOf([MINE]))
  fireEvent.click(screen.getByRole('button', { name: 'Delete' }))
  fireEvent.click(screen.getByRole('button', { name: 'Delete recipe' }))
  await waitFor(() => expect(screen.queryByLabelText('Recipe’s name')).toBeNull())
  expect(screen.getByRole('button', { name: '+ Draw a new recipe' })).toBeVisible()
})

test('More ready recipes, under the list, shows only when one is missing, and adds through the store', async () => {
  tab(listOf([MINE]))
  expect(screen.queryByText(/^More ready recipes/)).toBeNull()
  cleanup()
  const { given, reload } = tab(listOf([MINE], [{ ...FEATURE, id: '' }]))
  const list = screen.getByLabelText('Recipes')
  fireEvent.click(within(list).getByText('More ready recipes (1)'))
  fireEvent.click(within(list).getByRole('button', { name: 'Add Feature' }))
  await waitFor(() => expect(within(list).getByRole('status')).toHaveTextContent('Added: Feature.'))
  expect(given.bringBackRecipes).toHaveBeenCalledWith(['Feature'])
  expect(reload).toHaveBeenCalled()
})

test('Save recipe closes the question Delete asked; the question opens with Cancel in focus', () => {
  const onDelete = head(MINE)
  fireEvent.click(screen.getByRole('button', { name: 'Delete' }))
  expect(screen.getByRole('button', { name: 'Cancel' })).toHaveFocus()
  fireEvent.click(screen.getByRole('button', { name: 'Save recipe' }))
  expect(screen.queryByText('Delete Mine?')).toBeNull()
  expect(screen.getByRole('button', { name: 'Delete' })).toBeVisible()
  expect(onDelete).not.toHaveBeenCalled()
})

test('the question names three teams that lose their default as “A, B and C”', () => {
  render(
    <RecipeHead
      name="Feature"
      from={FEATURE}
      teams={[...TEAMS, team('qa', 'Quality', 'feature')]}
      projectId={null}
      inFolder={false}
      onInFolder={vi.fn()}
      onName={vi.fn()}
      onDelete={vi.fn()}
      onCopy={vi.fn()}
      onSave={null}
    />,
  )
  fireEvent.click(screen.getByRole('button', { name: 'Delete' }))
  expect(screen.getByText(/^Delete Feature\?/)).toHaveTextContent(
    /^Delete Feature\? Web app, Art and Quality will have no default recipe\./,
  )
})

test('two deletes before the list is read again never open a recipe already deleted', async () => {
  const [a, b, c] = [recipe('a', 'Alpha'), recipe('b', 'Beta'), recipe('c', 'Gamma')]
  const { given } = tab(listOf([a, b, c]))
  fireEvent.click(screen.getByRole('button', { name: 'Delete' }))
  fireEvent.click(screen.getByRole('button', { name: 'Delete recipe' }))
  await waitFor(() => expect(named()).toHaveValue('Beta'))
  fireEvent.click(screen.getByRole('button', { name: 'Delete' }))
  fireEvent.click(screen.getByRole('button', { name: 'Delete recipe' }))
  await waitFor(() => expect(named()).toHaveValue('Gamma'))
  expect(given.deleteRecipe).toHaveBeenCalledTimes(2)
  expect(screen.getByRole('status')).toHaveTextContent('Beta deleted.')
})

test('a recipe deleted with a ready one next says both: what went and that the ready one is copied to change it', async () => {
  tab(listOf([MINE, FEATURE]))
  fireEvent.click(screen.getByRole('button', { name: 'Delete' }))
  fireEvent.click(screen.getByRole('button', { name: 'Delete recipe' }))
  await waitFor(() => expect(named()).toHaveValue('Feature'))
  expect(screen.getByRole('status')).toHaveTextContent(/^Mine deleted\. A ready recipe: copy it to change it\.$/)
})
