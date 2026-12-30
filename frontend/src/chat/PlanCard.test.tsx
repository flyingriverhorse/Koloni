import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, test, vi } from 'vitest'
import { ApiError } from '../api/client'
import { resetStoreForTests, useApp } from '../state/store'
import { run } from '../test-fixtures'
import { PlanCard } from './PlanCard'
import { askedIn, isMeanwhile, planParts, planSteps, unlisted } from './planText'

const proposed = (strongest = true) =>
  run('p', 'completed', {
    plan_turn: true,
    plan: { text: '1. read\n2. write', status: 'proposed', model_id: 'big-model', strongest },
  })

beforeEach(resetStoreForTests)

test('while the plan is written, the turn says nothing changes before it is approved', () => {
  render(<PlanCard run={run('p', 'running', { plan_turn: true })} onDecide={vi.fn()} />)
  expect(screen.getByRole('note')).toHaveTextContent('Writing a plan')
  expect(screen.queryByRole('button')).not.toBeInTheDocument()
})

test('a plan turn still queued, or ended with no plan, has no card', () => {
  const { container, rerender } = render(<PlanCard run={run('p', 'queued', { plan_turn: true })} onDecide={vi.fn()} />)
  expect(container).toBeEmptyDOMElement()
  rerender(<PlanCard run={run('p', 'failed', { plan_turn: true })} onDecide={vi.fn()} />)
  expect(container).toBeEmptyDOMElement()
})

test('a proposed plan says which model wrote it, and is approved as it is', async () => {
  const onDecide = vi.fn().mockResolvedValue(undefined)
  const { rerender } = render(<PlanCard run={proposed()} onDecide={onDecide} />)
  expect(screen.getByText(/big-model/)).toHaveTextContent('the Strongest tier’s model')
  await userEvent.click(screen.getByRole('button', { name: 'Approve' }))
  expect(onDecide).toHaveBeenCalledWith('approve', undefined)
  rerender(<PlanCard run={proposed(false)} onDecide={onDecide} />)
  expect(screen.getByText(/big-model/)).toHaveTextContent('this conversation’s model')
})

