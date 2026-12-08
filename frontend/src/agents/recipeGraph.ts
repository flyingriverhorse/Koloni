import type { Recipe, RecipeGraph, RecipeStep, Role, Team } from '../api/types'
import { attachedWords, combSize } from './combGeometry'

/**
 * A recipe's drawing as the board changes it (slice 84a): pure functions of the graph the server keeps, each giving a new one. What
 * makes a drawing one that can run is the server's to say, as it is saved (`app.teams.recipes.problems`).
 */

export type Who = RecipeStep['who']
export type End = RecipeGraph['ends'][number]
/** The user's message: where every recipe begins (no part of the graph of its own). */
export const START = 'start'
export const START_NAME = 'Your message'
export const END_NAMES: Record<End['then'], string> = { in: 'Ask me, then in', report: 'Tell me what was found' }
export const GROUP_NAME = 'All at once, wait for all'
const FIRST_NAME = 'All at once, first one done'
const ROUNDS = 2

export const emptyGraph = (): RecipeGraph => ({ version: 1, steps: [], groups: [], ends: [], arrows: [], loops: [] })

export type Kind = 'start' | 'step' | 'group' | 'end'
export function kindOf(graph: RecipeGraph, id: string): Kind | null {
  if (id === START) return 'start'
  if (graph.steps.some(step => step.id === id)) return 'step'
  if (graph.groups.some(group => group.id === id)) return 'group'
  return graph.ends.some(end => end.id === id) ? 'end' : null
}

export function nameOf(graph: RecipeGraph, id: string): string {
  if (id === START) return START_NAME
  const end = graph.ends.find(one => one.id === id)
  return end ? END_NAMES[end.then] : ([...graph.steps, ...graph.groups].find(one => one.id === id)?.name ?? id)
}

const stepOf = (graph: RecipeGraph, id: string) => graph.steps.find(step => step.id === id)

/** Whether an arrow may leave it: the start, a step, a group (a step in a group only to another of its group: K-tarif-kol). */
export function goesOn(graph: RecipeGraph, id: string | null): id is string {
  if (id === null) return false
  const kind = kindOf(graph, id)
  return kind === 'start' || kind === 'group' || kind === 'step'
}

/** K-tarif-kol: where a group's step may go on to in its branch - another step of its group that nothing comes to yet, not the
 * first of its own branch (that would go round); none once it has its one arrow out. */
function inBranch(graph: RecipeGraph, from: string, group: string): string[] {
  if (graph.arrows.some(arrow => arrow.from === from)) return []
  const line = new Set([from])
  for (
    let at = from, arrow;
    (arrow = graph.arrows.find(one => one.to === at)) && !line.has(arrow.from);
    at = arrow.from
  )
    line.add(arrow.from)
  return graph.steps
    .filter(step => step.group === group && !line.has(step.id) && !graph.arrows.some(arrow => arrow.to === step.id))
    .map(step => step.id)
}

/** Where a part stands on the way: a step in a group stands as its group. */
const onTheWay = (graph: RecipeGraph, id: string) => stepOf(graph, id)?.group ?? id

/** The parts on the way to `id`: each one an arrow, or arrows, lead from to it. */
function ancestors(graph: RecipeGraph, id: string): Set<string> {
  const found = new Set<string>()
  const todo = [onTheWay(graph, id)]
  while (todo.length) {
    const at = todo.pop()
    for (const arrow of graph.arrows)
      if (arrow.to === at && !found.has(arrow.from)) {
        found.add(arrow.from)
        todo.push(arrow.from)
      }
  }
  return found
}

/**
 * Where an arrow from `from` may go next: a step outside a group, a group or an end - not one it goes to already, nor one on the way
 * to it (going back is a loop's, which has a round limit).
 */
export function targets(graph: RecipeGraph, from: string): string[] {
  const group = stepOf(graph, from)?.group
  if (group) return inBranch(graph, from, group)
  const taken = new Set([
    from,
    ...ancestors(graph, from),
    ...graph.arrows.filter(arrow => arrow.from === from).map(arrow => arrow.to),
  ])
  return [
    ...graph.steps.filter(step => !step.group).map(step => step.id),
    ...graph.groups.map(group => group.id),
    ...graph.ends.map(end => end.id),
  ].filter(id => !taken.has(id))
}

/** Where a loop from `from` may go back to: a step or group on the way to it - never inside its own group, never itself (an
 * Evolve's loop to itself is made by + Evolve alone, and is its one loop: none other is offered it). */
export function loopTargets(graph: RecipeGraph, from: string): string[] {
  if (graph.loops.some(loop => isSelf(loop, from))) return []
  const back = ancestors(graph, from)
  return [
    ...graph.steps.filter(step => back.has(onTheWay(graph, step.id))).map(step => step.id),
    ...graph.groups.filter(group => back.has(group.id)).map(group => group.id),
  ]
}

function fresh(graph: RecipeGraph, prefix: string): string {
  const taken = new Set([
    START,
    ...graph.steps.map(one => one.id),
    ...graph.groups.map(one => one.id),
    ...graph.ends.map(one => one.id),
  ])
  let n = 1
  while (taken.has(`${prefix}${n}`)) n += 1
  return `${prefix}${n}`
}

