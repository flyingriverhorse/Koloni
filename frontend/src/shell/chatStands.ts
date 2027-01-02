import { AGENT_STATUS, titleOf } from '../agents/agentStatus'
import type { Board, ListedConversation } from '../api/types'
import { count } from '../board/columns'
import { limitSaid, standingOf, waitsUncarded } from '../board/waiting'
import { TERMINAL } from '../state/applyEvent'
import type { Stands } from '../ready/cells'
import { type ReadyItem, kindWord } from '../ready/ready'
import { ranOn } from './modelName'

type BoardConversation = Board['conversations'][number]

/** The states a chat's cell takes on the Chats page (0.1.10): Ready's meanings - idle is the empty cell. */
export type ChatStands = Exclude<Stands, 'proposed'>

/** Each state in words: its cell's label. */
export const CHAT_WORD: Record<ChatStands, string> = {
  done: 'done',
  running: 'at work',
  yours: 'waits for your word',
  stuck: 'stuck',
  queued: 'idle',
}

/** How a chat stands: its cell, its line's first words, the rest of the line, and the few words a cell of the comb has
 *  room for. */
export type ChatSaid = [stands: ChatStands, lead: string, rest: string, word: string]

/** A question its Orchestrator wrote in a message, which has no card. */
export const ASKS_YOU = `${titleOf('Lead')} asks you`

/** What its last turn ran with: its agents, its model, its tokens where they are known. */
const ranOf = (turn: BoardConversation['turn']) =>
  turn
    ? [
        count(turn.agents, 'agent'),
        ranOn(turn.provider_name, turn.model_id),
        turn.tokens != null && `${turn.tokens.toLocaleString('en-US')} tokens`,
      ]
    : []

const line = (...parts: (string | false | null | undefined)[]) => parts.filter(Boolean).join(' · ')

/** A turn that ended, by how: done, stuck, or stopped (an empty cell). */
const ENDED: Partial<Record<string, [stands: ChatStands, lead: string, word: string]>> = {
  completed: ['done', 'Done', 'Done'],
  failed: ['stuck', 'Stuck: its last answer failed', 'Last answer failed'],
  interrupted: ['stuck', 'Stuck: its last answer was interrupted', 'Last answer interrupted'],
  cancelled: ['queued', 'Stopped', 'Stopped'],
}

/** An agent's state that asks something of you: the Work page lists what of it waits. */
const ASKS = new Set<string>(['waiting_approval', 'proposed'])

/** Its agents at work, each with how it stands ("Coder working, Reviewer waiting") - not one the Board, read before
 *  your answer, still has asking you -, the branches they work on, and what its turn runs with. */
function atWork(on: BoardConversation): ChatSaid {
  const agents = on.agents.filter(agent => !ASKS.has(agent.status))
  const names = agents.map(agent => titleOf(agent.name || agent.role))
  const who = agents.map((agent, at) => `${names[at]} ${AGENT_STATUS[agent.status][0]}`)
  const branches = [...new Set(on.agents.flatMap(agent => (agent.copy?.branch ? [agent.copy.branch] : [])))]
  const where = branches.length > 0 && `branch ${branches.join(', ')}`
  return ['running', who.join(', ') || 'At work', line(where, ...ranOf(on.turn)), names.join(', ') || 'At work']
}

/** How it goes on, what waits left out (`standingOf` past its first question): at work, or how its last turn ended. */
const goingOn = (on: BoardConversation) =>
  on.agents.length > 0 || (on.turn && !TERMINAL.has(on.turn.status)) ? 'working' : (on.turn?.status ?? null)

/** How it stands as the Board says it (`standingOf`) - for a chat whose cards are read (`read`), what waits left out:
 *  the Work page lists that, but not what no card says. A row's line and the filter under the comb both go by it. */
export function standingFor(on: BoardConversation | undefined, read: boolean) {
  const board = standingOf(on)
  return board === 'waits' && read && on && !waitsUncarded(on) ? goingOn(on) : board
}

/** What waits, in a cell's words: an agent's work to take in is finished work. */
const waitWord = (item: ReadyItem) =>
  item.row.kind === 'ready' || item.row.what === 'merge' ? 'Finished work' : kindWord(item)

/** What the Board alone says waits: the question of a message in its words, work at a plan's limit, or that it does. */
function waitsSaid({ asked, at_limit }: BoardConversation): ChatSaid {
  if (asked) return ['yours', ASKS_YOU, `“${asked.words}”`, ASKS_YOU]
  if (at_limit && !at_limit.at) return ['yours', ...limitSaid(at_limit), 'At its plan’s limit']
  return ['yours', 'Waits for your word', '', 'Waits for you']
}

const joined = (words: string[]) => [...new Set(words)].join(', ')

/**
 * How a chat stands, as its cell and one line say it on the Chats page (0.1.10): what waits for your word in it - the
 * Work page's own rows of it (`mine`), the rail's badge counts each, else what the Board says waits there -, what is at
 * work, a last turn stuck (or its To-do task blocked), done, stopped, or no turn yet. `read`: its cards are
 * read - what they do not list does not wait, whatever the Board, read before a decision, still says. Null: the Board
 * has no row of it yet - nothing is said.
 */
export function chatStands(
  on: BoardConversation | undefined,
  mine: ReadyItem[],
  task: ListedConversation['backlog_task'] = null,
  read = false,
): ChatSaid | null {
  if (mine.length > 0) {
    const lead = mine.length === 1 ? 'Waits for your word' : `${mine.length} wait for your word`
    return ['yours', lead, joined(mine.map(kindWord)), joined(mine.map(waitWord))]
  }
  if (!on) return null
  const standing = standingFor(on, read)
  if (standing === 'waits') return waitsSaid(on)
  if (standing === 'working') return atWork(on)
  if (on.at_limit?.at) {
    const [lead, why] = limitSaid(on.at_limit)
    return ['queued', lead, why, lead]
  }
  const ended = standing ? ENDED[standing] : undefined
  const ran = line(...ranOf(on.turn))
  if (task?.status === 'blocked' && ended?.[0] !== 'stuck')
    return ['stuck', 'Stuck: its To-do task is blocked', ran, 'To-do task blocked']
  // herdr's "done, not seen": its last turn ended after you last had it on screen.
  if (!ended) return ['queued', 'No answer yet', '', 'No answer yet']
  const [stands, lead, word] = ended
  return on.unseen ? [stands, `${lead} · ${NOT_SEEN}`, ran, `${word}, ${NOT_SEEN}`] : [stands, lead, ran, word]
}

/** What a chat whose last turn ended out of sight says, after how it ended: opening it makes it seen. */
const NOT_SEEN = 'not seen'