test('Edit opens the plan in a box; what is approved is the edited text', async () => {
  const onDecide = vi.fn().mockResolvedValue(undefined)
  render(<PlanCard run={proposed()} onDecide={onDecide} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  const box = screen.getByRole('textbox', { name: 'Plan' })
  expect(box).toHaveValue('1. read\n2. write')
  await userEvent.type(box, '\n3. test')
  await userEvent.click(screen.getByRole('button', { name: 'Approve edited plan' }))
  expect(onDecide).toHaveBeenCalledWith('approve', '1. read\n2. write\n3. test')
})

test('a plan the user’s own words changed stands open on its card: nobody saw it before', () => {
  const approved = (changed: boolean) =>
    run('p', 'completed', {
      plan_turn: true,
      plan: { ...proposed().plan!, text: '1. read only\n\n## Details\n\nin a.py', status: 'approved', changed },
    })
  // (a newer plan after it takes nothing of that away)
  const { rerender } = render(<PlanCard run={approved(true)} replaced onDecide={vi.fn()} />)
  expect(screen.getByText('read only').closest('details')).toBeNull()
  // (its details too: they may have changed with it)
  expect(screen.getByText('in a.py').closest('details')).toHaveAttribute('open')
  expect(screen.getByRole('note')).toHaveTextContent('Plan approved as the Orchestrator changed it')
  expect(screen.queryByRole('button')).not.toBeInTheDocument()
  rerender(<PlanCard run={approved(false)} onDecide={vi.fn()} />)
  expect(screen.queryByText('read only')).not.toBeInTheDocument()
  expect(screen.getByRole('note')).toHaveTextContent('Plan approved: its work starts as a new answer.')
})

test('over the budget the work waits for the user’s word: Cancel goes back to Approve, Go on keeps the edited plan', async () => {
  const onDecide = vi
    .fn()
    .mockRejectedValueOnce(new ApiError(409, "KOLONİ is over this month's budget (13 of 12 USD): say to go on over it"))
  render(<PlanCard run={proposed()} onDecide={onDecide} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  await userEvent.type(screen.getByRole('textbox', { name: 'Plan' }), '\n3. test')
  await userEvent.click(screen.getByRole('button', { name: 'Approve edited plan' }))
  const card = screen.getByRole('group', { name: 'Over this month’s budget' })
  expect(card).toHaveTextContent('Over this month’s budget. Start the work anyway?')
  expect(screen.getByRole('button', { name: 'Go on anyway' })).toHaveFocus()
  expect(screen.queryByText(/say to go on over it/)).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
  expect(screen.queryByRole('group', { name: 'Over this month’s budget' })).toBeNull()
  expect(screen.getByRole('button', { name: 'Approve edited plan' })).toHaveFocus()
  onDecide.mockRejectedValueOnce(new ApiError(409, "KOLONİ is over this month's budget"))
  await userEvent.click(screen.getByRole('button', { name: 'Approve edited plan' }))
  onDecide.mockResolvedValueOnce(undefined)
  await userEvent.click(screen.getByRole('button', { name: 'Go on anyway' }))
  expect(onDecide).toHaveBeenLastCalledWith('approve', '1. read\n2. write\n3. test', true)
  expect(screen.queryByRole('group', { name: 'Over this month’s budget' })).toBeNull()
})

test('the card says it is approved here, and what a new message does', () => {
  render(<PlanCard run={proposed()} onDecide={vi.fn()} />)
  expect(screen.getByText('Approve this plan?')).toBeInTheDocument()
  expect(
    screen.getByText(
      'Approve here. You can still write: this plan waits until a new one or other work takes its place.',
    ),
  ).toBeInTheDocument()
})

test('Spec and plan’s design is asked on the same card, by its own name', async () => {
  const onDecide = vi.fn().mockResolvedValue(undefined)
  const plan = { ...proposed().plan!, design: true }
  const { rerender } = render(<PlanCard run={run('p', 'completed', { plan })} onDecide={onDecide} />)
  expect(screen.getByText('Approve this design?')).toBeInTheDocument()
  expect(screen.getByText(/write what you want changed: the design is made anew/)).toBeInTheDocument()
  expect(screen.getAllByRole('checkbox')).toHaveLength(2)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  expect(screen.getByRole('textbox', { name: 'Design' })).toHaveValue('1. read\n2. write')
  expect(screen.getByRole('button', { name: 'Approve edited design' })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Reject' }))
  expect(screen.getByRole('button', { name: 'Reject design' })).toBeInTheDocument()
  rerender(<PlanCard run={run('p', 'completed', { plan })} stale onDecide={onDecide} />)
  expect(screen.getByText('This design was not decided')).toBeInTheDocument()
  rerender(<PlanCard run={run('p', 'completed', { plan: { ...plan, status: 'approved' } })} onDecide={onDecide} />)
  expect(screen.getByRole('note')).toHaveTextContent('Design approved: its work starts as a new answer.')
})

test('Reject asks why first, then sends the reason if one is written; a refusal is said', async () => {
  const onDecide = vi.fn().mockRejectedValue(new ApiError(409, 'this answer has no plan waiting for a decision'))
  render(<PlanCard run={proposed()} onDecide={onDecide} />)
  expect(screen.queryByRole('textbox', { name: 'Why not (optional)' })).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Reject' }))
  expect(onDecide).not.toHaveBeenCalled()
  const why = screen.getByRole('textbox', { name: 'Why not (optional)' })
  expect(why).toHaveFocus()
  await userEvent.type(why, 'not now')
  await userEvent.click(screen.getByRole('button', { name: 'Reject plan' }))
  expect(onDecide).toHaveBeenCalledWith('reject', 'not now')
  expect(await screen.findByRole('alert')).toHaveTextContent('no plan waiting')
})

test('a plan a later turn has gone past can only be turned down, and says why', async () => {
  const onDecide = vi.fn().mockResolvedValue(undefined)
  render(<PlanCard run={proposed()} stale onDecide={onDecide} />)
  expect(screen.getByText('A later message has started since this plan: reject it, or ask again.')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /Approve/ })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Edit' })).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Reject' }))
  await userEvent.click(screen.getByRole('button', { name: 'Reject plan' }))
  expect(onDecide).toHaveBeenCalledWith('reject', undefined)
})

