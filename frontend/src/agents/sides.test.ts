import { expect, test } from 'vitest'
import type { ModelWindow } from '../api/types'
import { places } from './places'
import { mayRunOn, readsSaid } from './reads'
import { EMPTY } from './roleValues'
import { ROLE_TOOLS, TOOL_GROUPS } from './roleTools'
import { canWords, SIDES, sideMoves, sideOf, sideSays, unseen, withTools } from './sides'
import { provider } from './testPage'

const at = (label: string) => SIDES.findIndex(side => side.label === label)
const names = (tools: { name: string }[]) => tools.map(tool => tool.name)
const noScreen = TOOL_GROUPS.filter(group => group !== 'Computer')

test('a side is lit by what an agent of the role really gets: all, in part, none', () => {
  const web = at('Use the web')
  const all = names(SIDES[web].tools)
  expect(sideOf(web, all, {}).lit).toBe('on')
  expect(sideOf(web, all.slice(1), {}).lit).toBe('half')
  expect(sideOf(web, [], {}).lit).toBe('none')
  // one switched off on the Tools page is kept by the role and given to no agent, and that is said in a word
  expect(sideOf(web, all, { off: [all[0]] })).toMatchObject({ lit: 'half' })
  expect(sideSays(sideOf(web, all, { off: [all[0]] }))).toBe('yes, 1 off on the Tools page')
  expect(sideOf(web, all, { off: all }).lit).toBe('none')
  expect(sideSays(sideOf(web, all, { off: all }))).toBe('yes, but off on the Tools page')
  expect(sideSays(sideOf(web, all.slice(1), {}))).toBe(`${all.length - 1} of ${all.length} tools`)
  expect(sideSays(sideOf(web, [], {}))).toBe('no')
  expect(canWords(['read_file'], {})).toBe('read files (in part)')
  expect(canWords(all, { off: all })).toBe('nothing but talk')
})

test('no tool is on two sides, and a side moves only tools shown here', () => {
  const sided = SIDES.flatMap(side => names(side.tools))
  expect(new Set(sided).size).toBe(sided.length)
  const screen = at('Use a screen')
  const moved = names(sideMoves(sideOf(screen, [], { groups: noScreen })).tools)
  expect(moved.length).toBeGreaterThan(0)
  for (const name of moved) expect(ROLE_TOOLS.find(tool => tool.name === name)?.group).toBe('Browser')
  // a tool of a group not shown stays the role's, and is named as out of sight
  const kept = ['computer_click', ...moved]
  expect(withTools(kept, sideMoves(sideOf(screen, kept, { groups: noScreen })).tools, false)).toEqual([
    'computer_click',
  ])
  expect(unseen(kept, { groups: noScreen })).toEqual(['computer_click'])
})

test('a side gives all of its tools only where the role has none of them; else it takes away what it has', () => {
  const read = at('Read files')
  const moved = (tools: string[]) => {
    const { on, tools: which } = sideMoves(sideOf(read, tools, {}))
    return [on, names(which)]
  }
  expect(moved([])).toEqual([true, names(SIDES[read].tools)])
  expect(moved(['read_file'])).toEqual([false, ['read_file']])
  expect(moved(names(SIDES[read].tools))).toEqual([false, names(SIDES[read].tools)])
})

test('the cells stand by the frame’s own width: set into each other, two to a row when narrow, one when they would not fit', () => {
  const wide = places(9, 744)
  expect(wide.cells.filter(cell => cell.top === 0)).toHaveLength(4)
  // the second row has one fewer, half a cell in
  expect(wide.cells.filter(cell => cell.top === wide.cells[4].top)).toHaveLength(3)
  expect(wide.cells[4].left).toBeCloseTo(744 / 4 / 2)
  expect(places(4, 360).cells.filter(cell => cell.top === 0)).toHaveLength(2)
  const narrow = places(3, 280)
  expect(new Set(narrow.cells.map(cell => cell.left)).size).toBe(1)
  // none over another, and none out of the box
  expect(narrow.cells[1].top - narrow.cells[0].top).toBeGreaterThanOrEqual(176)
  for (const width of [280, 330, 744, 1500])
    for (const cell of places(20, width).cells) {
      expect(cell.left).toBeGreaterThanOrEqual(0)
      expect(cell.left + places(20, width).wide).toBeLessThanOrEqual(width)
    }
  expect(places(0, 744).high).toBe(0)
})

test('how much a role reads is what the models it may run on read; one not known is never a number', () => {
  const window = (model_id: string, context_window: number | null, said_by_you: number | null = null) =>
    ({ provider_id: 'p1', model_id, context_window, said_by_you }) as ModelWindow
  const own = { ...EMPTY, provider_id: 'p1', model_id: 'big' }
  const providers = [provider('p1', 'Local')]
  const may = mayRunOn(own, providers, undefined, false)
  expect(may).toEqual([{ provider_id: 'p1', model_id: 'big' }])
  expect(readsSaid(may, [window('big', 200000)])).toBe('200,000 tokens, as big')
  // the number you said goes before the one found
  expect(readsSaid(may, [window('big', 200000, 8000)])).toBe('8,000 tokens, as big')
  expect(readsSaid(may, [window('big', null, 8000)])).toBe('8,000 tokens, as big')
  expect(readsSaid(may, [window('big', null)])).toBe('As its model, not known yet')
  expect(readsSaid(may, undefined)).toBe('As its model')
  const first = mayRunOn({ ...own, models: [{ provider_id: 'p1', model_id: 'small' }] }, providers, undefined, false)
  expect(readsSaid(first, [window('big', 200000), window('small', 32000)])).toBe('As its model, 32,000 to 200,000')
})
