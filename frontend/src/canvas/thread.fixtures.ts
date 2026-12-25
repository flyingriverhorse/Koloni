// Records of a topic with several turns, shared by the canvas's tests.
import { agent, convState, fileChange, run, topic, userMessage } from '../test-fixtures'
import type { ConvState } from '../state/applyEvent'
import { when } from './turns'

/** The time the message of turn n (from 1) was sent, as the screen says it: 10:01, 10:02, … */
export const sentAt = (n: number) => when(`2026-10-05T10:0${n}:00Z`)

/**
 * A topic of so many turns (t1, t2, …), each with a lead and a Coder that goes on from the
 * Coder of the turn before; and one turn of another topic (other).
 */
export function topicOf(turns: number): ConvState {
  const ids = Array.from({ length: turns }, (_, n) => `t${n + 1}`)
  return convState({
    topics: [topic('ta', 'Fix the greeting'), topic('tb', 'Write the docs')],
    runs: [...ids.map(id => run(id, 'completed', { topic_id: 'ta' })), run('other', 'completed', { topic_id: 'tb' })],
    messages: [
      ...ids.map((id, n) => ({
        ...userMessage(id, `message ${n + 1}\nmore of it`),
        created_at: `2026-10-05T10:0${n + 1}:00Z`,
      })),
      userMessage('other', 'Write the docs'),
    ],
    agents: [
      ...ids.flatMap((id, n) => [
        agent(id, 'completed', { continues_id: n ? ids[n - 1] : null }),
        agent(id, 'completed', {
          id: `coder-${id}`,
          parent_agent_id: id,
          role_name: 'Coder',
          depth: 1,
          task: `task ${n + 1}`,
          report: `report ${n + 1}`,
          continues_id: n ? `coder-${ids[n - 1]}` : null,
        }),
      ]),
      agent('other', 'completed'),
    ],
    fileChanges: [fileChange('f1', 't1', { agent_id: 'coder-t1' })],
  })
}

const at = (s: number) => new Date(Date.parse('2026-10-05T10:00:00Z') + s * 1000).toISOString()

/**
 * One request (0.2.3): your message `a` at 0 s; its answer (2-20 s) opens a Coder (to 60 s) and a Tester (to 120 s) and
 * ends; each one's report wakes an answer, `w1` (60-80 s) and `w2` (120-140 s). As it stands `until` that second: what
 * has not begun is not there, what has not ended is at work.
 */
export function requestOf(until = 999): ConvState {
  const ends = (s: number) => (s <= until ? { ended_at: at(s) } : {})
  const status = (s: number) => (s <= until ? 'completed' : 'running')
  const answer = (id: string, from: number, to: number, over: Parameters<typeof run>[2] = {}) => ({
    run: run(id, status(to), { created_at: at(from), started_at: at(from), ...ends(to), ...over }),
    lead: agent(id, status(to), { created_at: at(from), started_at: at(from), ...ends(to) }),
  })
  const woken = { woken: true, by_user: false, woken_by: 'a' }
  const answers = [answer('a', 2, 20), answer('w1', 60, 80, woken), answer('w2', 120, 140, woken)]
  const there = answers.filter(one => one.run.created_at <= at(until))
  const sub = (id: string, name: string, to: number) =>
    agent('a', status(to), {
      id,
      name,
      role_name: name,
      parent_agent_id: 'a',
      depth: 1,
      created_at: at(10),
      started_at: at(10),
      ...ends(to),
    })
  const report = (runId: string, from: string, s: number) => ({
    ...userMessage(runId, `${from} is done`),
    id: `report-${from}`,
    role: 'agent' as const,
    agent_id: runId,
    from_agent_id: from,
    created_at: at(s),
  })
  return convState({
    runs: there.map(one => one.run),
    messages: [
      { ...userMessage('a', 'build it and test it'), created_at: at(0) },
      ...(until >= 60 ? [report('w1', 'coder', 60)] : []),
      ...(until >= 120 ? [report('w2', 'tester', 120)] : []),
    ],
    agents: [
      there[0].lead,
      sub('coder', 'Coder', 60),
      sub('tester', 'Tester', 120),
      ...there.slice(1).map(o => o.lead),
    ],
  })
}

/** One request of `n` answers (r0, r1, …), each after the first woken by the Coder of the one before; the last is at work. */
export function chainOf(n: number): ConvState {
  const ids = Array.from({ length: n }, (_, i) => `r${i}`)
  const status = (i: number) => (i === n - 1 ? 'running' : 'completed')
  return convState({
    runs: ids.map((id, i) => run(id, status(i), i ? { woken: true, by_user: false, woken_by: ids[i - 1] } : {})),
    messages: ids.map((id, i) =>
      i
        ? {
            ...userMessage(id, 'done'),
            id: `report-${id}`,
            role: 'agent' as const,
            agent_id: id,
            from_agent_id: `coder-${ids[i - 1]}`,
          }
        : userMessage(id, 'go'),
    ),
    agents: ids.flatMap((id, i) => [
      agent(id, status(i)),
      ...(i < n - 1
        ? [agent(id, 'completed', { id: `coder-${id}`, parent_agent_id: id, role_name: 'Coder', depth: 1 })]
        : []),
    ]),
  })
}