test('decided, the card stays on the record with what was decided', () => {
  const { rerender } = render(
    <PlanCard
      run={run('p', 'completed', {
        plan_turn: true,
        plan: { text: 'x', status: 'rejected', model_id: 'm', strongest: false, why: 'too big' },
      })}
      onDecide={vi.fn()}
    />,
  )
  expect(screen.getByRole('note')).toHaveTextContent('Plan rejected: too big')
  expect(screen.queryByRole('button')).not.toBeInTheDocument()
  rerender(
    <PlanCard
      run={run('p', 'completed', {
        plan_turn: true,
        plan: { text: 'x', status: 'approved', model_id: 'm', strongest: false },
      })}
      onDecide={vi.fn()}
    />,
  )
  expect(screen.getByRole('note')).toHaveTextContent('Plan approved')
})

const FOUR = `Here is the plan.

1. **Read the settings page** — settings.css, theme.ts
2. Add the dark colours
3. Write \`tests\` for it - three of them
4. Check it in the browser

Files: settings.css. Risks: none.`

const four = run('p', 'completed', {
  plan_turn: true,
  plan: { text: FOUR, status: 'proposed', model_id: 'm', strongest: false },
})

test('the steps of a plan are checkboxes, all checked; what is taken out and added goes with Approve, the plan whole', async () => {
  const onDecide = vi.fn().mockResolvedValue(undefined)
  render(<PlanCard run={four} onDecide={onDecide} />)
  const boxes = screen.getAllByRole('checkbox')
  expect(boxes).toHaveLength(4)
  for (const box of boxes) expect(box).toBeChecked()
  expect(boxes[0]).toHaveAccessibleName(/^Read the settings page\s*settings.css, theme.ts$/)
  expect(screen.getByRole('button', { name: 'Approve' })).toBeEnabled()
  await userEvent.click(screen.getByRole('checkbox', { name: 'Check it in the browser' }))
  expect(screen.getByRole('button', { name: 'Approve 3 of 4 steps' })).toBeEnabled()

  const add = screen.getByRole('textbox', { name: 'Add to the plan' })
  expect(screen.getByRole('button', { name: 'Add' })).toBeDisabled()
  await userEvent.type(add, 'look at the phone too{Enter}')
  expect(add).toHaveValue('')
  expect(screen.getByRole('checkbox', { name: /^look at the phone too\s*added by you$/ })).toBeChecked()
  await userEvent.type(add, 'and Safari')
  await userEvent.click(screen.getByRole('button', { name: 'Add' }))
  await userEvent.click(screen.getByRole('checkbox', { name: /and Safari/ }))
  await userEvent.click(screen.getByRole('button', { name: 'Approve 4 of 6 steps' }))
  expect(onDecide).toHaveBeenCalledWith(
    'approve',
    `${FOUR}

Do not do these steps - the user left them out:
- 4. Check it in the browser

The user added, in their own words:
- look at the phone too`,
  )
})