/** A name no step has yet ("New step 2"): each told apart on the board and in its panel. */
function unnamed(graph: RecipeGraph, name: string): string {
  let n = 1
  while (graph.steps.some(step => step.name === (n === 1 ? name : `${name} ${n}`))) n += 1
  return n === 1 ? name : `${name} ${n}`
}

const newStep = (graph: RecipeGraph, id: string, name: string, group: string | null = null): RecipeStep => ({
  id,
  name: unnamed(graph, name),
  who: { lead: true },
  done_when: 'done',
  if_fails: 'ask',
  ask_me: false,
  group,
})

export function connect(graph: RecipeGraph, from: string, to: string): RecipeGraph {
  if (!goesOn(graph, from) || !targets(graph, from).includes(to)) return graph
  return { ...graph, arrows: [...graph.arrows, { from, to }] }
}

export const disconnect = (graph: RecipeGraph, from: string, to: string): RecipeGraph => ({
  ...graph,
  arrows: graph.arrows.filter(arrow => !(arrow.from === from && arrow.to === to)),
})

/** A new step: in the group that is chosen (or whose step is), else after the part that is chosen (an arrow from it, where one may leave it). */
export function addStep(graph: RecipeGraph, after: string | null): [RecipeGraph, string] {
  const id = fresh(graph, 's')
  const inGroup =
    after === null ? null : kindOf(graph, after) === 'group' ? after : (stepOf(graph, after)?.group ?? null)
  const added = { ...graph, steps: [...graph.steps, newStep(graph, id, 'New step', inGroup)] }
  return [inGroup || !goesOn(graph, after) ? added : connect(added, after, id), id]
}

/** Steps that run at the same time, all of them done before it goes on: a group with two steps to begin with. */
export function addGroup(graph: RecipeGraph, after: string | null): [RecipeGraph, string] {
  const id = fresh(graph, 'g')
  let added: RecipeGraph = { ...graph, groups: [...graph.groups, { id, name: GROUP_NAME, wait: 'all' }] }
  added = { ...added, steps: [...added.steps, newStep(added, fresh(added, 's'), 'First at once', id)] }
  added = { ...added, steps: [...added.steps, newStep(added, fresh(added, 's'), 'Second at once', id)] }
  return [goesOn(graph, after) ? connect(added, after, id) : added, id]
}

export type CandidatesWho = Extract<Who, { candidates: string }>
export type AttachedKind = 'candidates' | 'evolve'
/** Candidates or Evolve attached to a step, as its `who` and its loop to itself store them. */
export interface Attached {
  kind: AttachedKind
  role: string
  most: number
  /** Rounds in all: 1 for Candidates, an Evolve's loop rounds + 1. */
  rounds: number
  /** As stored: absent, null or 0-100 (a Candidates' stored target is kept, never shown). */
  target: number | null | undefined
  models: CandidatesWho['models']
}
export const MARKS: Record<AttachedKind, string> = { candidates: '⑂', evolve: '↻' }

const isSelf = (loop: RecipeGraph['loops'][number], id: string) => loop.from === id && loop.to === id
/** An Evolve's stored loop rounds are times back (1-5): rounds in all less one. */
const timesBack = (rounds: number) => Math.min(5, Math.max(1, Math.round(rounds) - 1))

/** The one reading point: a step whose who has `candidates` - Evolve where its loop goes to itself. */
export function attachedOf(graph: RecipeGraph, stepId: string): Attached | null {
  const who = stepOf(graph, stepId)?.who
  if (!who || !('candidates' in who)) return null
  const loop = graph.loops.find(one => isSelf(one, stepId))
  // (A stored loop with no limit, which the save refuses, shows as the least.)
  const rounds = loop ? (loop.rounds ?? 1) + 1 : 1
  return {
    kind: loop ? 'evolve' : 'candidates',
    role: who.candidates,
    most: who.most,
    rounds,
    target: who.target,
    models: who.models,
  }
}

/** What keeps a step's Who from taking one: it has one, it is not one role's, or it only checks (the server's rules). */
function whoWhy(step: RecipeStep): string | null {
  if ('candidates' in step.who) return 'It has one already: take it off first'
  if (!('role' in step.who)) return 'Candidates are of one role: choose the step’s role in Who first'
  return step.done_when === 'no_findings' ? 'This step only checks: attach it to the step that does the work' : null
}

/** Why a step with Candidates may not be in that group (`recipes._candidate_groups`); null: it may. */
export function groupWhy(graph: RecipeGraph, stepId: string, groupId: string): string | null {
  if (graph.steps.some(one => one.group === groupId && one.id !== stepId && 'candidates' in one.who))
    return 'A group has one step of candidates at most'
  return graph.groups.find(one => one.id === groupId)?.wait === 'first'
    ? 'A group with candidates waits for all its branches'
    : null
}

/** An Evolve's loop is its rounds: not in a group (`recipes._loops`), nor where the step's one loop goes elsewhere. */
const evolveWhy = (graph: RecipeGraph, step: RecipeStep) =>
  step.group
    ? 'Its rounds go round on their own, not in a group'
    : graph.loops.some(loop => loop.from === step.id)
      ? 'A step has one loop: its loop back would go - take it off first'
      : null

