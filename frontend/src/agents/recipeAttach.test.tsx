import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { ApiError } from '../api/client'
import type { AppSettings, Provider, Recipe, RecipeGraph, Recipes, Role } from '../api/types'
import { useSettings } from '../state/settings'
import {
  attach,
  attachedOf,
  attachWhy,
  changeAttached,
  detach,
  loopBack,
  loopTargets,
  moveAttached,
  START,
  summary,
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
  // (Settings as a page has them before they are read: one test reads its own.)
  useSettings.setState(useSettings.getInitialState(), true)
})

type Step = RecipeGraph['steps'][number]
// (Stored as a file has it: `models` left out where it is "auto", which the page's type does not say.)
type Who = Step['who']
const roles = ['Coder', 'Reviewer', 'Spec writer'].map(name => ({ id: name, name }) as Role)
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
/** A recipe file of one step as KOLONİ writes it (`tests/test_candidates_contract.py` `stored`). */
const stored = (who: Step['who'], loops: RecipeGraph['loops']): RecipeGraph => ({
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
// The ready Evolve as `app/teams/ready_recipes.json` holds it, a one-round step with a target the panel does not show, and
// one kept in KOLONİ with each candidate's model picked.
const EVOLVE: RecipeGraph = {
  ...stored({ candidates: 'Coder', most: 3, target: 80 } as Who, [{ from: 'try', to: 'try', rounds: 3 }]),
  checks: {
    tests: true,
    review: false,
    docs: false,
    diagram: false,
    data: false,
    slides: false,
    fix_rounds: null,
  } as RecipeGraph['checks'],
}
const ONE_ROUND = stored({ candidates: 'Coder', most: 2, target: 60, models: 'same' }, [])
const KEPT = stored({ candidates: 'Coder', most: 2, target: 70, models: [{ provider_id: 'local', model_id: null }] }, [
  { from: 'try', to: 'try', rounds: 2 },
])
// Three steps one after another, the last a review looping back to the first; a group of two, waiting for all.
const LINE: RecipeGraph = {
  version: 1,
  steps: [
    step('a', 'Build it'),
    step('b', 'Tune it', { who: { role: 'Reviewer', most: 2 } }),
    step('r', 'Review', { who: { role: 'Reviewer' }, done_when: 'no_findings' }),
    step('l', 'Lead’s', { who: { lead: true } }),
    step('g1', 'First at once', { group: 'g' }),
    step('g2', 'Second at once', { group: 'g' }),
  ],
  groups: [{ id: 'g', name: 'All at once, wait for all', wait: 'all' }],
  ends: [{ id: 'end', then: 'in' }],
  arrows: [
    { from: 'start', to: 'a' },
    { from: 'a', to: 'b' },
    { from: 'b', to: 'r' },
    { from: 'r', to: 'l' },
    { from: 'l', to: 'g' },
    { from: 'g', to: 'end' },
  ],
  loops: [{ from: 'r', to: 'a', rounds: 2 }],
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
    deleteRecipe: vi.fn().mockResolvedValue(undefined),
    bringBackRecipes: vi.fn().mockResolvedValue([]),
    draftRecipe: vi.fn(),
  }
}
const draw = (shown: Recipe[] = [recipe('Line', LINE)], given = actions()) => {
  const providers = [{ id: 'local', name: 'Local', for_agents: true, default_model: 'big-model' }] as Provider[]
  const list: Recipes = { recipes: shown, ready_gone: [], broken: [], writer: { why: null } }
  render(
    <RecipesTab
      roles={roles}
      teams={[]}
      list={list}
      projectId={null}
      actions={given}
      reload={vi.fn()}
      providers={providers}
    />,
  )
  return given
}
const part = (name: RegExp) => screen.getByRole('button', { name })
const panel = () => screen.getByRole('complementary', { name: /^Recipe part / })
const attached = () => screen.getByRole('complementary', { name: /^(Candidates|Evolve) on / })
const tool = (name: string) => screen.getByRole('button', { name })
const options = (select: HTMLElement) => within(select).getAllByRole('option') as HTMLOptionElement[]
const saved = async (given: RecipeActions, at = 0): Promise<RecipeGraph> => {
  fireEvent.click(screen.getByRole('button', { name: 'Save recipe' }))
  const save = given.saveRecipe as ReturnType<typeof vi.fn>
  await waitFor(() => expect(save.mock.calls.length).toBe(at + 1))
  return save.mock.calls[at][1].graph
}
/** `graph` with one step's fields changed. */
const withStep = (graph: RecipeGraph, id: string, more: Partial<Step>): RecipeGraph => ({
  ...graph,
  steps: graph.steps.map(one => (one.id === id ? { ...one, ...more } : one)),
})

// --- the stored form, unchanged -------------------------------------------------------------------------------------------------

test('an old graph opens with the thing attached and saves back the same: the ready Evolve, a one-round step with a hidden target, a step with each model picked', async () => {
  const given = draw([recipe('Rounds', EVOLVE), recipe('One round', ONE_ROUND), recipe('Kept', KEPT)])
  const cases = [
    ['Rounds', EVOLVE, 'Evolve on Try it'],
    ['One round', ONE_ROUND, 'Candidates on Try it'],
    ['Kept', KEPT, 'Evolve on Try it'],
  ] as const
  for (const [at, [name, graph, shows]] of cases.entries()) {
    fireEvent.click(screen.getByRole('button', { name: new RegExp(`^${name}`) }))
    fireEvent.click(part(/^Try it/))
    fireEvent.click(within(panel()).getByRole('button', { name: /^(Candidates|Evolve) · / }))
    expect(screen.getByRole('complementary', { name: shows })).toBeInTheDocument()
    expect(await saved(given, at)).toStrictEqual(graph)
  }
})

test('attach writes the stored form: Candidates {candidates: role, most: 2, models: auto}, Evolve the same with most 3, target 80 and a loop to itself of the setting’s rounds less one', () => {
  expect(attach(LINE, 'a', 'candidates', 4)).toStrictEqual(
    withStep(LINE, 'a', { who: { candidates: 'Coder', most: 2, models: 'auto' } }),
  )
  // (A role's own "At most" is not the candidates' how many: it goes.)
  expect(attach(LINE, 'b', 'candidates', 4).steps[1].who).toStrictEqual({
    candidates: 'Reviewer',
    most: 2,
    models: 'auto',
  })
  expect(attach(LINE, 'a', 'evolve', 6)).toStrictEqual({
    ...withStep(LINE, 'a', { who: { candidates: 'Coder', most: 3, target: 80, models: 'auto' } }),
    loops: [...LINE.loops, { from: 'a', to: 'a', rounds: 5 }],
  })
  expect(attach(LINE, 'a', 'evolve', 2).loops.at(-1)).toStrictEqual({ from: 'a', to: 'a', rounds: 1 })
  // (Where it may not go, the graph as it was.)
  expect(attach(LINE, 'r', 'candidates', 4)).toBe(LINE)
})

test('take it off gives back a plain step of the same role and removes the loop to itself, nothing else', () => {
  expect(detach(attach(LINE, 'a', 'evolve', 4), 'a')).toStrictEqual(LINE)
  expect(detach(attach(LINE, 'a', 'candidates', 4), 'a')).toStrictEqual(LINE)
  // (Its target goes with it: a plain step has none.)
  expect(detach(ONE_ROUND, 'try')).toStrictEqual(withStep(ONE_ROUND, 'try', { who: { role: 'Coder' } }))
  expect(detach(LINE, 'a')).toBe(LINE)
})

test('moving it there and back gives the graph it started from - its hidden target too', () => {
  const hidden = withStep(LINE, 'a', { who: { candidates: 'Coder', most: 2, target: 60, models: 'same' } })
  const there = moveAttached(hidden, 'a', 'l')
  expect(there).toBe(hidden) // (not one role: refused)
  const tuned = moveAttached(hidden, 'a', 'b')
  expect(tuned.steps[0].who).toStrictEqual({ role: 'Coder' })
  expect(tuned.steps[1].who).toStrictEqual({ candidates: 'Reviewer', most: 2, target: 60, models: 'same' })
  expect(moveAttached(withStep(tuned, 'b', {}), 'b', 'a')).toStrictEqual(
    withStep(hidden, 'b', { who: { role: 'Reviewer' } }),
  )
  // An Evolve's loop moves where it stands among the loops, rounds and all.
  const evolve = { ...attach(LINE, 'a', 'evolve', 4), loops: [] as RecipeGraph['loops'] }
  const two = { ...evolve, loops: [{ from: 'a', to: 'a', rounds: 3 }, ...LINE.loops] }
  const moved = moveAttached(two, 'a', 'b')
  expect(moved.loops).toStrictEqual([{ from: 'b', to: 'b', rounds: 3 }, ...LINE.loops])
  expect(moveAttached(withStep(moved, 'a', { who: { role: 'Coder' } }), 'b', 'a')).toStrictEqual(
    withStep(two, 'b', { who: { role: 'Reviewer' } }),
  )
  // Not onto a step that only checks, nor an Evolve into a group: as it was.
  expect(moveAttached(two, 'a', 'r')).toBe(two)
  expect(moveAttached(two, 'a', 'g1')).toBe(two)
})

test('a Candidates panel never shows nor writes a stored target', async () => {
  const given = draw([recipe('One round', ONE_ROUND)])
  fireEvent.click(part(/^Try it/))
  fireEvent.click(within(panel()).getByRole('button', { name: /^Candidates · / }))
  expect(within(attached()).queryByLabelText('Target score')).toBeNull()
  fireEvent.change(within(attached()).getByRole('combobox', { name: 'How many candidates' }), {
    target: { value: '3' },
  })
  fireEvent.change(within(attached()).getByRole('combobox', { name: 'Models' }), { target: { value: 'auto' } })
  expect((await saved(given)).steps[0].who).toStrictEqual({
    candidates: 'Coder',
    most: 3,
    target: 60,
    models: 'auto',
  })
})

test('changeAttached: how many cuts the picks past it, rounds go in place and only on an Evolve, a cleared target is null', () => {
  const picks = [1, 2, 3].map(n => ({ provider_id: `p${n}`, model_id: null }))
  const three = withStep(LINE, 'a', { who: { candidates: 'Coder', most: 3, models: picks } })
  expect(changeAttached(three, 'a', { most: 2 }).steps[0].who).toStrictEqual({
    candidates: 'Coder',
    most: 2,
    models: picks.slice(0, 2),
  })
  expect(changeAttached(three, 'a', { rounds: 4 })).toBe(three)
  const evolve = { ...attach(LINE, 'a', 'evolve', 4), loops: [{ from: 'a', to: 'a', rounds: 3 }, ...LINE.loops] }
  expect(changeAttached(evolve, 'a', { rounds: 6 }).loops).toStrictEqual([
    { from: 'a', to: 'a', rounds: 5 },
    ...LINE.loops,
  ])
  expect(changeAttached(evolve, 'a', { target: null }).steps[0].who).toStrictEqual({
    candidates: 'Coder',
    most: 3,
    target: null,
    models: 'auto',
  })
  expect(changeAttached(LINE, 'b', { most: 3 })).toBe(LINE)
})

// --- the rest ---------------------------------------------------------------------------------------------------------------------

test('attachedOf reads a step with who.candidates as Candidates, with a loop to itself as Evolve, any other step as none', () => {
  expect(attachedOf(ONE_ROUND, 'try')).toStrictEqual({
    kind: 'candidates',
    role: 'Coder',
    most: 2,
    rounds: 1,
    target: 60,
    models: 'same',
  })
  expect(attachedOf(EVOLVE, 'try')).toStrictEqual({
    kind: 'evolve',
    role: 'Coder',
    most: 3,
    rounds: 4,
    target: 80,
    models: undefined,
  })
  for (const id of ['a', 'r', 'g', 'end', START, 'nothing']) expect(attachedOf(LINE, id)).toBeNull()
  // (A step of candidates that loops back to another part goes one round: Candidates.)
  const back = { ...withStep(LINE, 'r', { who: { candidates: 'Reviewer', most: 2 } as Who }) }
  expect(attachedOf(back, 'r')?.kind).toBe('candidates')
})

test('+ Candidates and + Evolve are off with why: nothing chosen, a group or an end, a step that only checks, not one role, one attached, Evolve in a group, a loop back already, a group’s second candidates', () => {
  const tried = withStep(LINE, 'g1', { who: { candidates: 'Coder', most: 2 } as Who })
  const first = { ...LINE, groups: [{ ...LINE.groups[0], wait: 'first' as const }] }
  // (An old or drafted graph's plain step that loops to itself: Candidates on it would read as an Evolve.)
  const selfLoop = { ...LINE, loops: [...LINE.loops, { from: 'a', to: 'a', rounds: 2 }] }
  const said = [
    attachWhy(LINE, null, 'candidates'),
    attachWhy(LINE, 'g', 'candidates'),
    attachWhy(LINE, 'end', 'evolve'),
    attachWhy(LINE, START, 'candidates'),
    attachWhy(LINE, 'r', 'candidates'),
    attachWhy(LINE, 'l', 'evolve'),
    attachWhy(tried, 'g1', 'candidates'),
    attachWhy(LINE, 'g1', 'evolve'),
    attachWhy({ ...LINE, loops: [{ from: 'b', to: 'a', rounds: 2 }] }, 'b', 'evolve'),
    attachWhy(tried, 'g2', 'candidates'),
    attachWhy(first, 'g2', 'candidates'),
    attachWhy(selfLoop, 'a', 'candidates'),
    attachWhy(selfLoop, 'a', 'evolve'),
  ]
  expect(said).toStrictEqual([
    'Choose a step to attach it to',
    'Attach it to a step',
    'Attach it to a step',
    'Attach it to a step',
    'This step only checks: attach it to the step that does the work',
    'Candidates are of one role: choose the step’s role in Who first',
    'It has one already: take it off first',
    'Its rounds go round on their own, not in a group',
    'A step has one loop: its loop back would go - take it off first',
    'A group has one step of candidates at most',
    'A group with candidates waits for all its branches',
    'Its loop goes back to itself: take that loop off first',
    'Its loop goes back to itself: take that loop off first',
  ])
  const onto = withStep(selfLoop, 'b', { who: { candidates: 'Reviewer', most: 2 } as Who })
  expect(moveAttached(onto, 'b', 'a')).toBe(onto)
  expect([attachWhy(LINE, 'a', 'evolve'), attachWhy(LINE, 'g1', 'candidates'), attachWhy(LINE, 'b', 'evolve')]).toEqual(
    [null, null, null],
  )
  draw()
  for (const name of ['+ Candidates', '+ Evolve'])
    expect([tool(name).hasAttribute('disabled'), tool(name).title]).toEqual([true, 'Choose a step to attach it to'])
  fireEvent.click(part(/^Review/))
  expect(tool('+ Evolve')).toBeDisabled()
  expect(tool('+ Evolve').title).toBe('This step only checks: attach it to the step that does the work')
  fireEvent.click(part(/^Build it/))
  expect(tool('+ Candidates')).toBeEnabled()
  expect(tool('+ Candidates').title).toBe('Several agents of the step’s role try it, each in a copy; the best goes on')
  // A role's own "At most" goes as they are attached: the title says so.
  fireEvent.click(part(/^Tune it/))
  expect(tool('+ Candidates').title).toBe(
    'Several agents of the step’s role try it, each in a copy; the best goes on - its “At most 2 agents” goes',
  )
  expect(tool('+ Evolve').title).toMatch(/\(Settings\) - its “At most 2 agents” goes$/)
})

test('+ Evolve starts from Settings’ Evolve rounds; without settings read, from 4', async () => {
  const given = draw()
  fireEvent.click(part(/^Build it/))
  expect(tool('+ Evolve').title).toBe(
    'Candidates round after round: the best is kept until one beats it - up to 4 rounds (Settings)',
  )
  fireEvent.click(tool('+ Evolve'))
  expect(within(attached()).getByRole('combobox', { name: 'Rounds' })).toHaveValue('4')
  expect(attached()).toHaveTextContent('as in Settings')
  expect((await saved(given)).loops.at(-1)).toStrictEqual({ from: 'a', to: 'a', rounds: 3 })
  cleanup()
  useSettings.setState({ settings: { evolve_rounds: 6 } as AppSettings })
  const again = draw()
  fireEvent.click(part(/^Build it/))
  fireEvent.click(tool('+ Evolve'))
  expect(within(attached()).getByRole('combobox', { name: 'Rounds' })).toHaveValue('6')
  expect((await saved(again)).loops.at(-1)).toStrictEqual({ from: 'a', to: 'a', rounds: 5 })
})

test('the Who list holds no Candidates entry; a step with something attached lists roles only and keeps its numbers when its role changes', async () => {
  const given = draw([recipe('Line', LINE), recipe('One round', ONE_ROUND)])
  fireEvent.click(part(/^Build it/))
  const who = within(panel()).getByLabelText('Who')
  expect(options(who).filter(one => one.textContent?.startsWith('Candidates'))).toEqual([])
  expect(who.querySelector('optgroup[label^="Candidates"]')).toBeNull()
  expect(options(who).map(one => one.textContent)).toContain('Coder')
  fireEvent.click(screen.getByRole('button', { name: /^One round/ }))
  fireEvent.click(part(/^Try it/))
  const roleOnly = within(panel()).getByLabelText('Who')
  expect(options(roleOnly).map(one => one.textContent)).toEqual(['Coder', 'Reviewer', 'Spec writer'])
  expect(roleOnly).toHaveValue('role:Coder')
  fireEvent.change(roleOnly, { target: { value: 'role:Reviewer' } })
  expect((await saved(given)).steps[0].who).toStrictEqual({
    candidates: 'Reviewer',
    most: 2,
    target: 60,
    models: 'same',
  })
})

test('no step is offered a loop to itself, in its panel or by a loop drawn from it; an Evolve offers no loop back at all', () => {
  const candidates = withStep(LINE, 'b', { who: { candidates: 'Reviewer', most: 2 } as Who })
  expect(loopTargets(candidates, 'b')).toStrictEqual(['a'])
  expect(loopTargets(ONE_ROUND, 'try')).toStrictEqual([])
  const evolve = attach(LINE, 'b', 'evolve', 4)
  expect(loopTargets(evolve, 'b')).toStrictEqual([])
  expect(loopBack(evolve, 'b')).toBe(evolve)
  draw([recipe('Line', candidates), recipe('Evolve', evolve)])
  fireEvent.click(part(/^Tune it/))
  expect(options(within(panel()).getByLabelText('Loops back to')).map(one => one.textContent)).toEqual([
    'no loop',
    'to Build it, with the findings',
  ])
  fireEvent.click(screen.getByRole('button', { name: /^Evolve/ }))
  fireEvent.click(part(/^Tune it/))
  expect(within(panel()).queryByLabelText('Loops back to')).toBeNull()
  expect(tool('+ Loop back')).toBeDisabled()
})

test('the step’s panel says what is attached; the attached panel: How many and Models for Candidates; Rounds, Target and their notes for Evolve; On step; Take it off', async () => {
  const given = draw()
  fireEvent.click(part(/^Build it/))
  fireEvent.click(tool('+ Candidates'))
  expect(screen.getByRole('complementary', { name: 'Candidates on Build it' })).toHaveTextContent(
    '⑂ Candidates on Build itBuild it is done by 2 candidates, each in a copy of its own; the best one goes on.',
  )
  const labels = () =>
    within(attached())
      .getAllByRole('combobox')
      .map(one => one.getAttribute('aria-label') ?? (one as HTMLSelectElement).labels?.[0]?.textContent)
  expect(labels()).toEqual(['How many candidates', 'Models', 'On step'])
  expect(part(/^Candidates on Build it: 2 candidates, best one goes on$/)).toBeInTheDocument()
  fireEvent.click(part(/^Build it/))
  expect(within(panel()).getByRole('button', { name: 'Candidates · 2' })).toBeInTheDocument()
  for (const gone of ['Done when', 'At most of its role']) expect(within(panel()).queryByLabelText(gone)).toBeNull()
  // A Candidates step may be in a group, one whose wait and candidates allow it.
  expect(options(within(panel()).getByLabelText('At the same time as')).map(one => one.disabled)).toEqual([
    false,
    false,
  ])
  fireEvent.click(within(panel()).getByRole('button', { name: 'Candidates · 2' }))
  fireEvent.click(within(attached()).getByRole('button', { name: 'Take it off' }))
  expect(panel()).toHaveAccessibleName('Recipe part Build it')
  fireEvent.click(tool('+ Evolve'))
  expect(attached()).toHaveAccessibleName('Evolve on Build it')
  expect(attached()).toHaveTextContent(
    'Build it is done by 3 candidates each round, each in a copy of its own; the best one starts the next round.',
  )
  expect(labels()).toEqual(['How many candidates', 'Models', 'Rounds', 'On step'])
  const rounds = within(attached()).getByRole('combobox', { name: 'Rounds' })
  expect(options(rounds).map(one => one.textContent)).toEqual([
    'up to 2 rounds',
    'up to 3 rounds',
    'up to 4 rounds',
    'up to 5 rounds',
    'up to 6 rounds',
  ])
  fireEvent.change(rounds, { target: { value: '5' } })
  expect(attached()).not.toHaveTextContent('as in Settings')
  expect(within(attached()).getByLabelText('Target score')).toHaveValue(80)
  expect(within(attached()).getByLabelText('Target score')).toHaveAccessibleDescription(
    "A measure command's number - with none, the Judge's score",
  )
  expect(within(attached()).getByText('Rounds').tagName).toBe('LABEL')
  fireEvent.change(within(attached()).getByLabelText('Target score'), { target: { value: '' } })
  // On step: the steps it may go to; one it may not, with why.
  const on = within(attached()).getByRole('combobox', { name: 'On step' })
  expect(options(on).map(one => [one.textContent, one.disabled])).toEqual([
    ['Build it', false],
    ['Tune it', false],
    ['Review (This step only checks: attach it to the step that does the work)', true],
    ['Lead’s (Candidates are of one role: choose the step’s role in Who first)', true],
    ['First at once (Its rounds go round on their own, not in a group)', true],
    ['Second at once (Its rounds go round on their own, not in a group)', true],
  ])
  fireEvent.change(on, { target: { value: 'b' } })
  expect(attached()).toHaveAccessibleName('Evolve on Tune it')
  expect(part(/^Evolve on Tune it: 3 candidates a round, up to 5 rounds$/)).toBeInTheDocument()
  fireEvent.click(part(/^Tune it/))
  for (const gone of ['At the same time as', 'Loops back to']) expect(within(panel()).queryByLabelText(gone)).toBeNull()
  const graph = await saved(given)
  expect(graph.steps.slice(0, 2).map(one => one.who)).toStrictEqual([
    { role: 'Coder' },
    { candidates: 'Reviewer', most: 3, target: null, models: 'auto' },
  ])
  expect(graph.loops).toStrictEqual([...LINE.loops, { from: 'b', to: 'b', rounds: 4 }])
})

test('the list says what is attached: “Candidates · 2”, “Evolve · 3 candidates a round · up to 4 rounds · target 80”', () => {
  expect(summary(EVOLVE)).toBe('Try it · Evolve · 3 candidates a round · up to 4 rounds · target 80 → Ask me, then in')
  expect(summary(ONE_ROUND)).toBe('Try it · Candidates · 2 → Ask me, then in')
  expect(summary(changeAttached(KEPT, 'try', { target: null }))).toBe(
    'Try it · Evolve · 2 candidates a round · up to 3 rounds → Ask me, then in',
  )
  // (A loop between two parts still says its rounds.)
  expect(summary(attach(LINE, 'a', 'candidates', 4))).toContain('Build it · Candidates · 2 →')
  expect(summary(LINE)).toContain('Review (≤2 rounds)')
})

test('a ready recipe’s attached thing is shown, not changed', () => {
  draw([recipe('Evolve', EVOLVE, true)])
  fireEvent.click(part(/^Try it/))
  expect(tool('+ Candidates')).toBeDisabled()
  // (Outside the panel's rows, which are off: a button in a disabled fieldset is off too.)
  const chip = within(panel()).getByRole('button', { name: /^Evolve · / })
  expect(chip).toBeEnabled()
  fireEvent.click(chip)
  expect(within(attached()).getByRole('combobox', { name: 'Rounds' })).toBeDisabled()
  expect(within(attached()).queryByRole('button', { name: 'Take it off' })).toBeNull()
})

test('the save’s words on its step are shown in the attached panel too, its step lit', async () => {
  const msg = 'Try it: candidate 1’s model: no provider “gone” here'
  const given = {
    ...actions(),
    saveRecipe: vi.fn().mockRejectedValue(new ApiError(422, msg, [{ loc: ['body', 'graph'], msg, at: 'try' }])),
  }
  draw([recipe('Kept', KEPT)], given)
  fireEvent.click(screen.getByRole('button', { name: 'Save recipe' }))
  await waitFor(() => expect(within(panel()).getByRole('alert')).toHaveTextContent(msg))
  fireEvent.click(within(panel()).getByRole('button', { name: /^Evolve · / }))
  expect(within(attached()).getByRole('alert')).toHaveTextContent(msg)
  expect(part(/^Try it/)).toHaveAttribute('aria-pressed', 'true')
})