test('checked again, the plan goes as proposed; with none left there is nothing to approve', async () => {
  const onDecide = vi.fn().mockResolvedValue(undefined)
  render(<PlanCard run={four} onDecide={onDecide} />)
  for (const box of screen.getAllByRole('checkbox')) await userEvent.click(box)
  expect(screen.getByRole('button', { name: 'Choose a step' })).toBeDisabled()
  // (words typed and not yet added are something to approve; none of the plan's steps is)
  await userEvent.type(screen.getByRole('textbox', { name: 'Add to the plan' }), 'x')
  expect(screen.getByRole('button', { name: 'Approve' })).toBeEnabled()
  await userEvent.clear(screen.getByRole('textbox', { name: 'Add to the plan' }))
  for (const box of screen.getAllByRole('checkbox')) await userEvent.click(box)
  await userEvent.click(screen.getByRole('button', { name: 'Approve' }))
  expect(onDecide).toHaveBeenCalledWith('approve', undefined)
})

test('a line typed and not added still goes with Approve; Edit starts from what was chosen', async () => {
  const onDecide = vi.fn().mockResolvedValue(undefined)
  render(<PlanCard run={four} onDecide={onDecide} />)
  await userEvent.type(screen.getByRole('textbox', { name: 'Add to the plan' }), 'look at Safari')
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  const text = `${FOUR}\n\nThe user added, in their own words:\n- look at Safari`
  expect(screen.getByRole('textbox', { name: 'Plan' })).toHaveValue(text)
  expect(screen.queryByRole('checkbox')).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Approve edited plan' }))
  expect(onDecide).toHaveBeenCalledWith('approve', text)
})

test('drawn again - another page and back -, what was typed on it is there; sent, it is not', async () => {
  const onDecide = vi.fn().mockResolvedValue(undefined)
  const add = () => screen.getByRole('textbox', { name: 'Add to the plan' })
  const first = render(<PlanCard run={four} onDecide={onDecide} />)
  await userEvent.type(add(), 'try it{Enter}look at Safari')
  await userEvent.click(screen.getByRole('button', { name: 'Reject' }))
  expect(screen.getByLabelText('Why not (optional)')).toHaveFocus()
  await userEvent.keyboard('too long')
  first.unmount()
  const second = render(<PlanCard run={four} onDecide={onDecide} />)
  expect(add()).toHaveValue('look at Safari')
  expect(screen.getByRole('checkbox', { name: /try it/ })).toBeChecked()
  expect(screen.getByLabelText('Why not (optional)')).toHaveValue('too long')
  expect(screen.getByLabelText('Why not (optional)')).not.toHaveFocus()
  await userEvent.click(screen.getByRole('button', { name: 'Approve' }))
  expect(onDecide).toHaveBeenCalledWith(
    'approve',
    `${FOUR}\n\nThe user added, in their own words:\n- try it\n- look at Safari`,
  )
  second.unmount()
  render(<PlanCard run={four} onDecide={onDecide} />)
  expect(add()).toHaveValue('')
  // (The why was not sent: it is still there.)
  expect(screen.getByLabelText('Why not (optional)')).toHaveValue('too long')
})

test('an edited plan’s own words are marked as pasted, only what the user wrote as typed', async () => {
  render(<PlanCard run={proposed()} onDecide={vi.fn()} />)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  expect(Object.values(useApp.getState().drafts).filter(Boolean)).toEqual([]) // (unchanged: nothing of theirs)
  await userEvent.type(screen.getByRole('textbox', { name: 'Plan' }), '!')
  const { drafts, pastes } = useApp.getState()
  const [key] = Object.keys(drafts).filter(one => drafts[one])
  expect(drafts[key]).toBe('1. read\n2. write!')
  expect(pastes[key]).toEqual([[0, 16]])
})