/** Why it may not be attached to that step now; null: it may (the toolbar, the panel's On step). A fork's ways are the save's to say. */
export function attachWhy(graph: RecipeGraph, stepId: string | null, kind: AttachedKind): string | null {
  const step = stepId === null ? undefined : stepOf(graph, stepId)
  if (!step) return stepId === null ? 'Choose a step to attach it to' : 'Attach it to a step'
  // (A plain step that loops to itself, from an old or drafted graph, would read as an Evolve: `recipes._loops` refuses it.)
  const why =
    whoWhy(step) ??
    (graph.loops.some(loop => isSelf(loop, step.id)) ? 'Its loop goes back to itself: take that loop off first' : null)
  if (why || kind === 'evolve') return why ?? evolveWhy(graph, step)
  return step.group ? groupWhy(graph, step.id, step.group) : null
}

/** Candidates or Evolve on a step of one role: Evolve with a target of 80 and its loop to itself, `rounds` in all. A role's own
 * "At most" goes: the two cannot be one step. Where it may not go, the graph as it was. */
export function attach(graph: RecipeGraph, stepId: string, kind: AttachedKind, rounds: number): RecipeGraph {
  const who = stepOf(graph, stepId)?.who
  if (attachWhy(graph, stepId, kind) || !who || !('role' in who)) return graph
  if (kind === 'candidates')
    return changeStep(graph, stepId, { who: { candidates: who.role, most: 2, models: 'auto' } })
  const tried = changeStep(graph, stepId, { who: { candidates: who.role, most: 3, target: 80, models: 'auto' } })
  return { ...tried, loops: [...tried.loops, { from: stepId, to: stepId, rounds: timesBack(rounds) }] }
}

/** Taken off: a plain step of its role, its loop to itself gone; everything else as it was. */
export function detach(graph: RecipeGraph, stepId: string): RecipeGraph {
  const was = attachedOf(graph, stepId)
  if (!was) return graph
  const plain = changeStep(graph, stepId, { who: { role: was.role } })
  return { ...plain, loops: plain.loops.filter(loop => !isSelf(loop, stepId)) }
}

/** Onto another step, of that step's role: its numbers and target as stored, its loop where it stands among the loops. */
export function moveAttached(graph: RecipeGraph, from: string, to: string): RecipeGraph {
  const was = attachedOf(graph, from)
  const onto = stepOf(graph, to)?.who
  if (!was || from === to || attachWhy(detach(graph, from), to, was.kind) || !onto || !('role' in onto)) return graph
  const who = { ...(stepOf(graph, from)?.who as CandidatesWho), candidates: onto.role }
  return {
    ...graph,
    steps: graph.steps.map(step =>
      step.id === from ? { ...step, who: { role: was.role } } : step.id === to ? { ...step, who } : step,
    ),
    loops: graph.loops.map(loop => (isSelf(loop, from) ? { ...loop, from: to, to } : loop)),
  }
}

/** The attached panel's edits: How many (the picks past it cut, or the save is refused), Models, Target, an Evolve's Rounds in all. */
export function changeAttached(
  graph: RecipeGraph,
  stepId: string,
  change: Partial<Pick<Attached, 'most' | 'models' | 'target' | 'rounds'>>,
): RecipeGraph {
  const was = attachedOf(graph, stepId)
  const who = stepOf(graph, stepId)?.who
  if (!was || !who || !('candidates' in who)) return graph
  const { rounds, ...rest } = change
  const said = Object.fromEntries(Object.entries(rest).filter(([, value]) => value !== undefined))
  const changed: CandidatesWho = { ...who, ...said }
  if (change.most !== undefined && Array.isArray(changed.models)) changed.models = changed.models.slice(0, change.most)
  const next = Object.keys(said).length ? changeStep(graph, stepId, { who: changed }) : graph
  if (rounds === undefined || was.kind !== 'evolve') return next
  return {
    ...next,
    loops: next.loops.map(loop => (isSelf(loop, stepId) ? { ...loop, rounds: timesBack(rounds) } : loop)),
  }
}

/** The attached thing's own pseudo part id, as `CHECKS` is one; and back to its step. */
export const combId = (stepId: string) => `comb:${stepId}`
export const combStep = (id: string | null) => (id?.startsWith('comb:') ? id.slice(5) : null)

/** The roles a step's agents are of, by name - its role's, or its team's stages'. */
export function stepRoles(who: Who, teams: Team[], roles: Role[]): string[] {
  if ('role' in who) return [who.role]
  if ('candidates' in who) return [who.candidates]
  if (!('team' in who)) return []
  const ids = teams.find(one => one.name === who.team)?.stages.flatMap(stage => stage.roles) ?? []
  return roles.filter(role => ids.includes(role.id)).map(role => role.name)
}

/** "Ask me, then in": an end, after the part that is chosen. */
export function addEnd(graph: RecipeGraph, after: string | null): [RecipeGraph, string] {
  const id = fresh(graph, 'end')
  const added = { ...graph, ends: [...graph.ends, { id, then: 'in' as const }] }
  return [goesOn(graph, after) ? connect(added, after, id) : added, id]
}

/** What comes before a step or group: the parts with an arrow to it (to its group, for a step in one). */
export function before(graph: RecipeGraph, id: string): string[] {
  const at = stepOf(graph, id)?.group ?? id
  return graph.arrows.filter(arrow => arrow.to === at).map(arrow => arrow.from)
}

