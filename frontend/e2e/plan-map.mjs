// What the scripted model says in plan-map.spec.ts: a plan of six steps, approved, and its work - agents that answer to
// steps, a step left out, one added, one sent back by a review, all done. Each stage waits for the spec's word: a number
// in `MAP_GATE` (`letMapOn`).
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { OUTSIDE_DIR } from './paths.mjs'

const MAP_GATE = path.join(OUTSIDE_DIR, 'plan-map-gate')

/** The walk goes on to this stage. */
export const letMapOn = stage => {
  mkdirSync(OUTSIDE_DIR, { recursive: true })
  writeFileSync(MAP_GATE, String(stage))
}

const ASKED = 'Let customers keep a delivery address, but show me a plan first'
const STEPS = [
  'Keep addresses with the customer',
  'A page to add and change them',
  'Pick one at the checkout',
  'Show it on the receipt',
  'Tests for all of it',
  'A second pair of eyes',
  'Bring over the old addresses',
]
const WHO = ['Coder', 'Coder', 'Coder', 'Coder', 'Orchestrator', 'Reviewer', 'Coder']
const AFTER = [[], [1], [1], [1], [2, 3, 4], [5], [3, 4]]
const POINTS = ['Up to five are kept', 'One can be picked at the checkout', 'The receipt shows it', 'It fits a phone']

/** The list as it stands: a letter for each step - w(aits), n(ow), d(one), o(ut). */
const list = (marks, more = {}, points = undefined) => [
  'update_plan',
  {
    steps: [...marks].map((mark, i) => ({
      id: i + 1,
      step: STEPS[i],
      status: { w: 'pending', n: 'inProgress', d: 'completed', o: 'left_out' }[mark],
      after: i === 4 && marks.length > 6 ? [7] : AFTER[i],
      who: WHO[i],
      ...more[i + 1],
    })),
    ...(points && { done_when: points }),
  },
]
const open = (role, step, task, more = {}) => ['spawn_agent', { role, task, step, background: true, ...more }]
const write = (file, lines) => ['write_file', { path: file, content: 'x = 1\n'.repeat(lines) }]
const OUT = { 2: { why: 'My account has such a page' } }
const SENT_BACK = { ...OUT, 4: { why: 'the review found two things' } }

/** The Orchestrator's, a step after the other: the stage it waits for, and its calls. */
const WORK = [
  [
    0,
    [
      list(
        'wwwwww',
        {},
        POINTS.map(point => ({ point, met: false })),
      ),
    ],
  ],
  [1, [list('nwwwww'), open('Coder', 1, 'Keep up to five addresses (map 1)', { background: false })]],
  [
    1,
    [
      list('dnnnww'),
      open('Coder', 2, 'A page for the addresses (map 2)'),
      open('Coder', 3, 'Pick an address at the checkout (map 3)'),
      open('Coder', 4, 'The address on the receipt (map 4)'),
    ],
  ],
  [3, [list('dondwww', OUT)]],
  [3, [['ask_user', { question: 'May a guest keep an address?', options: ['Yes', 'No'] }]]],
  [3, [['message_agent', { to: 'Coder 2', message: 'Yes, a guest may.' }]]],
  [4, [list('doddwwn', OUT)]],
  [4, [list('doddnwd', OUT)]],
  [4, [list('dodddnd', OUT), open('Reviewer', 6, 'Read all of it (map 6)', { background: false })]],
  [
    4,
    [list('dodndwd', SENT_BACK), open('Coder', 4, 'Mend what the review found (map 8)', { findings_from: 'Reviewer' })],
  ],
  [
    6,
    [
      list('dodddnd', OUT),
      ['message_agent', { to: 'Reviewer', message: 'Both are mended: read it once more.', step: 6 }],
    ],
  ],
  [
    6,
    [
      list('doddddd', OUT, [
        { point: POINTS[0], met: true, shown_by: '5 tests' },
        { point: POINTS[1], met: true, shown_by: '4 tests' },
        { point: POINTS[2], met: true, shown_by: '4 tests' },
        { point: POINTS[3], met: false, shown_by: 'not tried on a phone' },
      ]),
    ],
  ],
]
/** An agent's, by the number in its task: the stage it waits for, its calls, and its report. */
const AGENTS = {
  1: [0, [write('addresses.py', 142)], 'Up to five addresses are kept.'],
  2: [2, [], 'My account has a page for addresses already.'],
  3: [
    2,
    [['ask_user', { question: 'May a guest keep one?', options: ['Yes', 'No'] }], write('checkout.py', 58)],
    'One can be picked.',
  ],
  // (It opens one of its own.)
  4: [
    2,
    [
      write('receipt.py', 12),
      write('receipt.html', 9),
      ['spawn_agent', { role: 'Tester', task: 'Try the receipt (map 9)', background: false }],
    ],
    'The receipt shows it.',
  ],
  6: [
    0,
    [],
    'Two things on the receipt.\n\n## Findings\n- a long street is cut | kind: code | role: Coder\n- the city is missing | kind: code | role: Coder',
  ],
  9: [0, [], 'The receipt holds.'],
  8: [5, [write('receipt.py', 19)], 'Both are mended.'],
}