test.each([
  ['a plan turn', true],
  ['asked for in words', false],
])(
  '%s: without its answer (Work) the card holds the plan: its steps once, as boxes, a short rest open',
  (_, plan_turn) => {
    const { rerender } = render(<PlanCard alone run={{ ...four, plan_turn }} onDecide={vi.fn()} />)
    expect(screen.getByText(/Risks: none/)).toBeVisible()
    expect(screen.queryByText(/^Read the whole plan/)).toBeNull()
    expect(screen.getAllByText(/Add the dark colours/)).toHaveLength(1)
    rerender(
      <PlanCard
        alone
        key="b"
        run={{ ...four, plan_turn, plan: { ...four.plan!, text: 'I read it.' } }}
        onDecide={vi.fn()}
      />,
    )
    expect(screen.getByText('I read it.')).toBeVisible()
    expect(screen.queryByText('Read the whole plan')).toBeNull()
    rerender(<PlanCard key="c" run={{ ...four, plan_turn: true }} onDecide={vi.fn()} />)
    expect(screen.queryByText('Read the whole plan')).toBeNull() // (in the chat it stands above, as the answer)
  },
)

test('a plan gone stale has no steps to choose', () => {
  render(<PlanCard run={four} stale onDecide={vi.fn()} />)
  expect(screen.queryByRole('checkbox')).toBeNull()
})

const titles = (text: string) => planSteps(text)?.map(step => step.title) ?? null

test('steps are read as bold lines and plain ones; headings, sub-points and code are none', () => {
  expect(titles('Step 1: Read it\n- a.py\nStep 2: Mend it')).toEqual(['Read it', 'Mend it'])
  expect(titles('## 1. Goal\nShip it\n## 2. Work\n1. Read it\n2. Mend it')).toEqual(['Read it', 'Mend it'])
  expect(titles('## Step 1: Move it\n- a.py\n## Step 2: Delete the old table')).toEqual([
    'Move it',
    'Delete the old table',
  ])
  expect(titles('### **Step 1: Read it**\n### Step 2 — Mend it')).toEqual(['Read it', 'Mend it'])
  expect(titles('**1. Read it** — a.py\n**2. Mend it**')).toEqual(['Read it', 'Mend it'])
  expect(titles('1) Read it\n   1. all of it\n```\n1. not this\n```\n2) Mend it')).toEqual(['Read it', 'Mend it'])
})

test.each([
  ['**Do not** delete the tables', 'Do not delete the tables', ''],
  ['**Read it:** all of it', 'Read it', 'all of it'],
  ['**Read it** — `a.py`', 'Read it', 'a.py'],
  ['Mend app/__init__.py and src/**/*.ts', 'Mend app/__init__.py and src/**/*.ts', ''],
  ['Mend `src/**/*.ts` and **only** `__main__.py`', 'Mend src/**/*.ts and only __main__.py', ''],
  ['Move **`a.py`** — to b.py', 'Move a.py', 'to b.py'],
])('%s: shown whole, no mark but those that are part of a name', (words, title, detail) => {
  expect(planSteps(`1. ${words}\n2. Test it`)?.[0]).toMatchObject({ line: `1. ${words}`, title, detail })
})

test('what a heading says beside the boxes stands open; step headings, which stand in the text, are folded (Work)', () => {
  const card = (text: string) => (
    <PlanCard alone key={text} run={{ ...four, plan: { ...four.plan!, text } }} onDecide={vi.fn()} />
  )
  const { rerender } = render(card('## 1. Clean up\nDrop it.\n## 2. Work\n1. Read it\n2. Mend it'))
  expect(screen.getAllByRole('checkbox')).toHaveLength(2)
  expect(screen.getByText('Drop it.')).toBeVisible()
  expect(screen.queryByText(/^Read the whole plan/)).toBeNull()
  rerender(card('## Step 1: Read it\n## Step 2: Mend it'))
  expect(screen.getAllByRole('checkbox')).toHaveLength(2)
  expect(screen.getByText('Read the whole plan').closest('details')).not.toHaveAttribute('open')
})

const parted = 'You will have a dark page.\n\n1. Add the colours\n2. Try it\n\n## Details\n\n1. theme.ts\n2. a test'

