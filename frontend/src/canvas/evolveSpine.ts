import type { AgentData, GraphEdge, GraphNode, RoundData, TeamData } from './deriveGraph'

/**
 * An Evolve's spine (the owner's, 11 Dec): its frame reads top down, a round under the other, and says so once - one line
 * from each round down into the next one's line (`foldRounds`), out of the round's Judge, else the candidate picked, else
 * its first card. It stands for the work lines from each pick into each Coder of the next round and the door's fork into
 * the first (`workForks`). At work while the round it goes into is.
 */
export function evolveSpine(frames: GraphNode[], nodes: GraphNode[], edges: GraphEdge[]) {
  // (A turn with no Evolve: nothing to do.)
  if (!frames.length || !nodes.some(n => n.kind === 'round' && (n.data as RoundData).evolve)) return
  const byId = new Map(nodes.map(n => [n.id, n]))
  for (const frame of frames)
    for (const { rounds } of (frame.data as TeamData).columns ?? []) {
      const last = byId.get(rounds?.at(-1)?.[0] ?? '')
      if (!rounds || !(last?.data as RoundData | undefined)?.newest) continue
      for (const [n, round] of rounds.slice(1).entries()) {
        const source = outOf(rounds[n], byId)
        edges.push({
          id: `spine:${source}>${round[0]}`,
          source,
          target: round[0],
          active: atWork(round, byId),
          work: true,
        })
      }
      // (Its round at work: nothing out of it until its Judge reads it - no line into Checks yet.)
      const newest = rounds[rounds.length - 1]
      if (atWork(newest, byId))
        for (const e of edges.filter(one => newest.includes(one.source) && byId.get(one.target)?.kind === 'checks'))
          edges.splice(edges.indexOf(e), 1)
    }
}

/** Whether an agent of a round is at work. */
const atWork = (round: string[], byId: Map<string, GraphNode>) =>
  round.some(id => byId.get(id)?.kind === 'agent' && !(byId.get(id)!.data as AgentData).finished)

/** Where a round's spine leaves it: its Judge, else the candidate picked, else its first card (else its line). */
function outOf(round: string[], byId: Map<string, GraphNode>): string {
  const agents = round.filter(id => byId.get(id)?.kind === 'agent')
  return (
    round.find(id => byId.get(id)?.kind === 'judge') ??
    agents.find(id => (byId.get(id)!.data as AgentData).picked) ??
    agents[0] ??
    round[0]
  )
}

/** A column's ids by the pass of `ran` each is of (`n`, its place there), the passes none is drawn of left out. */
export function roundsOf(ids: string[], ran: { agents: string[] }[]): { ids: string[]; n: number }[] {
  const all: string[][] = ran.map(() => [])
  let k = 0
  for (const id of new Set(ids)) {
    // (An agent in two passes - opened again for its step - is of the newest: one at work is never folded away.)
    const own = ran.findLastIndex(pass => pass.agents.some(one => `agent:${one}` === id))
    if (own >= 0) k = own
    all[k]?.push(id)
  }
  return all.flatMap((round, n) => (round.length ? [{ ids: round, n }] : []))
}