/** A loop back from a step or group (a review) to the step before it, at most two rounds; none where nothing comes before it. */
export function loopBack(graph: RecipeGraph, from: string): RecipeGraph {
  // (An Evolve's one loop is its rounds: a loop back would replace it.)
  if (graph.loops.some(loop => isSelf(loop, from))) return graph
  const back = before(graph, from).find(id => kindOf(graph, id) === 'step' || kindOf(graph, id) === 'group')
  return back ? setLoop(graph, from, back, ROUNDS) : graph
}

/** The loop back from `from` (one a part): to `to` at most `rounds` times; `to` null takes it away. */
export function setLoop(graph: RecipeGraph, from: string, to: string | null, rounds?: number | null): RecipeGraph {
  const was = graph.loops.find(loop => loop.from === from)
  const others = graph.loops.filter(loop => loop.from !== from)
  return {
    ...graph,
    loops:
      to === null ? others : [...others, { from, to, rounds: rounds === undefined ? (was?.rounds ?? ROUNDS) : rounds }],
  }
}

export const loopOf = (graph: RecipeGraph, from: string) => graph.loops.find(loop => loop.from === from) ?? null

/**
 * A step changed. Put in a group or out of one, its arrows go (in a group it goes on with the group, and its branch's arrows are
 * its group's). Where it was dragged goes too (a group's step is placed from its group's corner): the board places it.
 */
export function changeStep(graph: RecipeGraph, id: string, change: Partial<RecipeStep>): RecipeGraph {
  const moved = change.group !== undefined && change.group !== stepOf(graph, id)?.group
  return {
    ...graph,
    steps: graph.steps.map(step => (step.id === id ? { ...step, ...change, ...(moved && { pos: null }) } : step)),
    arrows: moved ? graph.arrows.filter(arrow => arrow.from !== id && arrow.to !== id) : graph.arrows,
  }
}

export const renameGroup = (graph: RecipeGraph, id: string, name: string): RecipeGraph => ({
  ...graph,
  groups: graph.groups.map(group => (group.id === id ? { ...group, name } : group)),
})

/** K-tarif-kol: a group waits for all its branches, or goes on once the first is done (the others stopped). Its name, while
 * still a default, says which; one the user typed stays. */
export const waitFor = (graph: RecipeGraph, id: string, wait: RecipeGraph['groups'][number]['wait']): RecipeGraph => ({
  ...graph,
  groups: graph.groups.map(group => {
    if (group.id !== id) return group
    const name =
      group.name === GROUP_NAME || group.name === FIRST_NAME ? (wait === 'first' ? FIRST_NAME : GROUP_NAME) : group.name
    return { ...group, wait, name }
  }),
})

export const changeEnd = (graph: RecipeGraph, id: string, then: End['then']): RecipeGraph => ({
  ...graph,
  ends: graph.ends.map(end => (end.id === id ? { ...end, then } : end)),
})

/** A part taken off the board, with its arrows and loops; a group with its steps. */
export function remove(graph: RecipeGraph, id: string): RecipeGraph {
  if (id === START) return graph
  const gone = new Set([id, ...graph.steps.filter(step => step.group === id).map(step => step.id)])
  return {
    ...graph,
    steps: graph.steps.filter(step => !gone.has(step.id)),
    groups: graph.groups.filter(group => group.id !== id),
    ends: graph.ends.filter(end => end.id !== id),
    arrows: graph.arrows.filter(arrow => !gone.has(arrow.from) && !gone.has(arrow.to)),
    loops: graph.loops.filter(loop => !gone.has(loop.from) && !gone.has(loop.to)),
  }
}

/** What a step is handed: the work of what comes before it, and the findings of a loop back to it. */
export function gets(graph: RecipeGraph, id: string): string {
  // (A group's step after another in its branch: that one's work.)
  const inner = stepOf(graph, id)?.group ? graph.arrows.find(arrow => arrow.to === id) : undefined
  const from = inner ? [inner.from] : before(graph, id)
  const looped = graph.loops.filter(loop => loop.to === id).map(loop => nameOf(graph, loop.from))
  const first =
    from.length === 0
      ? 'nothing yet: no arrow comes to it'
      : from.map(one => (one === START ? 'your message' : `the work of ${nameOf(graph, one)}`)).join(' and ')
  return looped.length ? `${first}, and the findings of ${looped.join(' and ')} when looped back` : first
}

/** One line of what the recipe does, in the order it does it: "Write the spec → Build it → UI review (≤2 rounds) → Ask me, then in";
 * a fork's ways side by side (B-375): "(3 at once ∥ 2 at once) → Ask me, then in". */
