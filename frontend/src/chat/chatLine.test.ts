import { beforeEach, expect, test } from 'vitest'
import type { ConvState } from '../state/applyEvent'
import {
  agent,
  assistantMessage,
  command,
  convState,
  fileChange,
  question,
  run,
  toolCall,
  userMessage,
} from '../test-fixtures'
import {
  answerLast,
  firstLine,
  isLeadAsk,
  LATE_FAILED,
  latestOf,
  leadQuestion,
  leadQuestions,
  storedWidth,
  waitingCards,
} from './chatLine'

test('the closed chat’s line is the Lead’s answer, not KOLONİ’s line said after it', () => {
  // R178: "Tester was not opened." took the summary's place.
  const note = {
    ...assistantMessage('k', 'r', 'Tester was not opened.'),
    role: 'koloni' as const,
    agent_id: null,
  }
  const said = [userMessage('r', 'do it'), assistantMessage('m', 'r', 'All done.\nDetails'), note]
  expect(latestOf(convState({ runs: [run('r', 'completed')] }), said)).toBe('All done.')
  // (KOLONİ's line with no answer before it is still the newest.)
  expect(latestOf(convState({ runs: [run('r', 'failed')] }), [said[0], note])).toBe('Tester was not opened.')
  const go = userMessage('r', 'Go ahead: carry out the approved plan below.\n\nThe approved plan:\nAdd it')
  expect(latestOf(convState({ runs: [run('r', 'failed')] }), [go])).toBe('Approved the plan')
  // (B-205: nor KOLONİ's line under it on where the work is.)
  const landed = {
    ...assistantMessage('l', 'r', 'In the project: a.py (+1 −0).'),
    role: 'landed' as const,
    agent_id: null,
  }
  expect(latestOf(convState({ runs: [run('r', 'completed')] }), [...said, landed])).toBe('All done.')
})

test('the closed chat’s line is the answer, not the remark after the step that kept a sentence', () => {
  const said = [assistantMessage('m', 'r', 'It greets twice.\nDetails'), assistantMessage('m2', 'r', 'I noted that.')]
  const toolCalls = [toolCall('c', 'r', 'remember', 'succeeded', '{}', { message_id: 'm' })]
  expect(latestOf(convState({ runs: [run('r', 'completed')], toolCalls }), said)).toBe('It greets twice.')
})

test('KOLONİ’s line on full tests that failed after the answer stays under it', () => {
  const answer = assistantMessage('m', 'r', 'All done.')
  const koloni = (id: string, content: string) => ({
    ...assistantMessage(id, 'r', content),
    role: 'koloni' as const,
    agent_id: null,
  })
  const late = koloni('k2', `${LATE_FAILED}\`pytest -q\` - 65 passed, 17 failed. Nothing was sent back to fix.`)
  const before = koloni('k1', 'Tester was not opened.')
  expect(answerLast([answer, before, late]).map(m => m.id)).toEqual(['k1', 'm', 'k2'])
  // ...as is the end KOLONİ put to a command the answer said it would tell of.
  const ended = koloni(
    'k3',
    'KOLONİ ended the command Coder had left in the background, and the answer it kept open: …',
  )
  expect(answerLast([answer, before, ended]).map(m => m.id)).toEqual(['k1', 'm', 'k3'])
})

test('latestOf ignores checked', () => {
  const said = [userMessage('r', 'do it'), assistantMessage('m', 'r', 'All done.')]
  const checked = {
    ...assistantMessage('k', 'r', '✓ Tests passed: pytest -q'),
    role: 'checked' as const,
    agent_id: null,
  }
  expect(latestOf(convState({ runs: [run('r', 'completed')] }), [...said, checked])).toBe('All done.')
})

test('the closed chat’s line says what the Orchestrator asks while it asks, before who else is at work', () => {
  const asked = 'Should mean() of an empty list raise ZeroDivisionError, or return 0?'
  const conv = convState({
    runs: [run('r', 'waiting_approval')],
    agents: [
      agent('r', 'waiting'),
      agent('r', 'running', { id: 'k', parent_agent_id: 'r', role_name: 'Coder', depth: 1 }),
    ],
    questions: [question('q', 'r', { question: `${asked}\nstats.py calls it.` })],
  })
  const said = [userMessage('r', 'fix mean'), assistantMessage('m', 'r', 'One thing first.')]
  expect(latestOf(conv, said)).toBe(`Orchestrator asks: ${asked}`)
  // KOLONİ's own card about one of its calls is not its question; answered, it asks nothing.
  for (const over of [{ leave: true }, { status: 'answered' as const }]) {
    expect(latestOf({ ...conv, questions: [{ ...conv.questions[0], ...over }] }, said)).toBe('Coder is working')
  }
})

beforeEach(() => localStorage.clear())

const at = run('r', 'waiting_approval')
// (A file a kept copy holds - B-156: one that holds none is no copy to take in.)
const held = {
  path: 'a.py',
  kind: 'changed',
  state: 'refused',
  whole: true,
  diff: null,
  additions: null,
  deletions: null,
  note: null,
} as ConvState['merges'][number]['files'][number]
// (Only what the count reads of each record: its status, and a merge's files.)
const records = <T>(...statuses: string[]) =>
  statuses.map((status, i) => ({ id: `x${i}`, run_id: 'r', agent_id: 'r', status, files: [] }) as T)
