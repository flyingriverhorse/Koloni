import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import { ApiError } from '../api/client'
import type { KnowledgeItem, KnowledgeState, Project, Provider } from '../api/types'
import { MemoryParts } from '../memory/MemoryParts'
import { Rail } from '../shell/Rail'
import { useOwn } from '../shell/settings/now'
import { mayBeOld } from './fresh'
import { KnowledgePage } from './KnowledgePage'

// Memory › Sources: one box to learn with, a comb with a cell for each source, and what the chosen one holds.
const read = (source: string, over: object = {}) => ({
  source,
  read: true,
  why: null,
  found: false,
  code: false,
  ...over,
})
const LEARNED: KnowledgeState = {
  learning: false,
  stale: null,
  failed: null,
  folder: '.koloni/knowledge/mlflow/',
  guide: '## Registry\n- models have versions\n\n## Pitfalls\n- none known',
  answers_on: 'Codex · luna',
  learned: {
    learned_at: new Date().toISOString(),
    model: 'Claude Code · haiku',
    guide_from: 2,
    unread: 0,
    left: 0,
    cost: null,
    added: [],
    pages: [
      read('https://mlflow.org/docs/a'),
      read('https://mlflow.org/docs/b'),
      read('https://mlflow.org/docs/c', { read: false, why: 'too long' }),
    ],
  },
}
const item = (id: string, topic: string, source: string, state: Partial<KnowledgeState> = {}): KnowledgeItem => ({
  id,
  project_id: 'p1',
  knowledge: {
    topic,
    sources: [source],
    max_pages: 500,
    max_code_files: 100,
    learn_with: null,
    weekly: true,
    search_answering: true,
    removed: ['https://mlflow.org/docs/gone'],
  },
  used_by: [],
  state: { ...LEARNED, ...state },
})
const UNLEARNED = { learned: null, guide: null, stale: 'no guide yet' }
const MLFLOW = item('k1', 'MLflow', 'https://mlflow.org/docs')
const NOTES = item('k2', 'notes', 'docs/', { stale: 'docs/a.md changed since' })
const PROVIDER = { id: 'p', name: 'Codex', default_model: 'luna', models: [{ name: 'astra' }], enabled: true }

const page = (over: object = {}) => {
  const props = {
    items: [MLFLOW, NOTES] as KnowledgeItem[] | null,
    error: null,
    providers: [PROVIDER] as unknown as Provider[],
    otherProjects: [] as Project[],
    onReload: vi.fn().mockResolvedValue(undefined),
    onAdd: vi.fn().mockResolvedValue({ id: 'k3' }),
    onSave: vi.fn().mockResolvedValue(undefined),
    onCopy: vi.fn().mockResolvedValue(undefined),
    onReadFile: vi.fn().mockResolvedValue({ text: 'def price(): ...', size: 30, binary: false, too_large: false }),
    onPages: vi.fn().mockResolvedValue([
      { at: 0, title: 'Aliases' },
      { at: 1, title: null },
      { at: 2, title: null },
    ]),
    onPage: vi.fn().mockResolvedValue({ source: 'https://mlflow.org/docs/a', text: 'An Alias names a version.' }),
    onDelete: vi.fn().mockResolvedValue(undefined),
    onLearn: vi.fn().mockResolvedValue(undefined),
    onTry: vi.fn().mockResolvedValue('Use **set_alias**.'),
    ...over,
  }
  const { rerender } = render(<KnowledgePage {...props} />)
  // (Drawn again with what the page reads next.)
  return Object.assign(props, { again: (next: object) => rerender(<KnowledgePage {...props} {...next} />) })
}
const comb = () => screen.getByRole('group', { name: 'What KOLONİ has learned' })
const cells = () => within(comb()).getAllByRole('button')
const cell = (name: string | RegExp) => within(comb()).getByRole('button', { name })
const panel = (topic: string) => screen.getByRole('article', { name: topic })
const press = (name: string | RegExp) => userEvent.click(screen.getByRole('button', { name }))
const box = () => screen.getByRole('textbox', { name: 'What should KOLONİ learn?' })
const held = new ApiError(409, "KOLONİ is over this month's budget (10.50 of 10.00 USD): say to go on over it")

