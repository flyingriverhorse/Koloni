import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, onTestFinished, test, vi } from 'vitest'
import type { Recipe, RecipeGraph, Recipes, Role } from '../api/types'
import { CELL_GAP, combShape, combSize, plateWords } from './combGeometry'
import {
  attach,
  boardBounds,
  boardPlaces,
  combId,
  drawnLoops,
  joined,
  moveAttached,
  place,
  STEP_H,
  STEP_W,
  START,
  takesDrop,
} from './recipeGraph'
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

type Step = RecipeGraph['steps'][number]
const roles = ['Coder', 'Reviewer'].map(name => ({ id: name, name }) as Role)
const step = (id: string, name: string, more: Partial<Step> = {}): Step => ({
  id,
  name,
  who: { role: 'Coder' },
  done_when: 'done',
  if_fails: 'ask',
  ask_me: false,
  group: null,
  ...more,
})
const one = (who: Step['who'], loops: RecipeGraph['loops'] = []): RecipeGraph => ({
  version: 1,
  steps: [step('try', 'Try it', { who })],
  groups: [],
  ends: [{ id: 'end', then: 'in' }],
  arrows: [
    { from: 'start', to: 'try' },
    { from: 'try', to: 'end' },
  ],
  loops,
})
// The three old graphs of `tests/test_candidates_contract.py`: the ready Evolve, one round with a hidden target, models picked.
const EVOLVE = one({ candidates: 'Coder', most: 3, target: 80 } as Step['who'], [{ from: 'try', to: 'try', rounds: 3 }])
const ONE_ROUND = one({ candidates: 'Coder', most: 2, target: 60, models: 'same' })
const KEPT = one({ candidates: 'Coder', most: 2, target: 70, models: [{ provider_id: 'local', model_id: null }] }, [
  { from: 'try', to: 'try', rounds: 2 },
])
// Two steps side by side after the start, and a group of two after the first.
const ROW: RecipeGraph = {
  version: 1,
  steps: [
    step('a', 'Build it'),
    step('b', 'Tune it'),
    step('g1', 'First at once', { group: 'g' }),
    step('g2', 'Second at once', { group: 'g' }),
  ],
  groups: [{ id: 'g', name: 'All at once, wait for all', wait: 'all' }],
  ends: [],
  arrows: [
    { from: 'start', to: 'a' },
    { from: 'start', to: 'b' },
    { from: 'a', to: 'g' },
  ],
  loops: [],
}
const recipe = (name: string, graph: RecipeGraph, ready = false): Recipe => ({
  id: name,
  name,
  ready,
  project_id: null,
  file: null,
  graph,
})
function actions(): RecipeActions {
  return {
    recipes: vi.fn(),
    saveRecipe: vi.fn(async (_recipe, body) => ({ id: 'mine', ready: false, project_id: null, file: null, ...body })),
    deleteRecipe: vi.fn(),
    bringBackRecipes: vi.fn().mockResolvedValue([]),
    draftRecipe: vi.fn(),
  }
}
const draw = (shown: Recipe[], given = actions(), who = roles) => {
  const list: Recipes = { recipes: shown, ready_gone: [], broken: [], writer: { why: null } }
  render(<RecipesTab roles={who} teams={[]} list={list} projectId={null} actions={given} reload={vi.fn()} />)
  return given
}
const comb = (name: RegExp) => screen.getByRole('button', { name })
const attached = () => screen.getByRole('complementary', { name: /^(Candidates|Evolve) on / })

test('combSize goes by how many and rounds: the widest at 5 one-round, the tallest at 6 rounds, every row drawn', () => {
  const all = [2, 3, 4, 5].flatMap(most =>
    [1, 2, 3, 4, 5, 6].map(rounds => ({ most, rounds, ...combSize(most, rounds) })),
  )
  const widest = all.reduce((was, now) => (now.w > was.w ? now : was))
  const tallest = all.reduce((was, now) => (now.h > was.h ? now : was))
  expect([widest.most, widest.rounds, tallest.rounds]).toEqual([5, 1, 6])
  // (A comb over and under its step stays inside the 28 px between rows, one row's comb with the next one's too.)
  expect(tallest.h - STEP_H).toBeLessThan(28)
  expect(2 * ((tallest.h - STEP_H) / 2)).toBeLessThan(28)
  // Under a row of plain steps: one-round combs are no taller than a plate, so a row of steps keeps its height.
  expect(combSize(5, 1).h).toBeLessThanOrEqual(STEP_H)
  for (const { most, rounds } of all) {
    const shape = combShape(most, rounds)
    expect(shape.cells).toHaveLength(most * rounds)
    const { w, h } = combSize(most, rounds)
    // Every cell inside the box, none on another; the stem ends on the box's right edge, where the step begins.
    for (const cell of shape.cells) {
      expect(cell.cx - cell.r).toBeGreaterThanOrEqual(0)
      expect(cell.cx + cell.r).toBeLessThanOrEqual(w)
      expect(cell.cy - cell.r).toBeGreaterThanOrEqual(0)
      expect(cell.cy + cell.r).toBeLessThanOrEqual(h)
    }
    const [first, second] = shape.cells
    if (second) expect(second.cx - first.cx).toBeGreaterThanOrEqual(Math.sqrt(3) * first.r + CELL_GAP - 0.01)
    expect(shape.stem.x2).toBe(w)
  }
})