export function summary(graph: RecipeGraph): string {
  const word = (id: string) => {
    const loop = loopOf(graph, id)
    const tried = attachedOf(graph, id)
    const name =
      kindOf(graph, id) === 'group'
        ? `${graph.steps.filter(step => step.group === id).length} at once`
        : nameOf(graph, id)
    const named = tried ? [name, ...attachedWords(tried)].join(' · ') : name
    // (An Evolve's loop to itself is said as its rounds in all.)
    return loop?.rounds && loop.to !== id ? `${named} (≤${loop.rounds} rounds)` : named
  }
  // (Not a group's arrows between its own steps: its branches.)
  const outer = graph.arrows.filter(
    arrow => !stepOf(graph, arrow.from)?.group || stepOf(graph, arrow.from)?.group !== stepOf(graph, arrow.to)?.group,
  )
  const outs = (id: string) => outer.filter(arrow => arrow.from === id).map(arrow => arrow.to)
  const ins = (id: string) => outer.filter(arrow => arrow.to === id).length
  const words: string[] = []
  const seen = new Set<string>()
  let at = START
  while (!seen.has(at) && outs(at).length > 0) {
    seen.add(at)
    const tos = outs(at)
    // As the runner reads a fork (`recipe_run.ways`): each way while its parts have one arrow in and one on, to where they meet.
    const ways = tos.map(one => {
      const line: string[] = []
      while (tos.length > 1 && ins(one) === 1 && outs(one).length === 1 && !line.includes(one)) {
        line.push(one)
        one = outs(one)[0]
      }
      return { line, stop: one }
    })
    if (tos.length > 1)
      words.push(
        `(${ways
          .filter(way => way.line.length)
          .map(way => way.line.map(word).join(' → '))
          .join(' ∥ ')})`,
      )
    at = ways[0].stop
    if (!seen.has(at)) words.push(word(at))
  }
  return words.join(' → ') || 'nothing drawn yet'
}

/** How many agents a run of it opens, as the server counts its drawing: " · 3–7 agents" - the fewest where no review finds a problem, the most
 * where every loop goes back all its rounds; " · 2 agents" where they are the same; nothing where it could not count (a folder's that leads nowhere). */
export function agentsLine(recipe: Recipe): string {
  if (!recipe.agents) return ''
  const { least, most } = recipe.agents
  return ` · ${least === most ? least : `${least}–${most}`} agent${most === 1 ? '' : 's'}`
}

/** Where each part is drawn: rows by how far from the start it is, the parts of a row side by side. */
export interface Place {
  x: number
  y: number
  w: number
  h: number
}
export const STEP_W = 200
export const STEP_H = 50
const GAP = 34
const ROW = 4
const GROUP_PAD = 12
/** Where a group's branches fork, under its name (B-374). */
export const GROUP_HEAD = 30
/** Room in a group for its fork and join arrows, and for a branch's arrow between two of its steps. */
const FAN = 30
const LINK = 26

/** How far right of the parts a loop's curve and its words reach: kept in view with them. */
export const LOOP_ROOM = 200
const LOOP_OUT = 45

/**
 * A loop back drawn from the right side of the part it leaves to the right side of the one it goes back to: a curve out to
 * the right, its words just past the curve's farthest point (at its middle, a quarter of the ends and three of the bend).
 */
export function loopCurve(
  sx: number,
  sy: number,
  tx: number,
  ty: number,
): { path: string; labelX: number; labelY: number } {
  const bend = Math.max(sx, tx) + LOOP_OUT
  return {
    path: `M${sx},${sy} C${bend},${sy} ${bend},${ty} ${tx},${ty}`,
    labelX: (sx + tx) / 8 + (3 * bend) / 4 + 6,
    labelY: (sy + ty) / 2,
  }
}

/** K-tarif-kol: a group's branches, each its steps along their arrows from one no arrow comes to (B-374: drawn side by side). */
export function branches(graph: RecipeGraph, group: string): string[][] {
  const ids = graph.steps.filter(step => step.group === group).map(step => step.id)
  const firsts = ids.filter(id => !graph.arrows.some(arrow => arrow.to === id))
  const seen = new Set<string>()
  const lines: string[][] = []
  // (Arrows that go round with no first step, as a model may draw them: walked from where they are met.)
  for (const first of [...firsts, ...ids]) {
    if (seen.has(first)) continue
    const line: string[] = []
    for (
      let at: string | undefined = first;
      at && !seen.has(at);
      at = graph.arrows.find(arrow => arrow.from === at && ids.includes(arrow.to))?.to
    ) {
      seen.add(at)
      line.push(at)
    }
    lines.push(line)
  }
  return lines
}

export type Pos = NonNullable<RecipeStep['pos']>

/** A part dragged to `pos` (a group's step: from its group's corner), kept with the recipe; null: the board places it again. */
export function place(graph: RecipeGraph, id: string, pos: Pos | null): RecipeGraph {
  const kept = roomy(graph, id, pos)
  const at = <T extends { id: string }>(one: T) => (one.id === id ? { ...one, pos: kept } : one)
  return { ...graph, steps: graph.steps.map(at), groups: graph.groups.map(at), ends: graph.ends.map(at) }
}

/** "Tidy up": every part placed by the board again. */
export function tidy(graph: RecipeGraph): RecipeGraph {
  const back = <T extends { pos?: Pos | null }>(one: T) => ({ ...one, pos: null })
  return { ...graph, steps: graph.steps.map(back), groups: graph.groups.map(back), ends: graph.ends.map(back) }
}