test('what stands under the exact line ## Details is folded; its lists are no steps, and go with what is approved', async () => {
  const onDecide = vi.fn().mockResolvedValue(undefined)
  render(<PlanCard run={{ ...four, plan_turn: false, plan: { ...four.plan!, text: parted } }} onDecide={onDecide} />)
  expect(screen.getAllByRole('checkbox')).toHaveLength(2)
  const details = screen.getByText('Details').closest('details')
  expect(details).not.toHaveAttribute('open')
  expect(details).toHaveTextContent('theme.ts')
  expect(details).not.toHaveTextContent('dark page')
  await userEvent.click(screen.getByRole('checkbox', { name: 'Try it' }))
  await userEvent.click(screen.getByRole('button', { name: 'Approve 1 of 2 steps' }))
  const told =
    'You will have a dark page.\n\n1. Add the colours\n2. Try it\n\n' +
    'Do not do these steps, nor what the details say of them - the user left them out:\n- 2. Try it\n\n' +
    '## Details\n\n1. theme.ts\n2. a test'
  expect(onDecide).toHaveBeenCalledWith('approve', told)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  expect(screen.getByRole('textbox', { name: 'Plan' })).toHaveValue(told)
})

test('on Work the short words stand open, the details folded under them', () => {
  render(<PlanCard alone run={{ ...four, plan: { ...four.plan!, text: parted } }} onDecide={vi.fn()} />)
  expect(screen.getByText('You will have a dark page.')).toBeVisible()
  const details = screen.getByText('Details').closest('details')
  expect(details).not.toHaveAttribute('open')
  expect(details).toHaveTextContent('theme.ts')
})

const LONG = 'It keeps what was typed when the page is left, and says so. '.repeat(12).trim()
const ASK = 'Should a gift card cover the amount including tax? If you do not answer, I will say yes.'
const atWork = (text: string) =>
  render(<PlanCard alone run={{ ...four, plan: { ...four.plan!, text } }} onDecide={vi.fn()} />)

test('a long rest with a question: the question stands open over its fold, no other part of it (Work)', () => {
  atWork(`${LONG}\n\n1. Add it\n2. Test it\n\n${ASK}\n\n- one page\n- or all of them？`)
  const fold = screen.getByText('Read the whole plan').closest('details')!
  expect(fold).not.toHaveAttribute('open')
  expect(fold).toHaveTextContent('It keeps what was typed')
  const open = (text: RegExp) => screen.getAllByText(text).filter(one => !fold.contains(one))
  expect(open(/gift card/)).toHaveLength(1)
  expect(open(/or all of them/)).toHaveLength(1)
  expect(open(/one page/)).toEqual([])
  expect(open(/It keeps/)).toEqual([])
  expect(open(/Add it/)).toHaveLength(1) // (its box)
})

test('a long rest with no question: folded, nothing of it open (Work)', () => {
  atWork(`${LONG}\n\n1. Add it\n2. Test it`)
  expect(screen.getAllByText(/It keeps/)).toHaveLength(1)
  expect(screen.getByText('Read the whole plan').closest('details')).toHaveTextContent('It keeps')
})

test('no steps at all: the plan stands open, and what its details ask', () => {
  atWork(`${LONG}\n\n## Details\n\ntheme.ts\n\n${ASK}`)
  expect(screen.getByText(/It keeps/)).toBeVisible()
  const details = screen.getByText('Details').closest('details')!
  expect(screen.getAllByText(ASK).filter(one => !details.contains(one))).toHaveLength(1)
  expect(screen.getAllByText('theme.ts').every(one => details.contains(one))).toBe(true)
})

test('in the chat the details’ question stands open too, while the plan waits', () => {
  const run = (status: 'proposed' | 'approved') => ({
    ...four,
    plan_turn: false,
    plan: { ...four.plan!, status, text: `${parted}\n\n${ASK}` },
  })
  const { rerender } = render(<PlanCard run={run('proposed')} onDecide={vi.fn()} />)
  const details = screen.getByText('Details').closest('details')!
  expect(screen.getAllByText(ASK).filter(one => !details.contains(one))).toHaveLength(1)
  rerender(<PlanCard run={run('approved')} onDecide={vi.fn()} />)
  expect(screen.getAllByText(ASK)).toHaveLength(1)
})