test('plateWords say the counts: candidates, rounds in all, target; a problem says no role for it', () => {
  const candidates = { kind: 'candidates' as const, most: 3, rounds: 1, target: 60 }
  const evolve = { kind: 'evolve' as const, most: 3, rounds: 4, target: 80 }
  expect(plateWords(candidates)).toEqual(['Candidates', '3 candidates', 'best one goes on'])
  expect(plateWords(evolve)).toEqual(['Evolve', '3 candidates a round', 'up to 4 rounds · target 80'])
  expect(plateWords({ ...evolve, target: null })).toEqual(['Evolve', '3 candidates a round', 'up to 4 rounds'])
  expect(plateWords(evolve, true)).toEqual(['Evolve', '3 candidates a round', 'no role for it'])
})

test('the three old graphs open with their comb beside the step, named by its words; a step whose role is gone says so', () => {
  draw([recipe('Rounds', EVOLVE), recipe('One round', ONE_ROUND), recipe('Kept', KEPT)])
  expect(comb(/^Evolve on Try it: 3 candidates a round, up to 4 rounds, target 80$/)).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: /^One round/ }))
  expect(comb(/^Candidates on Try it: 2 candidates, best one goes on$/)).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: /^Kept/ }))
  expect(comb(/^Evolve on Try it: 2 candidates a round, up to 3 rounds, target 70$/)).toBeInTheDocument()
  cleanup()
  draw([recipe('Rounds', EVOLVE)], actions(), [roles[1]])
  const lost = comb(/^Evolve on Try it: 3 candidates a round, no role for it$/)
  expect(lost.closest('.recipe-comb')).toHaveClass('recipe-comb-warned')
})

test('the comb is reached by Tab and opened by Enter or a click; ✕ and Delete take it off, the step plain again', async () => {
  const user = userEvent.setup()
  const given = draw([recipe('Rounds', EVOLVE), recipe('One round', ONE_ROUND)])
  const evolve = comb(/^Evolve on Try it/)
  // From the part before its step, one Tab reaches the comb, the next its step.
  screen.getByRole('button', { name: /^Your message/ }).focus()
  await user.tab()
  expect(document.activeElement).toBe(evolve)
  await user.tab()
  expect(document.activeElement).toBe(screen.getByRole('button', { name: /^Try it/ }))
  evolve.focus()
  await user.keyboard('{Enter}')
  expect(attached()).toHaveAccessibleName('Evolve on Try it')
  expect(evolve).toHaveAttribute('aria-pressed', 'true')
  fireEvent.click(
    within(evolve.closest('.recipe-comb') as HTMLElement).getByRole('button', { name: 'Take Evolve off Try it' }),
  )
  expect(screen.queryByRole('button', { name: /^Evolve on Try it/ })).toBeNull()
  expect(screen.getByRole('complementary', { name: 'Recipe part Try it' })).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Save recipe' }))
  await vi.waitFor(() => expect(given.saveRecipe).toHaveBeenCalled())
  const [, body] = (given.saveRecipe as ReturnType<typeof vi.fn>).mock.calls[0]
  expect([body.graph.steps[0].who, body.graph.loops]).toEqual([{ role: 'Coder' }, []])
  fireEvent.click(screen.getByRole('button', { name: /^One round/ }))
  fireEvent.click(comb(/^Candidates on Try it/))
  expect(attached()).toHaveAccessibleName('Candidates on Try it')
  fireEvent.keyDown(comb(/^Candidates on Try it/), { key: 'Delete' })
  expect(screen.queryByRole('button', { name: /^Candidates on Try it/ })).toBeNull()
})