/** Where each part is drawn: where the user dragged it, else by rows from the start (`pos` set wins; the start is the board's). */
export function layout(graph: RecipeGraph, checks = false): Record<string, Place> {
  const depth: Record<string, number> = { [START]: 0 }
  const walk = (todo: string[]) => {
    while (todo.length) {
      const at = todo.shift() as string
      for (const arrow of graph.arrows.filter(one => one.from === at)) {
        if (depth[arrow.to] !== undefined || kindOf(graph, arrow.to) === null) continue
        depth[arrow.to] = depth[at] + 1
        todo.push(arrow.to)
      }
    }
  }
  walk([START])
  // What no arrow from the start reaches yet is drawn below it, from its own first parts along its arrows, to be joined
  // (B-108: ten steps in one row ran off the board).
  const tops = [
    ...graph.steps.filter(step => !step.group).map(step => step.id),
    ...graph.groups.map(group => group.id),
    ...graph.ends.map(end => end.id),
  ]
  const loose = tops.filter(id => depth[id] === undefined)
  // (An end nothing leads to is no first part: it stays at the bottom.)
  const firsts = loose.filter(
    id => kindOf(graph, id) !== 'end' && !graph.arrows.some(arrow => arrow.to === id && loose.includes(arrow.from)),
  )
  const below = Math.max(0, ...Object.values(depth)) + 1
  for (const id of firsts) depth[id] = below
  walk(firsts)
  if (checks) checksBeforeEnds(graph, depth, tops)
  // (Arrows that go round with no first part, as a model may draw them, and ends not joined yet: in a row at the bottom.)
  const last = Math.max(0, ...Object.values(depth)) + 1
  const rows: string[][] = []
  for (const id of [START, ...tops, ...(depth[CHECKS] === undefined ? [] : [CHECKS])])
    (rows[depth[id] ?? last] ??= []).push(id)
  // shortcut: a group's branches all in one row, so one of many makes the board zoom out (four: 0.77 in a 1024 px window); wrap
  // its columns if a wide group is too small to read.
  const inGroups = Object.fromEntries(graph.groups.map(group => [group.id, branches(graph, group.id)]))
  // A step with Candidates or Evolve is laid out as one box with its comb, the comb at its left: rows, their middle and the
  // gap between parts count it, in a group too (a branch as wide as its widest comb and step).
  const lead = (id: string) => combWidth(graph, id)
  const columns = (group: string) => inGroups[group].map(line => Math.max(0, ...line.map(lead)) + STEP_W)
  const size = (id: string) => {
    const kind = kindOf(graph, id)
    if (kind === 'group') {
      const widths = columns(id)
      const down = Math.max(1, ...inGroups[id].map(line => line.length))
      return {
        w:
          Math.max(
            STEP_W,
            widths.reduce((sum, one) => sum + one, 0),
          ) +
          (Math.max(1, widths.length) - 1) * GAP +
          2 * GROUP_PAD,
        h: GROUP_HEAD + 2 * FAN + down * STEP_H + (down - 1) * LINK,
      }
    }
    return kind === 'step' || id === CHECKS ? { w: lead(id) + STEP_W, h: STEP_H } : { w: 160, h: 40 }
  }
  const places: Record<string, Place> = {}
  let y = 0
  // A row of more than ROW parts not joined yet goes on under itself: the drawing stays narrow enough to be seen whole. (A row
  // the start leads to stays one: its parts run side by side.)
  const lines = rows.flatMap((row, at) =>
    at < below
      ? [row]
      : Array.from({ length: Math.ceil(row.length / ROW) }, (_, n) => row.slice(n * ROW, (n + 1) * ROW)),
  )
  for (const row of lines) {
    const sizes = row.map(size)
    const width = sizes.reduce((sum, one) => sum + one.w, 0) + GAP * (row.length - 1)
    // Centred on its parts' own span: the first part's comb hangs out to its left, so a step keeps its column with one or
    // without (the others' combs take their room between parts).
    let x = -(width - lead(row[0])) / 2 - lead(row[0])
    row.forEach((id, at) => {
      // (The step itself at its box's right: its comb is placed from it, below.)
      places[id] = { x: x + lead(id), y, w: sizes[at].w - lead(id), h: sizes[at].h }
      x += sizes[at].w + GAP
    })
    y += Math.max(...sizes.map(one => one.h)) + 28
  }
  // A group's branches side by side in it, each one's steps one under another (where React Flow draws a child: from its group's corner).
  for (const group of graph.groups) {
    const widths = columns(group.id)
    inGroups[group.id].forEach((line, across) =>
      line.forEach(
        (id, down) =>
          (places[id] = {
            x: GROUP_PAD + widths.slice(0, across + 1).reduce((sum, one) => sum + one, 0) + across * GAP - STEP_W,
            y: GROUP_HEAD + FAN + down * (STEP_H + LINK),
            w: STEP_W,
            h: STEP_H,
          }),
      ),
    )
  }
  // (A step of a group that is not drawn has no place: it is not on the board.)
  // shortcut: a group keeps the size the board gives it, so its steps move only a little inside it; size a group by its steps'
  // places if people want to arrange inside one.
  for (const one of [...graph.steps, ...graph.groups, ...graph.ends])
    if (one.pos && places[one.id]) places[one.id] = { ...places[one.id], ...roomy(graph, one.id, one.pos) }
  placeCombs(graph, places)
  if (places[CHECKS]) checksOverEnds(graph, places)
  return places
}

/** A group's step with a comb keeps the comb's room on its left inside the group: React Flow keeps a group's child inside
 * it, so a comb pushed past the group's edge would be drawn over its step. */