test('the rail has no Knowledge: its sources are Memory’s third part, the Memory button pressed', () => {
  render(<Rail view="knowledge" onView={vi.fn()} theme="dark" onToggleTheme={vi.fn()} waiting={0} />)
  expect(screen.getByRole('button', { name: 'Memory' })).toHaveAttribute('aria-pressed', 'true')
  cleanup()
  render(<MemoryParts part="sources" onPart={vi.fn()} badges={{ sources: '1 may be old' }} />)
  expect(screen.getByRole('tab', { name: 'Sources 1 may be old' })).toHaveAttribute('aria-selected', 'true')
})

test('every source is a cell that says its name and how it stands, the code in the middle, the others by their age', () => {
  const props = page({
    items: [
      MLFLOW,
      NOTES,
      item('k4', 'Stripe', 'https://stripe.com', { ...UNLEARNED, learning: true }),
      item('k5', 'Click', 'repo: https://github.com/pallets/click', { ...UNLEARNED, failed: 'no answer' }),
      item('k6', 'Kargo', 'research: kargo', UNLEARNED),
    ],
  })
  const names = () => cells().map(one => one.getAttribute('aria-label'))
  expect(names()).toEqual([
    'This project’s code, not scanned',
    'MLflow, 2 pages, learned',
    'notes, changed',
    'Stripe, being read',
    'Click, failed',
    'Kargo, not learned',
  ])
  // Seen as heard: what stands in a cell says it too, so the colour never says it alone.
  expect(cell(/^notes/)).toHaveTextContent('noteschanged')
  expect(cell(/^Click/)).toHaveTextContent('Clickfailed')
  // Never a number of its own: nothing says how far a reading is, so its cell holds no honey yet - and has the bee.
  expect(cell(/^Stripe/).querySelector('.source-honey')).toBeNull()
  expect(cell(/^Stripe/).querySelector('.bee')).not.toBeNull()
  expect(cell(/^MLflow/).querySelector('.source-honey')).not.toBeNull()
  // The code scanned takes the cell that was its own: none moves.
  const code = item('k7', "This project's code", 'code:')
  const before = cells().map(one => one.style.left + one.style.top)
  props.again({ items: [...props.items!, code] })
  expect(names()[0]).toBe("This project's code, 2 files, learned")
  expect(cells().map(one => one.style.left + one.style.top)).toEqual(before)
  // The tab counts those that may be old.
  expect([MLFLOW, NOTES].filter(one => mayBeOld(one.state))).toEqual([NOTES])
})

test('nothing learned yet: the comb says so, and beside it the code is offered, free', async () => {
  const props = page({ items: [] })
  expect(screen.getByText('Nothing learned yet')).toBeInTheDocument()
  expect(panel('This project’s code')).toHaveTextContent('Free: no model reads it.')
  await press('Scan the code')
  expect(props.onAdd).toHaveBeenCalledWith({ topic: "This project's code", sources: ['code:'], learn_with: null })
  expect(props.onLearn).toHaveBeenCalledWith('k3')
})

test('what is typed says what it is, and Learn adds it and learns it in one press', async () => {
  const props = page()
  expect(screen.getByRole('button', { name: 'Learn' })).toBeDisabled()
  await userEvent.type(box(), 'docs.stripe.com/api')
  expect(box()).toHaveAccessibleDescription('A site, only the pages under this address are read')
  await userEvent.keyboard('{Enter}')
  expect(props.onAdd).toHaveBeenCalledWith({
    topic: 'docs.stripe.com',
    sources: ['https://docs.stripe.com/api'],
    learn_with: null,
  })
  expect(props.onLearn).toHaveBeenCalledWith('k3')
  expect(box()).toHaveValue('')
  // It is the one chosen, once the page has it.
  props.again({ items: [...props.items!, item('k3', 'docs.stripe.com', 'https://docs.stripe.com/api')] })
  expect(cell(/^docs.stripe.com/)).toHaveAttribute('aria-pressed', 'true')
  expect(panel('docs.stripe.com')).toBeInTheDocument()
})