test('a ready recipe’s comb opens its panel; no ✕, and Delete takes nothing off', () => {
  draw([recipe('Rounds', EVOLVE, true)])
  fireEvent.click(comb(/^Evolve on Try it/))
  expect(attached()).toHaveAccessibleName('Evolve on Try it')
  expect(screen.queryByRole('button', { name: /^Take Evolve off/ })).toBeNull()
  fireEvent.keyDown(comb(/^Evolve on Try it/), { key: 'Delete' })
  expect(comb(/^Evolve on Try it/)).toBeInTheDocument()
})

test('the layout gives the comb its room: a step keeps its column, its comb hanging left and kept in view; beside another part in a row; inside a group; a dragged step takes it along', () => {
  const plain = boardPlaces(ROW)
  const tried = attach(ROW, 'b', 'candidates', 4)
  const five = {
    ...tried,
    steps: tried.steps.map(one => (one.id === 'b' ? { ...one, who: { ...one.who, most: 5 } } : one)),
  } as RecipeGraph
  const places = boardPlaces(five)
  const [a, b, c] = [places.a, places.b, places[combId('b')]]
  const { w, h } = combSize(5, 1)
  // Touching its step's left edge, centred on its middle; the row is wider by it and its step's neighbour clear of it.
  expect([c.x + c.w, c.w, c.y + c.h / 2]).toEqual([b.x, w, b.y + STEP_H / 2])
  expect(c.h).toBe(h)
  expect(b.x - a.x).toBe(plain.b.x - plain.a.x + w)
  expect(c.x).toBeGreaterThanOrEqual(a.x + STEP_W + 34)
  // In a group: its branch as wide as its comb and step, the group wider by the comb, the comb inside it.
  const grouped = attach(ROW, 'g1', 'candidates', 4)
  const inGroup = boardPlaces(grouped)
  const comb1 = inGroup[combId('g1')]
  expect(inGroup.g.w).toBe(plain.g.w + combSize(2, 1).w)
  expect([comb1.x, comb1.x + comb1.w]).toEqual([12, inGroup.g1.x])
  expect(inGroup.g2.x).toBeGreaterThanOrEqual(inGroup.g1.x + STEP_W + 34)
  // At the board's left edge: the leftmost thing drawn is the comb of the step furthest left.
  // The row's first step keeps its place: its comb hangs out to its left, and the board keeps it in view.
  const lone = attach(ROW, 'a', 'candidates', 4)
  const left = boardPlaces(lone)
  expect([left.a.x, left.b.x, left[START].x]).toEqual([plain.a.x, plain.b.x, plain[START].x])
  expect(left[combId('a')].x + left[combId('a')].w).toBe(left.a.x)
  expect(boardBounds(lone, left).left).toBe(left[combId('a')].x)
  expect(boardBounds(lone, left).ids).toContain(combId('a'))
  const alone = { ...ROW, steps: ROW.steps.slice(0, 1), arrows: ROW.arrows.slice(0, 1), groups: [] }
  const under = boardPlaces(attach(alone, 'a', 'evolve', 4))
  expect(under.a.x + STEP_W / 2).toBe(under[START].x + under[START].w / 2)
  const dragged = boardPlaces(place(five, 'b', { x: 600, y: 300 }))
  expect(dragged[combId('b')]).toEqual({ x: 600 - w, y: 300 + STEP_H / 2 - h / 2, w, h })
  expect(boardPlaces(ROW)[combId('a')]).toBeUndefined()
  expect(Object.keys(places).filter(id => id.startsWith('comb:'))).toEqual([combId('b')])
  expect(places[START]).toBeDefined()
})

test('an Evolve’s loop to itself is drawn as its comb: no loop edge; a loop between two parts still is', async () => {
  // React Flow draws an arrow once its parts have a size: jsdom gives none.
  vi.spyOn(HTMLElement.prototype, 'offsetWidth', 'get').mockReturnValue(100)
  vi.spyOn(HTMLElement.prototype, 'offsetHeight', 'get').mockReturnValue(50)
  onTestFinished(() => {
    vi.restoreAllMocks()
  })
  const both: RecipeGraph = {
    ...attach({ ...ROW, steps: ROW.steps.slice(0, 2), groups: [], arrows: ROW.arrows.slice(0, 1) }, 'a', 'evolve', 4),
  }
  const looped = {
    ...both,
    steps: [...both.steps, step('r', 'Review')],
    arrows: [...both.arrows, { from: 'a', to: 'r' }],
    loops: [...both.loops, { from: 'r', to: 'a', rounds: 2 }],
  }
  draw([recipe('Looped', looped)])
  await vi.waitFor(() => expect(document.querySelectorAll('.react-flow__edge.recipe-loop')).toHaveLength(1))
  expect(document.querySelector('.recipe-loop-label')).toHaveTextContent('back, at most 2 rounds')
})

