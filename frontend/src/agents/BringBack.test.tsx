import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { ApiError } from '../api/client'
import type { Recipes } from '../api/types'
import { type RecipeActions, RecipesTab } from './RecipesTab'

afterEach(cleanup)

const list: Recipes = { recipes: [], ready_gone: ['Feature', 'Evolve'], broken: [], writer: { why: null } }
const actions = (bringBackRecipes: RecipeActions['bringBackRecipes']): RecipeActions => ({
  recipes: vi.fn(),
  saveRecipe: vi.fn(),
  deleteRecipe: vi.fn(),
  bringBackRecipes,
  draftRecipe: vi.fn(),
})
const draw = (bringBack: RecipeActions['bringBackRecipes']) => {
  render(
    <RecipesTab roles={[]} teams={[]} list={list} projectId={null} actions={actions(bringBack)} reload={vi.fn()} />,
  )
  return within(screen.getByLabelText('Recipes'))
}
const button = (pane: ReturnType<typeof draw>) =>
  pane.getByRole('button', { name: 'Bring back the ready recipes (Feature, Evolve)' })

test('the bring-back button waits for its answer: a second press sends nothing, and what came back is said once', async () => {
  let answer: (names: string[]) => void = () => {}
  const bringBack = vi.fn(() => new Promise<string[]>(done => (answer = done)))
  const pane = draw(bringBack)
  fireEvent.click(button(pane))
  expect(button(pane)).toBeDisabled()
  fireEvent.click(button(pane))
  expect(bringBack).toHaveBeenCalledTimes(1)
  answer(['Feature', 'Evolve'])
  await waitFor(() => expect(pane.getByRole('status')).toHaveTextContent('Brought back: Feature, Evolve.'))
  expect(button(pane)).toBeEnabled()
})

test('a bring-back that fails says why as an alert; one with nothing to bring says so', async () => {
  const pane = draw(vi.fn().mockRejectedValue(new ApiError(500, 'the server could not do it', null)))
  fireEvent.click(button(pane))
  await waitFor(() => expect(pane.getByRole('alert')).toHaveTextContent('the server could not do it'))
  expect(pane.queryByRole('status')).toBeNull()
  cleanup()
  const again = draw(vi.fn().mockResolvedValue([]))
  fireEvent.click(button(again))
  await waitFor(() => expect(again.getByRole('status')).toHaveTextContent('Every ready recipe is here already.'))
})