/** A plan of so many pages that wait for nothing between them, and one who tries all of them; approved, a Coder is at work
 *  on each till stage 2. */
export const PAGES = count => `Plan ${count} pages for my shop, each by itself, and somebody who tries them`
function pages(words, taken) {
  const asked = words.findLastIndex(text => /^Plan \d pages for my shop/.test(text))
  if (asked < 0) return null
  const count = Number(words[asked][5])
  const all = Array.from({ length: count }, (_, i) => i + 1)
  const titles = [
    ...all.map(n => `Write page ${n} of the shop`),
    'Try all the pages, their links and their words on a phone',
  ]
  const steps = status =>
    titles.map((step, i) => ({
      id: i + 1,
      step,
      status: i < count ? status : 'pending',
      after: i < count ? [] : all,
      who: i < count ? 'Coder' : 'Reviewer',
    }))
  const go = words.findLastIndex(text => text.startsWith('Go ahead: carry out') && text.includes(titles[0]))
  if (go >= 0)
    return taken(go)
      ? 'The pages are being written.'
      : [['update_plan', { steps: steps('inProgress') }], ...all.map(n => open('Coder', n, `Page ${n} (map 2)`))]
  const plan = titles.map((title, i) => `${i + 1}. ${title}`).join('\n')
  return taken(asked)
    ? 'The plan is on its card.'
    : [
        ['update_plan', { steps: steps('pending') }],
        ['agree_first', { way: 'plan', plan }],
      ]
}

/** Where this conversation stands in the walk: the stage it waits for, and what is done then; null: it is none of it. */
function next(messages) {
  const words = messages.map(m => (m.role === 'user' ? String(m.content) : ''))
  const taken = at => messages.slice(at).filter(m => m.tool_calls?.length).length
  const task = words.findIndex(text => /\(map \d\)/.test(text) && !text.startsWith('Message from'))
  if (task >= 0) {
    if (words.some(text => text.includes('read it once more')))
      return { stage: 0, said: 'Nothing left to change.\n\n## Findings\nnone' }
    const [stage, calls, report] = AGENTS[/\(map (\d)\)/.exec(words[task])[1]]
    const call = calls[taken(task)]
    return { stage, said: call ? [call] : report }
  }
  const beside = pages(words, taken)
  if (beside) return { stage: 0, said: beside }
  const go = words.findLastIndex(text => text.startsWith('Go ahead: carry out') && text.includes(STEPS[0]))
  if (go >= 0) {
    const [stage, calls] = WORK[taken(go)] ?? [
      0,
      'Customers can keep up to five addresses and pick one at the checkout.',
    ]
    // (Three open at once: which Coder asks is as they were named.)
    const asker = /a question for you - (.+?) asks/.exec(messages.map(m => String(m.content)).join('\n'))?.[1]
    const named = ([name, args]) => (args.to === 'Coder 2' && asker ? [name, { ...args, to: asker }] : [name, args])
    return { stage, said: typeof calls === 'string' ? calls : calls.map(named) }
  }
  const asked = words.findLastIndex(text => text === ASKED)
  if (asked < 0) return null
  const plan = STEPS.slice(0, 6).map((step, i) => `${i + 1}. ${step}`)
  return {
    stage: 0,
    said: taken(asked)
      ? 'The plan is on its card.'
      : [list('wwwwww', { 2: { step: 'An address page' } }), ['agree_first', { way: 'plan', plan: plan.join('\n') }]],
  }
}

export const planMap = messages => next(messages)?.said ?? null

/** Whether the walk is not let on to this step yet. */
export function planMapHolds(messages) {
  const stage = next(messages)?.stage
  if (!stage) return false
  try {
    return Number(readFileSync(MAP_GATE, 'utf8')) < stage
  } catch {
    return true
  }
}