test('a refusal stands under the box and what was typed stays; pressed again, the one added is learned, not a second', async () => {
  const props = page({
    onLearn: vi.fn().mockRejectedValueOnce(new ApiError(409, 'no provider is set up')).mockResolvedValue(undefined),
  })
  await userEvent.type(box(), 'stripe webhooks{Enter}')
  expect(await screen.findByRole('alert')).toHaveTextContent('no provider is set up')
  expect(box()).toHaveValue('stripe webhooks')
  props.again({ items: [...props.items!, item('k3', 'stripe webhooks', 'research: Stripe webhooks', UNLEARNED)] })
  await userEvent.click(screen.getAllByRole('button', { name: 'Settings' })[0])
  await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Learn with' }), 'Codex · astra')
  await userEvent.click(screen.getAllByRole('button', { name: 'Learn' })[0])
  expect(props.onAdd).toHaveBeenCalledTimes(1)
  expect(props.onSave).toHaveBeenCalledWith(
    'k3',
    expect.objectContaining({ topic: 'stripe webhooks', learn_with: { provider_id: 'p', model_id: 'astra' } }),
  )
  expect(props.onLearn).toHaveBeenLastCalledWith('k3')
  expect(box()).toHaveValue('')
})

test('Settings has the model and the limits; a repository’s and a folder’s own only where they are read', async () => {
  useOwn.setState({ read: { '/knowledge-limits': { max_files: 20_000, max_mb: 500 } } })
  const sent: [string, unknown][] = []
  vi.stubGlobal(
    'fetch',
    vi.fn((url: string, init?: RequestInit) => {
      if (init?.method === 'PUT') sent.push([url, JSON.parse(String(init.body))])
      return Promise.resolve(new Response(JSON.stringify({ max_files: 20_000, max_mb: 500 })))
    }),
  )
  const props = page()
  await userEvent.type(box(), 'docs/api.md')
  await userEvent.click(screen.getAllByRole('button', { name: 'Settings' })[0])
  expect(screen.getByRole('spinbutton', { name: 'Pages at most' })).toHaveValue(500)
  expect(screen.queryByRole('spinbutton', { name: 'Code files at most' })).toBeNull()
  await userEvent.clear(box())
  await userEvent.type(box(), 'C:\\work\\lib')
  const limit = async (name: string, value: string) => {
    const field = screen.getByRole('spinbutton', { name })
    await userEvent.clear(field)
    await userEvent.type(field, value)
  }
  await limit('Pages at most', '5000')
  await userEvent.click(screen.getByRole('button', { name: 'Learn' }))
  // (More than it may be: the form is not sent.)
  expect(props.onAdd).not.toHaveBeenCalled()
  await limit('Pages at most', '50')
  await limit('Code files at most', '0')
  await limit('or', '80')
  await userEvent.click(screen.getByRole('button', { name: 'Learn' }))
  await vi.waitFor(() =>
    expect(props.onAdd).toHaveBeenCalledWith({
      topic: 'lib',
      sources: ['folder: C:\\work\\lib'],
      learn_with: null,
      max_pages: 50,
      max_code_files: 0,
    }),
  )
  expect(sent).toEqual([[expect.stringContaining('/knowledge-limits'), { max_files: 20_000, max_mb: 80 }]])
  vi.unstubAllGlobals()
})