test.each([
  ['a paragraph', 'Fine.\nOne page\nor all?\n\nRisk: none.', ['Fine.\nOne page\nor all?']],
  ['a list line alone', '- a.py\n  3. which theme؟\n- b.py', ['3. which theme؟']],
  ['a block of code', 'So:\n```ts\na ? b : c\n```\nDone.', []],
  ['code in one line', 'It reads `a ? b : c` and ``x ` ?``.', []],
  ['a line that starts with code', '```a``` it is\n\nWhich?', ['Which?']],
  ['a link’s address', 'See [the page](https://a.b/c?d=(e)?f) and https://a.b/?q=1, <https://a.b/?q>.', []],
  ['a link’s words', '[Which one?](https://a.b/c)', ['[Which one?](https://a.b/c)']],
  ['after a bare address', 'Is it https://a.b/c?', ['Is it https://a.b/c?']],
])('what a plan asks: %s', (_, text, asked) => {
  expect(askedIn(text)).toEqual(asked)
})

test('what a plan asks under a step is said, the step itself is its box', () => {
  const text = '1. Add it?\n   - in theme.ts, or in both?\n2. Test it'
  expect(askedIn(text, planSteps(text)!)).toEqual(['- in theme.ts, or in both?'])
})

test.each([
  ['no such line', 'Read it.\nMend it.'],
  ['the line in other words', 'Oku.\n\n## Ayrıntılar\n\ntheme.ts'],
  ['a smaller heading', 'Read it.\n### Details\ntheme.ts'],
  ['more on the line', 'Read it.\n## Details of it\ntheme.ts'],
  ['in a code block', 'Read it.\n```\n## Details\n```'],
  ['nothing before it', '## Details\n\ntheme.ts'],
  ['nothing after it', 'Read it.\n\n## Details\n'],
])('%s: the plan is shown whole', (_, text) => {
  expect(planParts(text)).toEqual({ plain: text, details: null })
})

test('a step left out is told in its own line; a long plan too', async () => {
  const onDecide = vi.fn().mockResolvedValue(undefined)
  const text = `1. **Do not** delete \`app/__init__.py\`\n2. Test it\n\n${'x'.repeat(20000)}`
  render(<PlanCard run={{ ...four, plan: { ...four.plan!, text } }} onDecide={onDecide} />)
  await userEvent.click(screen.getByRole('checkbox', { name: 'Do not delete app/__init__.py' }))
  await userEvent.click(screen.getByRole('button', { name: 'Approve 1 of 2 steps' }))
  const told = `${text}\n\nDo not do these steps - the user left them out:\n- 1. **Do not** delete \`app/__init__.py\``
  expect(onDecide).toHaveBeenCalledWith('approve', told)
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  expect(screen.getByRole('textbox', { name: 'Plan' })).toHaveValue(told)
})

test.each([
  ['headings alone', '## 1. Goal\n## 2. Files'],
  ['words alone', 'I would read it, then mend it.'],
  ['a list in one line', 'PLAN: 1. Read it. 2. Mend it.'],
  ['one step', '1. Read it'],
  ['points without numbers', '- Read it\n- Mend it'],
  ['step headings with a list under one', '## Step 1: Move it\n1. a.py\n2. b.py\n## Step 2: Delete the old table'],
  ['step headings after a list', '1. a.py\n2. b.py\n## Step 3: Delete the old table'],
  ['a numbered part after the list', '## 1. Move\n1. a.py\n2. b.py\n## 2. Delete the old table'],
  ['parts by a word', '## Phase 1\nDelete it\n## Phase 2\n1. a.py\n2. b.py'],
  ['two lists', '1. Read it\n2. Mend it\n\nRisks:\n1. It breaks'],
])('%s: no steps to choose, the card is as it was', (_, text) => {
  expect(planSteps(text)).toBeNull()
  render(<PlanCard run={{ ...four, plan: { ...four.plan!, text } }} onDecide={vi.fn()} />)
  expect(screen.queryByRole('checkbox')).toBeNull()
  expect(screen.queryByRole('textbox')).toBeNull()
  expect(screen.getByRole('button', { name: 'Approve' })).toBeEnabled()
})

