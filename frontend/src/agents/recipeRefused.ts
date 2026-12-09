import { ApiError } from '../api/client'
import type { RecipeGraph } from '../api/types'

/** A refused save, read: `at` what is said at a part, `whole` what is said of the recipe as a whole. */
export function refusedOf(err: unknown, drawn: RecipeGraph) {
  // The server says what keeps it from running, at the part it is about: shown there. What the request's own check refused (an
  // empty name, B-108) is said in its words too - not as "graph.steps.0.name: Value error, …".
  const said =
    err instanceof ApiError && Array.isArray(err.raw)
      ? (err.raw as { at?: string | null; msg?: string; loc?: unknown[] }[])
      : []
  const plain = (msg: unknown) => {
    const words = String(msg ?? '').replace(/^Value error, /, '')
    return words.charAt(0).toUpperCase() + words.slice(1)
  }
  const raw = said.map(one => {
    const [body, graph, list, index, field] = one.loc ?? []
    if (body === 'body' && graph === 'name') return { at: null, msg: plain(one.msg) }
    const of =
      body === 'body' && graph === 'graph' && (list === 'steps' || list === 'groups')
        ? drawn[list][index as number]
        : undefined
    if (!of) return one
    // (A Who is one of four shapes, and the check says each it is not: one line for them all.)
    return {
      at: of.id,
      msg: field === 'who' ? 'Who does it is not one the board draws: choose it again' : plain(one.msg),
    }
  })
  const at = raw.filter(one => typeof one.at === 'string')
  // (Anything else the check refused is said where the request names it.)
  const whole = [
    ...new Set(
      raw
        .filter(one => !one.at)
        .map(one =>
          'at' in one ? String(one.msg) : `${(one.loc ?? []).filter(part => part !== 'body').join('.')}: ${one.msg}`,
        ),
    ),
  ]
  return { at, whole }
}

/** What a refused save says of each part, by the part's id: each thing once. */
export function byPart(at: ReturnType<typeof refusedOf>['at']) {
  const found: Record<string, string[]> = {}
  for (const one of at)
    if (!found[one.at as string]?.includes(String(one.msg))) (found[one.at as string] ??= []).push(String(one.msg))
  return found
}

export const notYet = (things: number) =>
  `It cannot run yet: ${things === 1 ? 'one part says why' : `${things} things to change, each at its part`}.`