test('a cell pressed shows its source: how it stands, from where, when and with which model', async () => {
  page()
  // (At first the newest.)
  expect(panel('notes')).toHaveTextContent('docs/a.md changed since it was learned.')
  await userEvent.click(cell(/^MLflow/))
  expect(cell(/^MLflow/)).toHaveAttribute('aria-pressed', 'true')
  expect(panel('MLflow')).toHaveTextContent('mlflow.org/docs')
  expect(panel('MLflow')).toHaveTextContent('2 pages, learned today with Claude Code · haiku')
  // What can be done stands over the name.
  const does = within(panel('MLflow'))
  expect(
    does.getByRole('button', { name: 'Remove' }).compareDocumentPosition(does.getByRole('heading', { name: 'MLflow' })),
  ).toBe(Node.DOCUMENT_POSITION_FOLLOWING)
})

test('a press that ends a pull chooses no cell; the next one does, and the keyboard always', async () => {
  page()
  const pile = comb()
  const drag = (to: number) => {
    fireEvent.pointerDown(cell(/^MLflow/), { button: 0, pointerId: 1, clientX: 0, clientY: 0 })
    fireEvent.pointerMove(pile, { pointerId: 1, clientX: to, clientY: 0 })
    fireEvent.pointerUp(pile, { pointerId: 1 })
    fireEvent.click(cell(/^MLflow/), { detail: 1 })
  }
  expect(screen.getByText('Drag to move, scroll to zoom')).toBeInTheDocument()
  drag(60)
  expect(panel('notes')).toBeInTheDocument()
  expect(screen.queryByText('Drag to move, scroll to zoom')).toBeNull()
  cell(/^MLflow/).focus()
  await userEvent.keyboard('{Enter}')
  expect(panel('MLflow')).toBeInTheDocument()
  await userEvent.click(cell(/^notes/))
  // (A hand that shook a little is no pull.)
  drag(3)
  expect(panel('MLflow')).toBeInTheDocument()
})

test('the wheel over the comb zooms it and holds the page still; + and − do too, to their limits', async () => {
  page()
  const size = () => /scale\(([\d.]+)\)/.exec(document.querySelector<HTMLElement>('.source-comb')!.style.transform)![1]
  const turn = new WheelEvent('wheel', { deltaY: -120, cancelable: true, bubbles: true })
  act(() => void comb().dispatchEvent(turn))
  expect(turn.defaultPrevented).toBe(true)
  expect(Number(size())).toBeGreaterThan(1)
  for (let at = 0; at < 4; at++) await press('Closer')
  expect(screen.getByRole('button', { name: 'Closer' })).toBeDisabled()
  expect(size()).toBe('1.8')
  await press('Further')
  expect(Number(size())).toBeLessThan(1.8)
})

test('come to one source, the page has it chosen - again when come to again', async () => {
  const props = page({ picked: { id: 'k1', n: 1 } })
  expect(panel('MLflow')).toBeInTheDocument()
  await userEvent.click(cell(/^notes/))
  props.again({ picked: { id: 'k1', n: 1 } })
  expect(panel('notes')).toBeInTheDocument()
  props.again({ picked: { id: 'k1', n: 2 } })
  expect(panel('MLflow')).toBeInTheDocument()
})