/** A copy kept for Take in. */
const copy = { ...records<ConvState['merges'][number]>('interrupted')[0], kept_in: 'C:/copies/x', files: [held] }

test('every card that waits for the user is counted, of every kind, and nothing that does not wait', () => {
  const none = convState({ runs: [at], agents: [agent('r', 'waiting')] })
  expect(waitingCards(none)).toBe(0)
  const rest = { runs: [run('r', 'completed')], agents: [] }
  const each: [Partial<ConvState>, number][] = [
    [{ questions: [question('q', 'r'), question('a', 'r', { status: 'answered' })] }, 1],
    // (0.2.1: a command never waits on a card - an old chat's "proposed" one is no card)
    [{ commands: [command('k', 'r', { status: 'proposed' }), command('d', 'r', { status: 'exited' })] }, 0],
    // (0.2.1: no card asks before an agent opens - one about to open waits for its place)
    [
      {
        agents: [
          agent('r', 'waiting'),
          agent('r', 'queued', { id: 'kid', depth: 1 }),
          agent('r', 'rejected', { id: 'no', depth: 1 }),
        ],
      },
      0,
    ],
    // (0.2.1's k-ag-kartsiz: a web request no longer waits - an old one left proposed holds nothing)
    [{ webRequests: records<ConvState['webRequests'][number]>('proposed', 'approved') }, 0],
    [
      {
        fileChanges: [
          fileChange('f', 'r', { status: 'proposed' }),
          fileChange('g', 'r', { status: 'applied' }),
          fileChange('h', 'r', { status: 'in_copy' }),
        ],
      },
      0,
    ],
    // (work to take in waits once its chat is at rest)
    [{ merges: [copy] }, 0],
    [{ ...rest, merges: [copy, ...records<ConvState['merges'][number]>('applied', 'interrupted')] }, 1],
    // K-bekleyenler: one count with Ready for you's - a question asked again does not wait.
    [
      {
        questions: [
          question('s', 'r', { status: 'superseded', answer: 'Go on' }),
          question('c', 'r', { status: 'cancelled' }),
        ],
      },
      0,
    ],
    [
      {
        runs: [
          at,
          run('p', 'completed', {
            plan_turn: true,
            plan: { text: 'x', status: 'proposed', model_id: null, strongest: false },
          }),
          run('d', 'completed', {
            plan_turn: true,
            plan: { text: 'x', status: 'approved', model_id: null, strongest: false },
          }),
          // only the newest turn's plan can still be approved: an older one waits for nothing
          run('q', 'completed', {
            plan_turn: true,
            plan: { text: 'x', status: 'proposed', model_id: null, strongest: false },
          }),
        ],
      },
      1,
    ],
  ]
  for (const [over, count] of each) expect(waitingCards({ ...none, ...over }), Object.keys(over)[0]).toBe(count)
  // (Together, a later case's key takes an earlier one's place: the questions are those that wait for nothing, and an
  // answer is at work.)
  expect(waitingCards(Object.assign({ ...none }, ...each.map(([over]) => over)))).toBe(1)
})

test('a width kept out of range starts at 420', () => {
  for (const kept of ['NaN', '200', '339', '761', '', '-1', 'wide']) {
    localStorage.setItem('koloni-chat-width', kept)
    expect(storedWidth(), kept).toBe(420)
  }
  localStorage.setItem('koloni-chat-width', '500')
  expect(storedWidth()).toBe(500)
  localStorage.removeItem('koloni-chat-width')
  expect(storedWidth()).toBe(420)
})

test('leadQuestions lists the Orchestrator’s open questions in order; leadQuestion is the first', () => {
  const conv = convState({
    runs: [run('r', 'waiting_approval')],
    agents: [agent('r'), agent('r', 'running', { id: 'k', depth: 1, parent_agent_id: 'r' })],
    questions: [
      question('a', 'r', { question: 'First?' }),
      question('done', 'r', { status: 'answered', answer: 'yes' }),
      question('koloni', 'r', { leave: true, question: 'Allow?', options: ['Allow', 'Deny'] }),
      question('sub', 'r', { agent_id: 'k' }),
      question('b', 'r', { question: 'Second?' }),
    ],
  })
  expect(leadQuestions(conv).map(q => q.id)).toEqual(['a', 'b'])
  expect(leadQuestion(conv)?.id).toBe('a')
  // In its turn, its own question - asked or answered - is the Orchestrator's; KOLONİ's card and a sub-agent's are not.
  expect(conv.questions.filter(q => isLeadAsk(conv, q)).map(q => q.id)).toEqual(['a', 'done', 'b'])
})

test('one line of a longer text is shown without the marks of bold words and headings', () => {
  expect(firstLine('\n**Two** ways: 2 ** 3, `a`.\nmore')).toBe('Two ways: 2 ** 3, `a`.')
  expect(firstLine('## Which one?')).toBe('Which one?')
})