test('a comb’s knob dropped on another step moves it there; on a step that cannot take it, or nothing, no change; a ready recipe’s knob is inert', () => {
  const tried = attach(ROW, 'a', 'evolve', 4)
  const moved = joined(tried, combId('a'), 'b', 'attach-out')
  expect(moved).toStrictEqual(moveAttached(tried, 'a', 'b'))
  expect(moved.loops).toStrictEqual([{ from: 'b', to: 'b', rounds: 3 }])
  expect([takesDrop(tried, combId('a'), 'b'), takesDrop(tried, combId('a'), 'a')]).toEqual([true, false])
  // An Evolve into a group, onto the group itself or onto no step: refused, as moved by the panel's On step.
  for (const to of ['g1', 'g', 'end', 'nothing']) {
    expect(takesDrop(tried, combId('a'), to)).toBe(false)
    expect(joined(tried, combId('a'), to, 'attach-out')).toBe(tried)
  }
  expect(joined(tried, 'a', 'b', 'attach-out')).toBe(tried)
  // An arrow or a loop let go on a comb is no arrow and no loop: a comb is no part of the way.
  const both = attach(tried, 'b', 'candidates', 4)
  expect(joined(both, 'start', combId('b'), 'out')).toBe(both)
  expect(joined(both, 'b', combId('a'), 'loop-out')).toBe(both)
  draw([recipe('Rounds', EVOLVE), recipe('Ready', EVOLVE, true)])
  const knob = () => document.querySelector('.recipe-knob') as HTMLElement
  expect(knob()).toHaveClass('connectable')
  expect(knob()).toHaveAttribute('title', 'Drag to another step')
  expect(document.querySelector('[data-handleid="attach-in"][data-nodeid="try"]')).not.toBeNull()
  fireEvent.click(screen.getByRole('button', { name: /^Ready/ }))
  expect(knob()).not.toHaveClass('connectable')
  expect(knob()).not.toHaveAttribute('title')
})

test('a group’s step dragged left keeps its comb’s room in the group, stored so', () => {
  const tried = attach(ROW, 'g1', 'candidates', 4)
  const { w } = combSize(2, 1)
  const dragged = place(tried, 'g1', { x: 0, y: 72 })
  expect(dragged.steps.find(one => one.id === 'g1')?.pos).toEqual({ x: 12 + w, y: 72 })
  // (A position stored before, as a file may hold it: laid out with the same room.)
  const raw = { ...tried, steps: tried.steps.map(one => (one.id === 'g1' ? { ...one, pos: { x: 0, y: 72 } } : one)) }
  const places = boardPlaces(raw)
  expect([places[combId('g1')].x, places.g1.x]).toEqual([12, 12 + w])
  // A plain group step moves where it is dragged, as before.
  expect(place(ROW, 'g1', { x: 0, y: 72 }).steps.find(one => one.id === 'g1')?.pos).toEqual({ x: 0, y: 72 })
})

test('an Evolve’s own loop is its comb; a plain step’s stored loop to itself is drawn, to be seen and taken off', async () => {
  vi.spyOn(HTMLElement.prototype, 'offsetWidth', 'get').mockReturnValue(100)
  vi.spyOn(HTMLElement.prototype, 'offsetHeight', 'get').mockReturnValue(50)
  onTestFinished(() => {
    vi.restoreAllMocks()
  })
  const plain = one({ role: 'Coder' }, [{ from: 'try', to: 'try', rounds: 2 }])
  expect(drawnLoops(plain)).toEqual(plain.loops)
  expect(drawnLoops(EVOLVE)).toEqual([])
  expect(boardBounds(plain, boardPlaces(plain)).right).toBeGreaterThan(boardBounds(EVOLVE, boardPlaces(EVOLVE)).right)
  draw([recipe('Plain', plain)])
  await vi.waitFor(() => expect(document.querySelectorAll('.react-flow__edge.recipe-loop')).toHaveLength(1))
})

test('the board fits the drawing again as a comb grows: its size is in what the view is set by', () => {
  const two = attach(ROW, 'a', 'candidates', 4)
  const five = {
    ...two,
    steps: two.steps.map(one => (one.id === 'a' ? { ...one, who: { ...one.who, most: 5 } } : one)),
  } as RecipeGraph
  const key = (graph: RecipeGraph) => boardBounds(graph, boardPlaces(graph)).key
  expect(key(two)).not.toBe(key(five))
  expect(key(two)).toContain(`${combId('a')}:${combSize(2, 1).w}x${combSize(2, 1).h}`)
})