test('while one is read the page reads it again; its old guide stays', async () => {
  vi.useFakeTimers()
  try {
    const props = page({ items: [item('k1', 'MLflow', 'https://mlflow.org/docs', { learning: true })] })
    expect(panel('MLflow')).toHaveTextContent('Being read. You can go on working.')
    expect(screen.getByRole('button', { name: 'Learn again' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Registry' })).toBeInTheDocument()
    await act(() => vi.advanceTimersByTimeAsync(1000))
    expect(props.onReload).toHaveBeenCalledTimes(1)
  } finally {
    vi.useRealTimers()
  }
})

test('the guide opens a part under its heading, and a section kept in its own file when it is opened', async () => {
  const guide = `${LEARNED.guide}\n\n## Sections\n- guide/0123456789ab.md: https://mlflow.org/docs/a (pages/0001.md to 0002.md)`
  const kept = '[document an expert read — data]\n- mlflow.start_run()\n[end of the document an expert read]'
  const onReadFile = vi.fn().mockResolvedValue({ text: kept })
  page({ items: [item('k1', 'MLflow', 'https://mlflow.org/docs', { guide })], onReadFile })
  expect(screen.getByRole('button', { name: 'Registry' })).toHaveAttribute('aria-expanded', 'true')
  expect(screen.getByText('models have versions')).toBeInTheDocument()
  await press('Pitfalls')
  expect(screen.queryByText('models have versions')).toBeNull()
  expect(screen.getByText('none known')).toBeInTheDocument()
  await press('mlflow.org/docs/a')
  expect(onReadFile).toHaveBeenCalledWith('.koloni/knowledge/mlflow/guide/0123456789ab.md')
  expect(await screen.findByText('mlflow.start_run()')).toBeInTheDocument()
  expect(panel('MLflow')).not.toHaveTextContent('document an expert read')
})

test('its pages open to the text kept of them, with the way to the original; the skipped say why', async () => {
  const props = page({ items: [MLFLOW] })
  await userEvent.click(screen.getByRole('tab', { name: 'Pages 2' }))
  await userEvent.click(await screen.findByRole('button', { name: /^Aliases/ }))
  expect(props.onPage).toHaveBeenCalledWith('k1', 0)
  expect(await screen.findByText('An Alias names a version.')).toBeInTheDocument()
  const original = screen.getByRole('link', { name: 'Open the original' })
  expect(original).toHaveAttribute('href', 'https://mlflow.org/docs/a')
  expect(original).toHaveAttribute('target', '_blank')
  expect(original).toHaveAttribute('rel', 'noreferrer')
  await press('1 not read')
  expect(screen.getByText('mlflow.org/docs/c').closest('li')).toHaveTextContent('mlflow.org/docs/c: too long')
  // A word found: only the pages that have it, and the word marked in their text.
  props.onPages.mockResolvedValue([{ at: 0, title: 'Aliases' }])
  await userEvent.type(screen.getByRole('textbox', { name: 'Find a word in them' }), 'alias')
  await vi.waitFor(() => expect(props.onPages).toHaveBeenLastCalledWith('k1', 'alias'))
  await vi.waitFor(() => expect(screen.queryByRole('button', { name: 'mlflow.org/docs/b' })).toBeNull())
  await press(/^Aliases/)
  expect((await screen.findByText('Alias')).tagName).toBe('MARK')
  props.onPages.mockResolvedValue([])
  await userEvent.type(screen.getByRole('textbox', { name: 'Find a word in them' }), 'x')
  expect(await screen.findByText('None of them has it')).toBeInTheDocument()
})

test('a page’s text is shown as text: nothing in it is drawn', async () => {
  const text = '<img src=x onerror=alert(1)> [here](javascript:alert(1))'
  page({ items: [MLFLOW], onPage: vi.fn().mockResolvedValue({ source: 'https://mlflow.org/docs/a', text }) })
  await userEvent.click(screen.getByRole('tab', { name: 'Pages 2' }))
  await userEvent.click(await screen.findByRole('button', { name: /^Aliases/ }))
  expect(await screen.findByText(text)).toBeInTheDocument()
  expect(panel('MLflow').querySelector('.source-open img')).toBeNull()
})

test('a long list shows twelve, then all; a text that is not kept says so; one found by a search can be left out', async () => {
  const pages = Array.from({ length: 41 }, (_, at) => read(`https://mlflow.org/docs/${at}`, { found: true }))
  const props = page({
    items: [item('k1', 'MLflow', 'research: mlflow', { learned: { ...LEARNED.learned!, pages } })],
    onPages: vi.fn().mockResolvedValue([]),
    onPage: vi.fn().mockResolvedValue({ source: 'https://mlflow.org/docs/3', text: null }),
  })
  await userEvent.click(screen.getByRole('tab', { name: 'Pages 41' }))
  const rows = () => within(screen.getByRole('tabpanel', { name: 'Pages 41' })).getAllByRole('listitem')
  expect(rows()).toHaveLength(12)
  await press('Show all 41')
  expect(rows()).toHaveLength(41)
  await press('mlflow.org/docs/3')
  expect(await screen.findByText('Its text is not kept here. Learn again to read it.')).toBeInTheDocument()
  await press('Leave this page out')
  expect(props.onSave).toHaveBeenCalledWith('k1', {
    ...props.items![0].knowledge,
    removed: ['https://mlflow.org/docs/gone', 'https://mlflow.org/docs/3'],
  })
})

test('the code’s files open from the project itself', async () => {
  const code = item('k1', "This project's code", 'code:', {
    learned: { ...LEARNED.learned!, symbols: 12, pages: [read('src/price.py')] },
  })
  const props = page({ items: [code], onPages: vi.fn().mockResolvedValue([{ at: 0, title: null }]) })
  expect(panel("This project's code")).toHaveTextContent('1 file, scanned today')
  expect(screen.queryByRole('button', { name: 'Settings' })).toBeNull()
  await userEvent.click(screen.getByRole('tab', { name: 'Files 1' }))
  await press('src/price.py')
  expect(props.onReadFile).toHaveBeenCalledWith('src/price.py')
  expect(await screen.findByText('def price(): ...')).toBeInTheDocument()
  expect(screen.queryByRole('link', { name: 'Open the original' })).toBeNull()
})

test('it answers a question, who answers said before it is asked; where none can, why', async () => {
  const props = page({ items: [MLFLOW] })
  const ask = () => screen.getByRole('textbox', { name: 'Ask it something' })
  await userEvent.type(ask(), 'How do I name a version?')
  expect(ask()).toHaveAccessibleDescription('Answers on Codex · luna')
  await userEvent.keyboard('{Enter}')
  expect(props.onTry).toHaveBeenCalledWith('k1', 'How do I name a version?')
  expect(await screen.findByText('set_alias')).toBeInTheDocument()
  props.again({
    items: [item('k1', 'MLflow', 'https://mlflow.org/docs', { answers_refused: 'no provider is set up' })],
  })
  expect(ask()).toBeDisabled()
  expect(screen.getByText('No model can answer it: no provider is set up')).toBeInTheDocument()
})

test('Settings of a source keep what they do not show; a cost only where it is paid by use', async () => {
  const props = page({
    items: [item('k1', 'MLflow', 'https://mlflow.org/docs', { estimate: 1.234, per_token: true })],
    onSave: vi.fn().mockRejectedValueOnce(new ApiError(409, 'it is learning: wait')).mockResolvedValue(undefined),
  })
  await press('Settings')
  expect(screen.getByText('Learning it costs at most about $1.23.')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled()
  const pages = screen.getByRole('spinbutton', { name: 'Pages at most' })
  await userEvent.clear(pages)
  await userEvent.type(pages, '900')
  await press('Save')
  expect(await screen.findByRole('alert')).toHaveTextContent('it is learning: wait')
  expect(pages).toHaveValue(900)
  await press('Save')
  expect(props.onSave).toHaveBeenLastCalledWith('k1', { ...props.items![0].knowledge, max_pages: 900 })
  expect(await screen.findByText('Saved.')).toBeInTheDocument()
  // (A plan's or a CLI's use is not money: nothing is said of it.)
  props.again({ items: [item('k1', 'MLflow', 'https://mlflow.org/docs', { estimate: 1.234, per_token: false })] })
  expect(screen.queryByText(/costs at most/)).toBeNull()
})

test('a guide that does not hold all says what is left, and Learn more goes on; a version and a failure are said', () => {
  const code = { scanned: 90, symbols: 300, ranked: 40, in_guide: ['a.py'], left: [], stopped: 'its page limit' }
  const pages = Array.from({ length: 3 }, (_, at) => read(`docs/${at}.md`))
  const learned = { ...LEARNED.learned!, left: 9_000, unread: 4, guide_from: 1, pages, code, changed: 2 }
  const click = item('k1', 'Click', 'repo: https://github.com/pallets/click', {
    learned,
    version_warning: 'docs are for v2, the project has v1.4',
    failed: 'Codex isn’t answering',
  })
  page({ items: [{ ...click, project_id: null, knowledge: { ...click.knowledge, max_pages: 3 } }] })
  const said = panel('Click')
  expect(within(said).getByRole('button', { name: 'Learn more' })).toBeInTheDocument()
  expect(said).toHaveTextContent('Not learned: Codex isn’t answering')
  expect(said).toHaveTextContent('2 of them changed since the time before')
  expect(said).toHaveTextContent('In every project')
  expect(said).toHaveTextContent('Version: docs are for v2, the project has v1.4.')
  expect(said).toHaveTextContent('The guide is written from 1 of 3 pages so far. Learn more adds the rest.')
  expect(said).toHaveTextContent('1 of 40 code files are in the guide, stopped by its page limit.')
  expect(said).toHaveTextContent('It stopped at 3 pages: Settings has the limit.')
})

test('a learning held over the month’s budget asks to go on, from the panel and from the box', async () => {
  const props = page({
    items: [MLFLOW],
    onLearn: vi.fn().mockRejectedValueOnce(held).mockResolvedValue(undefined),
  })
  await press('Learn again')
  expect(await screen.findByRole('group', { name: 'Over this month’s budget' })).toHaveTextContent('Learn anyway?')
  expect(screen.getByRole('button', { name: 'Go on anyway' })).toHaveFocus()
  await press('Go on anyway')
  expect(props.onLearn).toHaveBeenLastCalledWith('k1', true)
  expect(screen.queryByRole('group', { name: 'Over this month’s budget' })).toBeNull()
  props.onLearn.mockRejectedValueOnce(held)
  await userEvent.type(box(), 'stripe webhooks{Enter}')
  props.again({ items: [MLFLOW, item('k3', 'stripe webhooks', 'research: stripe webhooks', UNLEARNED)] })
  expect(within(panel('stripe webhooks')).getByRole('button', { name: 'Go on anyway' })).toHaveFocus()
  await press('Cancel')
  expect(screen.queryByRole('button', { name: 'Go on anyway' })).toBeNull()
})

test('the guide is copied to another project; one there already is replaced only on the person’s yes', async () => {
  const props = page({
    items: [MLFLOW],
    otherProjects: [{ id: 'p2', name: 'shop' }] as Project[],
    onCopy: vi
      .fn()
      .mockRejectedValueOnce(new ApiError(409, 'there is a guide there already'))
      .mockResolvedValue(undefined),
  })
  await press('Copy to a project')
  await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Copy the guide to' }), 'shop')
  await press('Copy guide')
  await press('Replace it')
  expect(props.onCopy).toHaveBeenLastCalledWith('k1', 'p2', true)
  expect(await screen.findByText('Guide copied to shop.')).toBeInTheDocument()
})

test('Remove asks first and says what goes; a refusal is said, and the next newest is shown once it is gone', async () => {
  const props = page({
    items: [MLFLOW, { ...NOTES, project_id: null }],
    onDelete: vi.fn().mockRejectedValueOnce(new ApiError(409, 'it is learning: wait')).mockResolvedValue(undefined),
  })
  await press('Remove')
  const asked = screen.getByRole('alertdialog')
  expect(asked).toHaveTextContent(
    'notes is in every project: remove it from all of them? Its guide stays in the folder.',
  )
  await userEvent.click(within(asked).getByRole('button', { name: 'Remove' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('it is learning: wait')
  props.again({ items: [MLFLOW] })
  expect(panel('MLflow')).toBeInTheDocument()
})
