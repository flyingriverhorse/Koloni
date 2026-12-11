import type { GraphEdge } from './deriveGraph'

/**
 * A frame's work lines: from its door into its first agents, then from each pass on to the next (`open`: whether an agent is
 * at work). None into an Evolve's first round from the door, nor from one of its rounds to the next (`evolve`: whether the
 * step at a pass's place is one): its spine stands for them (`evolveSpine` - the owner's, 11 Dec: a line from each pick to
 * each later Coder down the frame's left, too many to read).
 */
export function workForks(
  frame: string,
  { roots, heads, passes }: { roots: string[]; heads: string[]; passes: { at: number; agents: string[] }[] },
  open: (id: string) => boolean,
  edges: GraphEdge[],
  evolve: (at: number) => boolean,
) {
  const at = (id: string) => `agent:${id}`
  // From each of `from` to the first of `to`, and from the first of `from` to each of `to`: one fork, one join.
  const fork = (from: string[], to: string[]) => {
    for (const [source, target] of [...to.map(t => [from[0], t]), ...from.slice(1).map(s => [s, to[0]])])
      edges.push({ id: `work:${source}>${target}`, source, target, active: open(target.slice(6)), work: true })
  }
  if (heads.length) fork([frame], heads.map(at))
  else if (!passes.length) fork([frame], roots.map(at))
  else if (!evolve(passes[0].at)) fork([frame], passes[0].agents.map(at))
  let before = heads.length ? { at: -1, agents: heads } : null
  for (const pass of passes) {
    if (before && onTo(before, pass, evolve)) fork(before.agents.map(at), pass.agents.map(at))
    before = pass
  }
}

/**
 * Whether the work goes on from one pass to the next by a fork: on, and from a round of a loop to itself to its next
 * (K-evrim's candidates) - never back, as a review's loop, nor into a pass off its strip, nor between an Evolve's rounds.
 */
const onTo = (before: { at: number }, pass: { at: number }, evolve: (at: number) => boolean) =>
  pass.at >= before.at && pass.at >= 0 && !(pass.at === before.at && evolve(pass.at))