function roomy(graph: RecipeGraph, id: string, pos: Pos | null): Pos | null {
  const room = stepOf(graph, id)?.group ? combWidth(graph, id) : 0
  return pos && room ? { ...pos, x: Math.max(pos.x, GROUP_PAD + room) } : pos
}

/** How wide a step's comb is; 0 with nothing attached. */
function combWidth(graph: RecipeGraph, id: string): number {
  const tried = attachedOf(graph, id)
  return tried ? combSize(tried.most, tried.rounds).w : 0
}

/** Each comb left of its step, touching it, centred on its middle - after a dragged step's place, so the comb goes with it (a
 * group's step's: from its group's corner, as the step's). */
function placeCombs(graph: RecipeGraph, places: Record<string, Place>) {
  for (const step of graph.steps) {
    const tried = attachedOf(graph, step.id)
    const at = places[step.id]
    if (!tried || !at) continue
    const { w, h } = combSize(tried.most, tried.rounds)
    places[combId(step.id)] = { x: at.x - w, y: at.y + STEP_H / 2 - h / 2, w, h }
  }
}

/**
 * k-sira-016: the Checks step's row is the ends' - they go one row down - so the drawing reads last step(s) → Checks → end(s).
 * Derived as it is drawn: a recipe saved before (its ends where they were laid, or dragged) is drawn so too, nothing stored.
 * With no end joined, what is not joined yet (an end, steps that go round) has the bottom row: the Checks step the row over it.
 */
function checksBeforeEnds(graph: RecipeGraph, depth: Record<string, number>, tops: string[]) {
  const ends = graph.ends.filter(end => depth[end.id] !== undefined)
  // k-tahta-ust-uste: under its last part(s) (`checksPlace`) it was drawn on that bottom row.
  if (!ends.length && tops.some(id => depth[id] === undefined)) depth[CHECKS] = Math.max(...Object.values(depth)) + 1
  if (!ends.length) return
  depth[CHECKS] = Math.min(...ends.map(end => depth[end.id]))
  for (const end of ends) depth[end.id] += 1
}

/** Where an end was dragged (its place kept, `pos`), the Checks step goes over the ends, in the middle of them. */
function checksOverEnds(graph: RecipeGraph, places: Record<string, Place>) {
  if (!graph.ends.some(end => end.pos)) return
  const ends = graph.ends.map(end => places[end.id]).filter(Boolean)
  const [left, right] = [Math.min(...ends.map(one => one.x)), Math.max(...ends.map(one => one.x + one.w))]
  places[CHECKS] = {
    x: (left + right) / 2 - STEP_W / 2,
    y: Math.min(...ends.map(one => one.y)) - STEP_H - 28,
    w: STEP_W,
    h: STEP_H,
  }
}

export type Checks = NonNullable<RecipeGraph['checks']>
/** S5c (plan decision 16): the recipe's locked Checks step - no part of the graph, drawn between its last step(s) and its end(s) (k-sira-016: KOLONİ checks before Ready for you), never removed. Its choice is the graph's `checks`. */
export const CHECKS = 'checks:end'
/** What the Checks step may check, each with what it means, in the panel's order. */
export const CHECK_PARTS: [part: Exclude<keyof Checks, 'fix_rounds'>, name: string, said: string][] = [
  ['tests', 'Tests', 'the project’s tests on the work'],
  ['review', 'Review', 'a Reviewer reads a big or security-touching change'],
  ['docs', 'Docs', 'links, headings, the sections you asked for'],
  ['diagram', 'Diagrams', 'parses, every edge reaches a shape'],
  ['data', 'Data', 'CSV rows, notebook cells'],
  ['slides', 'Slides', 'empty slides, notes'],
  ['ui', 'Pages', 'a changed page at phone, tablet and desktop widths, in KOLONİ’s browser'],
  ['config', 'Config', 'JSON, YAML and TOML parse; package.json, pyproject.toml, workflows, Compose'],
  ['scripts', 'Scripts', 'shell and PowerShell scripts parse - read, never run'],
  ['style', 'Code style and types', 'the project’s own ruff, eslint, tsc, mypy - asked before one runs unasked'],
]
/** "Set for this recipe" as it starts: Settings' usual Test and review for code. */
export const ownChecks = (): Checks => ({
  tests: true,
  review: true,
  docs: false,
  diagram: false,
  data: false,
  slides: false,
  ui: false,
  config: true,
  scripts: true,
  style: true,
  fix_rounds: null,
})

/** The Checks step's choice: set for the recipe, or - null - following Settings (no `checks` kept, as the server keeps it). */
export function setChecks(graph: RecipeGraph, checks: Checks | null): RecipeGraph {
  if (checks) return { ...graph, checks }
  const rest = { ...graph }
  delete rest.checks
  return rest
}

/** The Checks step's line: "follows Settings", or what it checks and its rounds ("Docs · Review · rounds 2", "nothing · check only"). */
export function checksLine(checks: Checks | null | undefined): string {
  if (!checks) return 'follows Settings'
  const on = CHECK_PARTS.filter(([part]) => checks[part]).map(([, name]) => name)
  return `${on.join(' · ') || 'nothing'} · ${ROUNDS_SAID[String(checks.fix_rounds)] ?? `rounds ${checks.fix_rounds}`}`
}