test('a plan put on the card in an ordinary answer: its text with it, to choose from once the answer is over', () => {
  const own = (status: 'running' | 'completed', plan: 'proposed' | 'rejected' = 'proposed') => ({
    ...four,
    status,
    plan_turn: false,
    plan: { ...four.plan!, status: plan },
  })
  const { rerender } = render(<PlanCard run={own('running')} onDecide={vi.fn()} />)
  expect(screen.getByRole('note')).toHaveTextContent('The plan waits for you once this answer ends.')
  expect(screen.queryByRole('button')).toBeNull()
  rerender(<PlanCard run={own('completed')} onDecide={vi.fn()} />)
  expect(screen.getByText('Files: settings.css. Risks: none.')).toBeVisible()
  expect(
    screen.getByText(
      'Approve here. You can still write: this plan waits until a new one or other work takes its place.',
    ),
  ).toBeVisible()
  expect(screen.getByRole('button', { name: 'Approve' })).toBeEnabled()
  rerender(<PlanCard run={own('completed', 'rejected')} onDecide={vi.fn()} />)
  expect(screen.getByRole('note')).toHaveTextContent('Plan rejected.')
  expect(screen.getByText('The plan').closest('details')).not.toHaveAttribute('open')
})

test.each([
  [
    'the sentence before and the question after',
    'You get it.\n\n1. Add it\n\n2. Test it\n\nOne page or all?',
    'You get it.\n\n\nOne page or all?',
  ],
  ['the details stay', parted, 'You will have a dark page.\n\n## Details\n\n1. theme.ts\n2. a test'],
  ['a list alone', '1. Add it\n2. Test it', ''],
])('the text beside the boxes leaves the steps to them: %s', (_, text, rest) => {
  expect(unlisted(text)).toBe(rest)
})

test.each([
  ['no steps', 'I would read it, then mend it.'],
  ['more under a step', '1. Add it\n   - in theme.ts\n2. Test it'],
  ['more under the last one', 'So:\n\n1. Add it\n2. Test it\n\n   on a phone too'],
  ['its line goes on', '1. Add it\n2. Test it\non a phone too'],
  ['headings', '## Step 1: Add it\n## Step 2: Test it'],
])('%s: the text stays whole', (_, text) => {
  expect(unlisted(text)).toBe(text)
})

test('a plan on the card in an ordinary answer says its steps once: as boxes; decided or stale, its text is whole', () => {
  const own = { ...four, plan_turn: false, plan: { ...four.plan!, text: parted } }
  const { rerender } = render(<PlanCard run={own} onDecide={vi.fn()} />)
  expect(screen.getByText('You will have a dark page.')).toBeVisible()
  expect(screen.getAllByText('Add the colours')).toHaveLength(1)
  rerender(<PlanCard run={own} stale onDecide={vi.fn()} />)
  expect(screen.queryByRole('checkbox')).toBeNull()
  expect(screen.getByText('Add the colours')).toBeVisible()
})

test('a plan says it waits while a later answer is written, and is no card to decide on then', () => {
  const later = run('later', 'running')
  expect(isMeanwhile([four, later], four)).toBe(true)
  expect(isMeanwhile([four, { ...later, status: 'completed' }], four)).toBe(false)
  expect(isMeanwhile([four], four)).toBe(false)
  render(<PlanCard run={four} stale meanwhile onDecide={vi.fn()} />)
  expect(screen.getByRole('note')).toHaveTextContent('The plan waits. You can approve it once')
  expect(screen.queryByRole('button')).toBeNull()
})