/** The Checks step's Fix rounds, said: Settings' (null), until it passes (k-canli-016), check only (0); else "rounds N". */
const ROUNDS_SAID: Record<string, string> = {
  null: 'Settings’ rounds',
  undefined: 'Settings’ rounds',
  until: 'until it passes',
  0: 'check only',
}

/** The recipe panel's Fix rounds as chosen: "" Settings' (null), "until", else a number. */
export const roundsChosen = (value: string): Checks['fix_rounds'] =>
  value === '' ? null : value === 'until' ? 'until' : Number(value)

/** The parts the Checks step is joined to: each an arrow leads from to an end; with none yet, each no arrow leaves (the start, on an empty board). */
export function lastParts(graph: RecipeGraph): string[] {
  const ends = new Set(graph.ends.map(end => end.id))
  const toEnd = [...new Set(graph.arrows.filter(arrow => ends.has(arrow.to)).map(arrow => arrow.from))]
  if (toEnd.length) return toEnd
  const tops = [...graph.steps.filter(step => !step.group).map(step => step.id), ...graph.groups.map(group => group.id)]
  const tails = tops.filter(id => !graph.arrows.some(arrow => arrow.from === id))
  return tails.length ? tails : [START]
}

/**
 * The board's places with the Checks step: before the recipe's end(s) - its own row, the ends under it (`layout`'s `checks`) - or,
 * with no end and nothing not joined yet, under its last part(s).
 */
export function boardPlaces(graph: RecipeGraph): Record<string, Place> {
  const laid = layout(graph, true)
  return laid[CHECKS] ? laid : { ...laid, [CHECKS]: checksPlace(graph, laid) }
}

/** The ends the Checks step leads to: each an arrow reaches (one not joined yet is drawn alone). */
export const checkedEnds = (graph: RecipeGraph): string[] =>
  graph.ends.filter(end => graph.arrows.some(arrow => arrow.to === end.id)).map(end => end.id)

/** Where the Checks step is drawn with no end and nothing not joined on the board: under its last part(s), below every part. */
export function checksPlace(graph: RecipeGraph, places: Record<string, Place>): Place {
  const last = lastParts(graph)
    .map(id => places[id])
    .filter(Boolean)
  const x = last.length ? Math.min(...last.map(one => one.x)) : 0
  // k-tahta-ust-uste: under its last part(s) alone, it was drawn on a part lower than them (a side branch on to one).
  const parts = [
    START,
    ...graph.steps.filter(step => !step.group).map(step => step.id),
    ...graph.groups.map(group => group.id),
  ]
  const y = Math.max(...parts.map(id => places[id].y + places[id].h)) + 28
  return { x, y, w: STEP_W, h: STEP_H }
}

/** What the board keeps in view: every part, the Checks step and each comb outside a group (a group's are inside it). */
export function boardBounds(graph: RecipeGraph, places: Record<string, Place>) {
  const ids = [
    START,
    ...graph.steps.filter(step => !step.group).map(step => step.id),
    ...graph.groups.map(group => group.id),
    ...graph.ends.map(end => end.id),
    CHECKS,
    ...graph.steps.filter(step => !step.group && places[combId(step.id)]).map(step => combId(step.id)),
  ].filter(id => places[id])
  return {
    ids,
    // (What refits the view: the parts, and each comb's size - more candidates or rounds make it bigger.)
    key: ids.map(id => (id.startsWith('comb:') ? `${id}:${places[id].w}x${places[id].h}` : id)).join(' '),
    left: Math.min(...ids.map(id => places[id].x)),
    right: Math.max(...ids.map(id => places[id].x + places[id].w)) + (drawnLoops(graph).length ? LOOP_ROOM : 0),
    top: Math.min(...ids.map(id => places[id].y)),
    bottom: Math.max(...ids.map(id => places[id].y + places[id].h)),
  }
}

/** The loops drawn as curves right of the parts: every one but an Evolve's own, which is its comb. (A plain step's stored loop
 * to itself, from an old or drafted graph, is drawn: its panel lists it to be taken off.) */
export const drawnLoops = (graph: RecipeGraph) =>
  graph.loops.filter(loop => !(loop.from === loop.to && attachedOf(graph, loop.from)?.kind === 'evolve'))

/** A connection let go on the board: an arrow, from the right side a loop back (only to a part on the way there), from a comb's
 * knob its Candidates or Evolve moved onto that step. Anything else, the graph as it was. */
export function joined(graph: RecipeGraph, from: string, to: string, handle: string | null): RecipeGraph {
  if (handle === 'attach-out') {
    const step = combStep(from)
    return step ? moveAttached(graph, step, to) : graph
  }
  if (handle !== 'loop-out') return connect(graph, from, to)
  return loopTargets(graph, from).includes(to) ? setLoop(graph, from, to) : graph
}

/** Whether a knob's drop may end on that step: one that takes what is attached, asked with it taken off where it is. */
export function takesDrop(graph: RecipeGraph, from: string, to: string): boolean {
  const step = combStep(from)
  const was = step ? attachedOf(graph, step) : null
  return !!step && !!was && step !== to && attachWhy(detach(graph, step), to, was.kind) === null
}
