import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useLayoutEffect } from 'react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { api } from '../api/client'
import type { Command, FileHistory, GitChange, ProjectEntry, ProjectFound, View } from '../api/types'
import { resetStoreForTests, useApp } from '../state/store'
import { agent, command, convState, fileChange, toolCall, view } from '../test-fixtures'
import { Workspace } from './Workspace'
import { CANVAS, NO_TABS, tabShown } from './tabs'
import { handedOn, type Item, servedOf } from './views'
import { WorkTabs } from './WorkTabs'

const lead = agent('r1', 'running', { id: 'r1', name: 'Lead' })
const none = () => {}
const project = { id: 'p', root_path: 'C:/work/koloni' }
type Props = Omit<Parameters<typeof Workspace>[0], 'at'>
const props = (more: Partial<Props> = {}): Props => ({
  project,
  changes: [],
  views: [],
  fresh: [],
  agents: [lead],
  asked: { key: null, n: 0 },
  files: 'beside',
  onSeen: none,
  onRevert: async () => {},
  ...more,
})
/** As the page has it (WorkArea): the tabs, and what the one shown holds; `asked` as a button or "View diff" asks. */
function Shown({ asked, ...rest }: Props) {
  const middle = useApp(s => s.middles.p ?? NO_TABS)
  const filesAt = useApp(s => s.filesAt)
  useLayoutEffect(() => {
    useApp.setState({ projectId: 'p' })
    useApp.getState().openFiles(asked.key ?? undefined)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [asked.n])
  const conv = convState({
    agents: rest.agents,
    commands: rest.views.flatMap(v => (v.kind === 'server' ? [v.command] : [])),
  })
  return (
    <>
      <WorkTabs
        {...{ conv, roomy: true, space: true }}
        {...middle}
        fresh={rest.views
          .filter(v => rest.fresh.includes(v.id))
          .map(v => (v.kind === 'server' ? `preview:${v.id}` : v.path))}
        files="beside"
        onFiles={none}
      />
      <Workspace {...rest} at={tabShown(middle, conv)} asked={filesAt} />
    </>
  )
}
/** Opened on `key` (as a button or "View diff" asks), or on nothing. */
const panel = (more: Partial<Props> = {}, key: string | null = null) =>
  render(<Shown {...props({ asked: { key, n: 1 }, ...more })} />)

test('the same path in two tries opens the requested agent’s recorded diff', async () => {
  const agents = ['a', 'b'].map(id => agent('r1', 'completed', { id, name: `Coder ${id}` }))
  const fileChanges = agents.map(({ id }) =>
    fileChange(id, 'r1', {
      agent_id: id,
      path: 'src/a.py',
      status: 'discarded',
      diff: `@@ -1 +1 @@\n-old\n+try_${id}\n`,
    }),
  )
  useApp.setState({ conv: convState({ agents, fileChanges }) })
  panel({ agents }, 'copy:b/src/a.py')
  expect(await screen.findByRole('region', { name: 'src/a.py' })).toHaveTextContent('try_b')
  expect(screen.queryByText('try_a')).toBeNull()
})

test('a file an agent at work changed twice shows all its copy changed, not the last edit alone', async () => {
  const agents = [agent('r1', 'running', { id: 'c', name: 'Coder' })]
  const fileChanges = [fileChange('f2', 'r1', { agent_id: 'c', path: 'a.txt', diff: '@@ -9 +9 @@\n-x\n+last_edit\n' })]
  useApp.setState({ conv: convState({ agents, fileChanges }) })
  panel({ agents }, 'copy:c/a.txt')
  const shown = await screen.findByRole('region', { name: 'a.txt' })
  expect(shown.querySelector('.diff')?.textContent).toMatch(/a.*b/s)
  expect(screen.queryByText('last_edit')).toBeNull()
})

const entry = (name: string, kind: ProjectEntry['kind'] = 'file'): ProjectEntry => ({
  name,
  kind,
  size: kind === 'dir' ? null : 10,
  secret: name === '.env',
})
/** The project on disk, folder by folder ('' the root), and the files' text; the requests made, by address. */
let disk: Record<string, ProjectEntry[]> = {}
let texts: Record<string, Partial<{ text: string | null; binary: boolean; too_large: boolean }>> = {}
let asked: string[] = []
let viewsListed: View[] = []
/** What git says is changed (K-degisenler): null where the project has no git; and each file's diff against HEAD. */
let gitChanges: GitChange[] | null = null
let gitDiffs: Record<string, string> = {}
/** What Find a file finds. */
let found: ProjectFound = { paths: [], more: false }
/** The last works on record of each file (K-devir-4); null where none. */
let history: Record<string, FileHistory[]> = {}
beforeEach(() => {
  localStorage.clear()
  resetStoreForTests()
  history = {}
  disk = {
    '': [entry('node_modules', 'dir'), entry('src', 'dir'), entry('README.md'), entry('hello.py')],
    src: [entry('a.py')],
  }
  texts = { 'hello.py': { text: "print('hi')\n" } }
  asked = []
  viewsListed = []
  gitChanges = null
  gitDiffs = {}
  found = { paths: [], more: false }
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      asked.push(`${init?.method ?? 'GET'} ${url}`)
      const where = new URL(url, 'http://app')
      const path = where.searchParams.get('path') ?? ''
      if (where.pathname.endsWith('/changes')) return new Response(JSON.stringify(gitChanges), { status: 200 })
      if (where.pathname.endsWith('/files/find')) return new Response(JSON.stringify(found), { status: 200 })
      if (where.pathname.endsWith('/file-history'))
        return new Response(JSON.stringify(history[path] ?? null), { status: 200 })
      const body = where.pathname.endsWith('/files')
        ? (disk[path] ?? null)
        : where.pathname.endsWith('/file')
          ? { text: null, size: 10, binary: false, too_large: false, ...texts[path] }
          : where.pathname.endsWith('/changes/diff')
            ? { diff: gitDiffs[path] ?? '' }
            : where.pathname.endsWith('/views')
              ? viewsListed
              : where.pathname.endsWith('/copy')
                ? {
                    agent_id: 'c',
                    folder: null,
                    files: [
                      { path: 'a.txt', kind: 'modify', diff: '@@ -1 +1 @@\n-a\n+b\n', additions: 1, deletions: 1 },
                    ],
                  }
                : where.pathname.endsWith('/frame')
                  ? { frameable: true }
                  : {}
      return new Response(JSON.stringify(body), { status: body === null ? 404 : 200 })
    }),
  )
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const treeOf = () => screen.getByRole('tree', { name: 'Files' })
const treeItems = () =>
  within(treeOf())
    .getAllByRole('treeitem')
    .map(i => i.getAttribute('aria-label') ?? i.textContent)
/** The tabs over the middle: Canvas, Workspace, and the files'. */
const row = () => screen.getByRole('tablist', { name: 'Canvas, Workspace and open files' })
const workspace = () => within(row()).getByRole('tab', { name: /^Workspace/ })
const tabs = () =>
  within(row())
    .getAllByRole('tab')
    .map(t => t.textContent)
    .slice(2) // (Canvas and Workspace)
/** The × on a tab: drawn on it for the mouse, out of what a screen reader reads (Delete closes it from the keyboard). */
const closeOf = (name: string) =>
  userEvent.click(
    screen
      .getAllByRole('tab')
      .find(tab => tab.textContent === name)!
      .querySelector('.view-tab-close')!,
  )

// --- the tree (slice 42c §2) ---------------------------------------------------------------------

test('the root is the project folder’s name, with no section above it; its folders are read as they open, one level, and node_modules stays closed', async () => {
  panel()
  await waitFor(() => expect(treeItems()).toEqual(['koloni', 'node_modules', 'src', 'hello.py', 'README.md']))
  expect(within(treeOf()).getByRole('treeitem', { name: 'koloni' })).toHaveAttribute('aria-level', '1')
  expect(within(treeOf()).getByRole('treeitem', { name: 'node_modules' })).toHaveAttribute('aria-expanded', 'false')
  expect(asked.filter(a => a.includes('/files'))).toEqual(['GET /api/projects/p/files?path='])
  await userEvent.click(within(treeOf()).getByRole('treeitem', { name: 'src' }))
  await waitFor(() => expect(treeItems()).toEqual(['koloni', 'node_modules', 'src', 'a.py', 'hello.py', 'README.md']))
  expect(asked).toContain('GET /api/projects/p/files?path=src')
  // (no Artifacts, Images or Previews heading: nothing is served)
  expect(screen.queryByRole('treeitem', { name: /^(Artifacts|Images|Previews)/ })).not.toBeInTheDocument()
})

test('a file named like a secret is listed with that one word, and opens as any', async () => {
  disk = { ...disk, '': [...disk[''], entry('.env')] }
  texts = { ...texts, '.env': { text: 'TOKEN=made-up\n' } }
  panel()
  await userEvent.click(await within(treeOf()).findByRole('treeitem', { name: '.env secret' }))
  expect(tabs()).toEqual(['.env'])
  expect(await screen.findByText('TOKEN=made-up')).toBeInTheDocument()
})

test('a file git says was renamed is opened with the name it had, for lines of it asked about', async () => {
  gitChanges = [{ path: 'hello.py', status: 'R', was: '.env' }]
  gitDiffs = { 'hello.py': '@@ -1 +1 @@\n-A=1\n+A=2\n' }
  panel({}, 'hello.py')
  await waitFor(() => expect(document.querySelector('[data-ask="hello.py"]')).toHaveAttribute('data-ask-was', '.env'))
})

test('a note no preview is given of (one named like a secret) opens on its lines', async () => {
  disk = { ...disk, '': [...disk[''], entry('api-keys.md')] }
  texts = { ...texts, 'api-keys.md': { text: '# Where the keys are\n' } }
  const answer = vi.mocked(fetch).getMockImplementation()!
  vi.mocked(fetch).mockImplementation(async (url, init) =>
    String(url).includes('/raw/') ? new Response('{}', { status: 404 }) : answer(url, init),
  )
  panel({}, 'api-keys.md')
  expect(await screen.findByText('# Where the keys are')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'File' })).toHaveAttribute('aria-pressed', 'true')
})

test('asked for the shared folder, it opens the project and the folders down to it, and chooses it in view (B-163)', async () => {
  // (The user had closed the project's own folder before.)
  localStorage.setItem('koloni-files-folders-p', JSON.stringify({ '/koloni': false }))
  disk = {
    ...disk,
    '': [entry('.git', 'dir'), entry('.koloni', 'dir'), ...disk['']],
    '.koloni': [entry('shared', 'dir')],
    '.koloni/shared': [entry('notes.md')],
  }
  const scrolled = vi.fn(async () => {}) // (a promise, as newer browsers give)
  Element.prototype.scrollIntoView = scrolled // (jsdom has none)
  try {
    const { rerender } = panel({}, 'folder:.koloni/shared')
    await waitFor(() => expect(treeItems()).toContain('notes.md'))
    const shared = within(treeOf()).getByRole('treeitem', { name: 'shared' })
    expect(shared).toHaveAttribute('aria-expanded', 'true')
    expect(shared).toHaveAttribute('aria-selected', 'true')
    expect(shared).toHaveAttribute('tabindex', '0')
    await waitFor(() => expect(scrolled.mock.contexts).toContain(shared))
    // A file chosen, then the folder asked for again: one row is chosen, the folder's.
    rerender(<Shown {...props({ asked: { key: 'hello.py', n: 2 } })} />)
    rerender(<Shown {...props({ asked: { key: 'folder:.koloni/shared', n: 3 } })} />)
    expect(within(treeOf()).getByRole('treeitem', { name: 'shared' })).toHaveAttribute('aria-selected', 'true')
    expect(
      within(treeOf())
        .getAllByRole('treeitem')
        .filter(i => i.getAttribute('aria-selected') === 'true'),
    ).toHaveLength(1)
  } finally {
    delete (Element.prototype as Partial<Element>).scrollIntoView
  }
})

test('a change that comes reads the open folders again, and keeps their rows - and the focus - till the answer comes', async () => {
  const { rerender } = panel()
  const row = await within(treeOf()).findByRole('treeitem', { name: 'hello.py' })
  row.focus()
  let answer = (_: Response) => {}
  vi.stubGlobal(
    'fetch',
    vi.fn(() => new Promise<Response>(done => (answer = done))),
  )
  rerender(
    <Shown
      {...props({
        asked: { key: null, n: 1 },
        changes: [fileChange('f1', 'r1', { path: 'new.txt', kind: 'create', status: 'proposed' })],
      })}
    />,
  )
  await waitFor(() => expect(fetch).toHaveBeenCalledWith('/api/projects/p/files?path=', expect.anything()))
  expect(within(treeOf()).getByRole('treeitem', { name: 'hello.py' })).toHaveFocus()
  await act(async () => answer(new Response(JSON.stringify([entry('hello.py'), entry('new.txt')]), { status: 200 })))
  await waitFor(() => expect(within(treeOf()).queryByRole('treeitem', { name: 'README.md' })).not.toBeInTheDocument())
  expect(within(treeOf()).getByRole('treeitem', { name: 'hello.py' })).toHaveFocus()
})

test('three changes to one file are one row, and only the latest is shown; each says in a word what became of it; its folders dotted and open', async () => {
  const changes = [
    fileChange('f1', 'r1', {
      path: 'src/a.py',
      status: 'applied',
      diff: '@@ -1 +1 @@\n-one\n+two\n',
      created_at: '2026-10-05T10:00:01Z',
    }),
    fileChange('f2', 'r1', {
      path: 'src\\a.py',
      status: 'applied',
      diff: '@@ -1 +1 @@\n-two\n+three\n',
      created_at: '2026-10-05T10:00:02Z',
    }),
    fileChange('f3', 'r1', {
      path: 'src/a.py',
      status: 'proposed',
      diff: '@@ -1 +1 @@\n-three\n+four\n',
      created_at: '2026-10-05T10:00:03Z',
    }),
    fileChange('f4', 'r1', { path: 'new.txt', kind: 'create', status: 'applied', diff: '@@ -0,0 +1 @@\n+fresh\n' }),
    fileChange('f5', 'r1', { path: 'old.txt', kind: 'delete', status: 'proposed', diff: '@@ -1 +0,0 @@\n-gone\n' }),
  ]
  disk[''].push(entry('new.txt'))
  panel({ changes }, 'src/a.py')
  await waitFor(() => expect(treeItems()).toContain('a.py changed, Proposed'))
  expect(treeItems()).toEqual([
    'koloni changed',
    'node_modules',
    'src changed',
    'a.py changed, Proposed',
    'hello.py',
    'new.txt new, Applied',
    'old.txt deleted, Proposed',
    'README.md',
  ])
  const row = within(treeOf()).getByRole('treeitem', { name: /^a\.py/ })
  expect(row).toHaveTextContent(/^a\.pychanged$/)
  expect(within(treeOf()).getByRole('treeitem', { name: /^new\.txt/ })).toHaveTextContent(/^new\.txtnew$/)
  // Only the latest diff is shown.
  expect(screen.getByText('four')).toBeInTheDocument()
  expect(screen.queryByText('two')).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Approve' })).toBeNull()
  expect(tabs()).toEqual(['a.py'])
  expect(screen.queryByText('2 files wait')).toBeNull()
})

test('a change the server says is gone from disk says so; a file the listing leaves out does not (B-55)', async () => {
  const changes = [
    fileChange('f1', 'r1', { path: 'first.txt', kind: 'create', status: 'applied', gone: true }),
    fileChange('f2', 'r1', { path: 'src/greet.py', status: 'applied', gone: true }),
    fileChange('f3', 'r1', { path: 'hello.py', status: 'applied' }),
    fileChange('f4', 'r1', { path: '.env.example', kind: 'create', status: 'applied' }),
  ]
  panel({ changes })
  await waitFor(() => expect(treeItems()).toContain('first.txt new, Applied, not on disk now'))
  await waitFor(() => expect(treeItems()).toContain('greet.py changed, Applied, not on disk now'))
  expect(treeItems()).toEqual(expect.arrayContaining(['hello.py changed, Applied', '.env.example new, Applied']))
  expect(within(treeOf()).getByRole('treeitem', { name: /^first\.txt/ })).toHaveTextContent(/^first\.txtgone$/)
})

test('on Windows a file is one row whatever case its path is written in, named as it is on disk', async () => {
  vi.spyOn(navigator, 'userAgent', 'get').mockReturnValue('Mozilla/5.0 (Windows NT 10.0; Win64; x64)')
  panel({ changes: [fileChange('f1', 'r1', { path: 'Hello.PY', status: 'proposed' })] }, 'hello.py')
  expect(await within(treeOf()).findByRole('treeitem', { name: 'hello.py changed, Proposed' })).toBeInTheDocument()
  expect(within(treeOf()).getAllByRole('treeitem', { name: /^hello\.py/i })).toHaveLength(1)
  expect(tabs()).toEqual(['hello.py'])
})

// --- the file on the right (slice 42c §3) -------------------------------------------------------------

test('a string over several lines of a file is coloured on each of them (K-42a)', async () => {
  texts['hello.py'] = { text: 'x = """one\ntwo\nthree"""\ny = 1\n' }
  panel({}, 'hello.py')
  await screen.findByText('4')
  const lines = Array.from(document.querySelectorAll('.diff-line .diff-text'), line =>
    Boolean(line.querySelector('.hljs-string')),
  )
  expect(lines).toEqual([true, true, true, false])
})

test('any other file is its code, read only: numbered and coloured; one not text, or too large, says so', async () => {
  texts['big.log'] = { too_large: true }
  texts['pic.bin'] = { binary: true }
  disk[''].push(entry('big.log'), entry('pic.bin'))
  panel({}, 'hello.py')
  expect(await screen.findByText('1')).toHaveClass('diff-no')
  expect(document.querySelector('.diff-text .hljs-built_in')).toHaveTextContent('print')
  expect(asked).toContain('GET /api/projects/p/file?path=hello.py')
  await userEvent.click(await within(treeOf()).findByRole('treeitem', { name: 'big.log' }))
  expect(await screen.findByText('Too large to show: over 256 KB.')).toBeInTheDocument()
  await userEvent.click(within(treeOf()).getByRole('treeitem', { name: 'pic.bin' }))
  expect(await screen.findByText('Not text: there is no code to show.')).toBeInTheDocument()
})

test('a page of the project: Preview, framed by slice 39’s rules from the project’s own address, its script run only once asked; File is its text', async () => {
  disk[''].push(entry('page.html'))
  texts['page.html'] = { text: '<p>hi</p>\n' }
  panel({}, 'page.html')
  const frame = () => document.querySelector('iframe')!
  expect(frame().getAttribute('src')).toBe('/api/projects/p/raw/page.html')
  expect(frame().getAttribute('sandbox')).toBe('')
  expect(screen.getByRole('button', { name: 'Preview' })).toHaveAttribute('aria-pressed', 'true')
  await userEvent.click(screen.getByRole('button', { name: 'Run once' }))
  expect(frame().getAttribute('sandbox')).toBe('allow-scripts')
  await userEvent.click(screen.getByRole('button', { name: 'File' }))
  expect(document.querySelector('iframe')).toBeNull()
  expect(await screen.findByText('1')).toHaveClass('diff-no')
  expect(document.querySelector('.hljs-tag')).not.toBeNull()
})

test('a page an agent wrote is previewed from its view (the text not on disk yet), its script on a click, and goes on running when written again; a changed one opens on its diff', async () => {
  const written = view('v2', 'site/page.html', { note: 'the new page' })
  const { rerender } = render(<Shown {...props({ views: [written], asked: { key: 'site/page.html', n: 1 } })} />)
  const frame = () => document.querySelector('iframe')!
  expect(frame()).toHaveAttribute('title', 'site/page.html')
  expect(frame().getAttribute('src')).toBe('/api/conversations/c1/views/v2/page.html?v=sha-v2-proposed')
  expect(screen.getByText(/the new page/)).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Run once' }))
  expect(frame().getAttribute('sandbox')).toBe('allow-scripts')
  rerender(
    <Shown {...props({ views: [{ ...written, sha: 'sha-v2-again' }], asked: { key: 'site/page.html', n: 1 } })} />,
  )
  expect(frame().getAttribute('src')).toBe('/api/conversations/c1/views/v2/page.html?v=sha-v2-again-proposed')
  expect(frame().getAttribute('sandbox')).toBe('allow-scripts')
  // with a change to it, it opens on the diff; Preview a click away
  rerender(
    <Shown
      {...props({
        views: [written],
        changes: [
          fileChange('f1', 'r1', { path: 'site/page.html', status: 'proposed', diff: '@@ -0,0 +1 @@\n+<p>hi</p>\n' }),
        ],
        asked: { key: 'site/page.html', n: 2 },
      })}
    />,
  )
  expect(screen.getByRole('button', { name: 'Changes' })).toHaveAttribute('aria-pressed', 'true')
  expect(document.querySelector('iframe')).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Preview' }))
  expect(document.querySelector('iframe')).not.toBeNull()
  expect(screen.queryByRole('button', { name: 'Approve' })).toBeNull()
})

test('K-39-betik: a page’s script is asked about - Run once, Always run in this chat, Don’t run - and always runs, until Ask each time', async () => {
  const frame = () => document.querySelector('iframe')!
  const { unmount } = panel({ views: [view('v1', 'a.html')] }, 'a.html')
  const ask = screen.getByRole('group', { name: 'Run its script?' })
  expect(
    within(ask)
      .getAllByRole('button')
      .map(b => b.textContent),
  ).toEqual(['Run once', 'Always run in this chat', 'Don’t run'])
  // Don't run: the page stays drawn, without its script, and the ask goes
  await userEvent.click(within(ask).getByRole('button', { name: 'Don’t run' }))
  expect(screen.queryByRole('group', { name: 'Run its script?' })).toBeNull()
  expect(frame().getAttribute('sandbox')).toBe('')
  // B-168: a slim line says so, and Run once is still there; ran once, Ask each time draws it again without it
  const said = () => screen.getByRole('group', { name: 'Its script' })
  expect(said()).toHaveTextContent('Script not run.')
  await userEvent.click(within(said()).getByRole('button', { name: 'Run once' }))
  expect(frame().getAttribute('sandbox')).toBe('allow-scripts')
  expect(said()).toHaveTextContent('Script ran once.')
  expect(
    within(said())
      .getAllByRole('button')
      .map(b => b.textContent),
  ).toEqual(['Ask each time'])
  await userEvent.click(within(said()).getByRole('button', { name: 'Ask each time' }))
  expect(frame().getAttribute('sandbox')).toBe('')
  expect(within(screen.getByRole('group', { name: 'Run its script?' })).getAllByRole('button')).toHaveLength(3)
  expect(asked.some(a => a.startsWith('PATCH'))).toBe(false) // (once is this page's, never the chat's)
  unmount()

  // Always run in this chat: kept on the conversation; its pages run, and the same place turns it off
  useApp.setState({ conv: convState() })
  const id = useApp.getState().conv!.conversation.id
  panel({ views: [view('v1', 'a.html')] }, 'a.html')
  // (what the choice is about, said where it is made: the preview is the one place it is set, 0.1.11)
  expect(screen.getByRole('group', { name: 'Run its script?' })).toHaveTextContent(
    'Its script runs only if you say: a script could send what is on the page out of KOLONİ.',
  )
  await userEvent.click(screen.getByRole('button', { name: 'Always run in this chat' }))
  expect(asked).toContain(`PATCH /api/conversations/${id}`)
  expect(JSON.parse(String(vi.mocked(fetch).mock.calls.at(-1)![1]!.body))).toEqual({ page_scripts: true })
  act(() =>
    useApp.setState(s => ({ conv: { ...s.conv!, conversation: { ...s.conv!.conversation, page_scripts: true } } })),
  )
  expect(frame().getAttribute('sandbox')).toBe('allow-scripts')
  const on = screen.getByRole('group', { name: 'Its script' })
  expect(on).toHaveTextContent('Scripts run in this chat without asking.')
  await userEvent.click(within(on).getByRole('button', { name: 'Ask each time' }))
  expect(JSON.parse(String(vi.mocked(fetch).mock.calls.at(-1)![1]!.body))).toEqual({ page_scripts: false })
  // Off as the server says: the page is drawn again without its script, and asked about.
  act(() =>
    useApp.setState(s => ({ conv: { ...s.conv!, conversation: { ...s.conv!.conversation, page_scripts: false } } })),
  )
  expect(frame().getAttribute('sandbox')).toBe('')
  expect(screen.getByRole('group', { name: 'Run its script?' })).toBeInTheDocument()
})

test('K-39-betik: Always runs only this chat’s own pages - a page of the project it never made is asked about still', async () => {
  useApp.setState({ conv: convState() })
  act(() =>
    useApp.setState(s => ({ conv: { ...s.conv!, conversation: { ...s.conv!.conversation, page_scripts: true } } })),
  )
  disk[''].push(entry('docs.html'))
  panel({}, 'docs.html')
  expect(document.querySelector('iframe')!.getAttribute('sandbox')).toBe('')
  const ask = screen.getByRole('group', { name: 'Run its script?' })
  // It says Always is on and why this page asks; and Always is turned off from here too (a preview is the one place it
  // is set, 0.1.11) - "Ask each time" stays the page's own word.
  expect(ask).toHaveTextContent(
    /^Always is on in this chat for the pages its agents show; this page is not one of them/,
  )
  expect(
    within(ask)
      .getAllByRole('button')
      .map(b => b.textContent),
  ).toEqual(['Run once', 'Turn off Always', 'Don’t run'])
  await userEvent.click(within(ask).getByRole('button', { name: 'Turn off Always' }))
  expect(JSON.parse(String(vi.mocked(fetch).mock.calls.at(-1)![1]!.body))).toEqual({ page_scripts: false })
})

test('a drawing is framed too, never with its script; a picture is a picture, with nothing to switch to; one too large is not loaded', async () => {
  panel(
    {
      views: [
        view('v1', 'd.svg', { kind: 'svg' }),
        view('v2', 'chart.png', { kind: 'image', status: 'shown' }),
        view('v3', 'big.png', { kind: 'image', too_large: true }),
      ],
    },
    'd.svg',
  )
  expect(document.querySelector('iframe[title="d.svg"]')?.getAttribute('sandbox')).toBe('')
  expect(screen.queryByRole('group', { name: 'Run its script?' })).not.toBeInTheDocument()
  await userEvent.click(within(treeOf()).getByRole('treeitem', { name: /^chart\.png/ }))
  expect(screen.getByRole('img', { name: 'chart.png' })).toHaveAttribute(
    'src',
    '/api/conversations/c1/views/v2/chart.png?v=sha-v2-shown',
  )
  expect(screen.queryByRole('button', { name: 'File' })).not.toBeInTheDocument()
  await userEvent.click(within(treeOf()).getByRole('treeitem', { name: /^big\.png/ }))
  expect(screen.getByText(/Too large to show/)).toBeInTheDocument()
  expect(screen.queryByRole('img')).not.toBeInTheDocument()
})

test('a page that goes elsewhere by itself - a second load at the same address - is taken off, and the user told', () => {
  panel({ views: [view('v1', 'p.html')] }, 'p.html')
  const frame = document.querySelector('iframe')!
  fireEvent.load(frame) // its own load
  expect(document.querySelector('iframe')).not.toBeNull()
  fireEvent.load(frame) // and once more, the address unchanged: it went somewhere
  expect(document.querySelector('iframe')).toBeNull()
  expect(screen.getByText('The page tried to go elsewhere; it was stopped.')).toBeInTheDocument()
})

test('a note is read as Markdown, not framed', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => new Response(url.includes('/views/') ? '# Plan\n\n- one' : '[]', { status: 200 })),
  )
  panel({ views: [view('v1', 'notes.md', { kind: 'md' })] }, 'notes.md')
  expect(await screen.findByRole('heading', { name: 'Plan' })).toBeInTheDocument()
  expect(document.querySelector('iframe')).toBeNull()
})

// --- the window ---------------------------------------------------------------------------------------

test('on the Canvas nothing of it runs or is read', () => {
  const { container } = render(<Workspace {...props({ views: [view('v1', 'p.html')] })} at={CANVAS} />)
  expect(container).toBeEmptyDOMElement()
  expect(asked).toEqual([])
})

test('tabs: a file picked in the tree comes on a tab; a dot marks one new till it is opened; × or Delete closes a tab, the file stays in the tree', async () => {
  const onSeen = vi.fn()
  panel({ views: [view('v1', 'a.html'), view('v2', 'b.svg', { kind: 'svg' })], fresh: ['v2'], onSeen }, 'a.html')
  expect(onSeen).not.toHaveBeenCalled() // (a.html was not new)
  const b = within(treeOf()).getByRole('treeitem', { name: 'b.svg new Proposed' })
  await userEvent.click(b)
  expect(tabs()).toEqual(['a.html', 'b.svg'])
  expect(screen.getByRole('tab', { name: 'b.svg' })).toHaveAttribute('aria-selected', 'true')
  expect(document.querySelector('iframe')).toHaveAttribute('title', 'b.svg')
  expect(onSeen).toHaveBeenLastCalledWith(['v2'])
  await closeOf('a.html')
  expect(tabs()).toEqual(['b.svg'])
  screen.getByRole('tab', { name: 'b.svg' }).focus()
  await userEvent.keyboard('{Delete}')
  expect(tabs()).toEqual([])
  expect(workspace()).toHaveAttribute('aria-selected', 'true')
  expect(await screen.findByRole('heading', { name: 'Nothing changed' })).toBeInTheDocument()
  expect(within(treeOf()).getByRole('treeitem', { name: /^b\.svg/ })).toBeInTheDocument()
  expect(within(row()).queryAllByRole('button')).toEqual([])
})

// --- slice 42b: Previews - what an agent's command serves, live --------------------------------------

const server = (id: string, over: Partial<Command> = {}) =>
  command(id, 'r1', {
    command: 'npm run dev',
    keep_running: true,
    status: 'running',
    exit_code: null,
    ended_at: null,
    preview_url: 'http://localhost:5173/',
    ...over,
  })
const served = (...commands: Command[]): Item[] => servedOf(convState({ commands }))

test('a server’s page is framed from its own address and origin, with its scripts and forms - never moving the app nor opening windows; Reload, Open in browser and Stop', async () => {
  panel({ views: served(server('k1')) }, 'preview:k1')
  const frame = () => document.querySelector('iframe')!
  expect(frame()).toHaveAttribute('title', 'Preview of http://localhost:5173/')
  expect(frame()).toHaveAttribute('src', 'http://localhost:5173/')
  expect(frame().getAttribute('sandbox')).toBe('allow-scripts allow-same-origin allow-forms')
  expect(screen.getByRole('tab', { name: 'localhost:5173' })).toHaveAttribute('aria-selected', 'true')
  expect(screen.getByRole('status')).toHaveTextContent('running')
  const link = screen.getByRole('link', { name: 'Open in browser' })
  expect(link).toHaveAttribute('href', 'http://localhost:5173/')
  expect(link).toHaveAttribute('target', '_blank')
  expect(link).toHaveAttribute('rel', 'noopener noreferrer')
  await waitFor(() => expect(asked).toContain('GET /api/commands/k1/frame'))
  const before = frame()
  await userEvent.click(screen.getByRole('button', { name: 'Reload' }))
  expect(frame()).not.toBe(before)
  await userEvent.click(screen.getByRole('button', { name: 'Stop' }))
  expect(asked).toContain('POST /api/commands/k1/stop')
  // Previews, above the project's tree
  expect(treeItems().slice(0, 3)).toEqual(['Previews', 'localhost:5173 running', 'koloni'])
})

test('a server that does not allow being framed is not framed: it is offered in the browser', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(
      async (url: string) =>
        new Response(JSON.stringify(url.endsWith('/frame') ? { frameable: false } : []), { status: 200 }),
    ),
  )
  panel({ views: served(server('k1')) }, 'preview:k1')
  expect(await screen.findByText('This server does not allow being shown here.')).toBeInTheDocument()
  expect(document.querySelector('iframe')).toBeNull()
  // (offered beside the words, as in the header)
  expect(screen.getAllByRole('link', { name: 'Open in browser' }).map(a => a.getAttribute('href'))).toEqual([
    'http://localhost:5173/',
    'http://localhost:5173/',
  ])
})

test('a server starting, stopped, or left when KOLONİ closed says so, and frames nothing', () => {
  const { unmount } = panel({ views: served(server('k1', { preview_url: null })) }, 'preview:k1')
  expect(screen.getByRole('status')).toHaveTextContent('starting…')
  expect(screen.getByText('Waiting for the address it serves on…')).toBeInTheDocument()
  expect(screen.getByRole('tab', { name: 'npm run dev' })).toBeInTheDocument()
  unmount()
  panel(
    {
      views: served(
        server('k2', { status: 'killed' }),
        server('k3', { status: 'interrupted', preview_url: 'http://127.0.0.1:3000' }),
      ),
    },
    'preview:k3',
  )
  expect(screen.getByRole('status')).toHaveTextContent('stopped when KOLONİ closed')
  expect(screen.getByText('It is not running any more.')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Stop' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Reload' })).not.toBeInTheDocument()
  expect(document.querySelector('iframe')).toBeNull()
  expect(treeItems().slice(0, 3)).toEqual([
    'Previews',
    '127.0.0.1:3000 stopped when KOLONİ closed',
    'localhost:5173 stopped',
  ])
})

test('a server on the app’s own port is never framed - it would be the app’s own origin; the status reads first', () => {
  panel({ views: served(server('k1', { preview_url: `http://localhost:${location.port}/` })) }, 'preview:k1')
  expect(document.querySelector('iframe')).toBeNull()
  expect(screen.getByText('It serves on KOLONİ’s own port: it is not shown here.')).toBeInTheDocument()
  expect(screen.getAllByRole('link', { name: 'Open in browser' })).toHaveLength(2)
  // (the status first: the address and who started it are what is cut short in a narrow header)
  expect(document.querySelector('.view-where p')!.firstElementChild).toHaveAttribute('role', 'status')
})

test('B-165: two tabs of one name say the folder', async () => {
  const views = [view('v1', 'index.html', { status: 'applied' }), view('v2', 'game/index.html', { status: 'shown' })]
  panel({ views }, 'game/index.html')
  expect(tabs()).toEqual(['index.html'])
  expect(within(row()).getByRole('tab', { name: 'index.html' })).toHaveAttribute('title', 'game/index.html')
  // The root's index.html beside it: the one in game/ says so.
  await userEvent.click(
    within(treeOf())
      .getAllByRole('treeitem', { name: /^index\.html/ })
      .find(item => item.getAttribute('title') === 'index.html')!,
  )
  expect(tabs()).toEqual(['game/index.html', 'index.html'])
})

test('the last page shown opens on its preview regardless of its change status', () => {
  const shown = toolCall('t1', 'r1', 'show', 'succeeded', JSON.stringify({ path: 'game/index.html' }), {
    result: 'shown: game/index.html is in the view beside the chat',
  })
  useApp.setState({ conv: convState({ toolCalls: [shown] }) })
  const at = (status: 'applied' | 'proposed') =>
    panel(
      {
        views: [view('v2', 'game/index.html', { status })],
        changes: [fileChange('f1', 'r1', { path: 'game/index.html', status })],
      },
      'game/index.html',
    )
  const { unmount } = at('applied')
  expect(screen.getByRole('button', { name: 'Preview' })).toHaveAttribute('aria-pressed', 'true')
  expect(screen.getByRole('button', { name: 'Changes' })).toHaveAttribute('aria-pressed', 'false')
  unmount()
  at('proposed')
  expect(screen.getByRole('button', { name: 'Preview' })).toHaveAttribute('aria-pressed', 'true')
})

test('a file read on its changes opens to be read once an agent shows it', async () => {
  const conv = convState({ toolCalls: [] })
  useApp.setState({ conv })
  panel(
    {
      views: [view('v2', 'todo.md', { status: 'applied' })],
      changes: [fileChange('f1', 'r1', { path: 'todo.md', status: 'applied' })],
    },
    'todo.md',
  )
  expect(screen.getByRole('button', { name: 'Changes' })).toHaveAttribute('aria-pressed', 'true')
  const shown = toolCall('t1', 'r1', 'show', 'succeeded', JSON.stringify({ path: 'todo.md' }), {
    result: 'shown: todo.md is in the view beside the chat',
  })
  await act(async () => useApp.setState({ conv: { ...conv, toolCalls: [shown] } }))
  expect(screen.getByRole('button', { name: 'Preview' })).toHaveAttribute('aria-pressed', 'true')
})

test('K-belge-ciktilari: an output asked for from the canvas opens on its preview, though changed; a pdf is the browser’s own viewer, in no sandbox, only once asked', async () => {
  const changes = [fileChange('f1', 'r1', { path: 'deck.html', status: 'applied' })]
  const { unmount } = panel(
    { views: [view('v1', 'deck.html', { status: 'applied' })], changes },
    'preview-of:deck.html',
  )
  expect(screen.getByRole('button', { name: 'Preview' })).toHaveAttribute('aria-pressed', 'true')
  unmount()
  panel({ views: [view('v2', 'out/report.pdf', { kind: 'pdf', status: 'shown' })] }, 'preview-of:out/report.pdf')
  // (Not by itself: a flaw in the viewer would run as KOLONİ.)
  expect(document.querySelector('iframe')).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Open the PDF preview' }))
  const frame = document.querySelector('iframe')!
  expect(frame.getAttribute('src')).toBe('/api/conversations/c1/views/v2/report.pdf?v=sha-v2-shown')
  expect(frame.hasAttribute('sandbox')).toBe(false)
  expect(screen.queryByRole('button', { name: 'Run once' })).toBeNull()
  // A link in it the frame followed - a second load - takes it off.
  fireEvent.load(frame)
  expect(document.querySelector('iframe')).not.toBeNull()
  fireEvent.load(frame)
  expect(document.querySelector('iframe')).toBeNull()
  expect(screen.getByText('The PDF tried to go elsewhere; it was stopped.')).toBeInTheDocument()
})

test('a Word document, a workbook, a deck or a 3D model has no preview: it opens as any file not text, from its output too', async () => {
  for (const [name, kind] of [
    ['plan.docx', 'docx'],
    ['sums.xlsx', 'xlsx'],
    ['deck.pptx', 'pptx'],
  ] as const) {
    texts[name] = { binary: true }
    const { unmount } = panel({ views: [view(name, name, { kind, status: 'shown' })] }, `preview-of:${name}`)
    expect(await screen.findByText('Not text: there is no code to show.')).toBeInTheDocument()
    expect(document.querySelector('iframe')).toBeNull()
    expect(screen.queryByRole('button', { name: 'Preview' })).toBeNull()
    unmount()
  }
  texts['part.stl'] = { binary: true }
  disk[''].push(entry('part.stl'))
  panel({}, 'part.stl')
  expect(await screen.findByText('Not text: there is no code to show.')).toBeInTheDocument()
  expect(document.querySelector('iframe, canvas')).toBeNull()
})

test('an agent’s document still only in its working copy is read there, with the page’s key, not said unreadable', async () => {
  const plain = vi.mocked(fetch).getMockImplementation()!
  localStorage.setItem('koloni-key', 'k')
  const docx = view('d1', 'report.docx', { kind: 'docx', status: 'shown' })
  const notes = view('n1', 'notes.txt', { kind: 'md', status: 'shown' })
  vi.mocked(fetch).mockImplementation(async (url, init) => {
    const where = new URL(String(url), 'http://app')
    // Not in the project yet: its file there is none.
    if (where.pathname.endsWith('/file')) return new Response('{"detail":"no such file"}', { status: 404 })
    if (where.pathname === new URL(docx.url, 'http://app').pathname)
      return new Response(new Uint8Array([0x50, 0x4b, 0x03, 0x04, 0x00, 0x00, 0xff]), { status: 200 })
    if (where.pathname === new URL(notes.url, 'http://app').pathname) return new Response('one\ntwo\n', { status: 200 })
    return plain(url, init)
  })
  const { unmount } = panel({ views: [docx] }, 'preview-of:report.docx')
  expect(await screen.findByText('Not text: there is no code to show.')).toBeInTheDocument()
  expect(screen.queryByText('It could not be read.')).toBeNull()
  const read = vi.mocked(fetch).mock.calls.find(([url]) => String(url).startsWith(docx.url))!
  expect(new Headers(read[1]?.headers).get('X-KOLONI-Key')).toBe('k')
  unmount()
  // An agent's text file there is shown as its code, from the copy too.
  panel({ views: [notes] }, 'notes.txt')
  expect(await screen.findByText('two')).toBeInTheDocument()
})

// --- the Changes tab (K-degisenler)---------------------------------------------------------------

const listTabs = () => within(screen.getByRole('group', { name: 'Files to list' })).getAllByRole('button')

/** The Changes tree's rows as a screen reader names them; an agent's line with its time as `T`. */
const changeItems = () =>
  within(screen.getByRole('tree', { name: 'Changed' }))
    .getAllByRole('treeitem')
    .map(i => (i.getAttribute('aria-label') ?? '').replace(/^[^·]*\d:\d\d[^·]* · /, 'T · '))

test('K-degisenler, sample A: Changed groups what changed by what you have to do - this chat’s under its agent, git’s other files on their own - in words, no letters; a click opens the diff against HEAD; the count is in the label', async () => {
  gitChanges = [
    { path: 'src/a.py', status: 'M' },
    { path: 'new.txt', status: '?' },
    { path: 'gone.txt', status: 'D' },
  ]
  gitDiffs = { 'new.txt': '@@ -0,0 +1 @@\n+fresh\n' }
  texts['new.txt'] = { text: 'fresh\n' }
  panel({ changes: [fileChange('f1', 'r1', { path: 'src/a.py', status: 'applied' })] })
  // (no count till git answered)
  await waitFor(() => expect(listTabs().map(t => t.textContent)).toEqual(['All files', 'Changed 3']))
  expect(screen.getByRole('tree', { name: 'Files' })).toBeInTheDocument()
  await userEvent.click(listTabs()[1])
  expect(screen.getByRole('status')).toHaveTextContent('Since the last commit.')
  expect(changeItems()).toEqual([
    'In the project · 1',
    'T · Orchestrator',
    'a.py in src changed',
    'Not by an agent · 2',
    'gone.txt deleted',
    'new.txt new, not in git',
  ])
  const tree = screen.getByRole('tree', { name: 'Changed' })
  expect(within(tree).getByRole('treeitem', { name: 'In the project · 1' })).toHaveAttribute('aria-level', '1')
  const row = within(tree).getByRole('treeitem', { name: /^a\.py/ })
  expect(row).toHaveAttribute('aria-level', '3')
  expect(row.querySelector('.tree-where')).toHaveTextContent('src')
  expect(row.querySelector('.tree-meta')).toHaveTextContent('changed')
  expect(tree.textContent).not.toMatch(/\b[MADR?]\b/)
  expect(JSON.parse(localStorage.getItem('koloni-files-list') ?? '')).toBe('changes')
  await userEvent.click(within(tree).getByRole('treeitem', { name: /^new\.txt/ }))
  expect(tabs()).toEqual(['new.txt'])
  expect(await screen.findByText('fresh')).toBeInTheDocument()
  expect(asked).toContain('GET /api/projects/p/changes/diff?path=new.txt')
  expect(document.querySelector('.diff-add')).not.toBeNull()
  // Back to all files; the list is remembered. The file stays as it is looked at, whichever list it came from.
  expect(listTabs()[1]).toHaveAttribute('aria-pressed', 'true')
  await userEvent.click(listTabs()[0])
  expect(listTabs()[0]).toHaveAttribute('aria-pressed', 'true')
  expect(screen.getByRole('tree', { name: 'Files' })).toBeInTheDocument()
  expect(JSON.parse(localStorage.getItem('koloni-files-list') ?? '')).toBe('files')
  expect(asked).not.toContain('GET /api/projects/p/file?path=new.txt')
  await userEvent.click(screen.getByRole('button', { name: 'File' }))
  await waitFor(() => expect(asked).toContain('GET /api/projects/p/file?path=new.txt'))
  expect(document.querySelector('.diff-add')).toBeNull()
})

test('K-degisenler, sample A: with no git, Changed is this chat’s own record and says so plainly; Closed starts shut; nothing changed says so', async () => {
  localStorage.setItem('koloni-files-list', JSON.stringify('changes'))
  const { rerender } = panel({
    changes: [
      fileChange('f1', 'r1', { path: 'src/a.py', status: 'proposed' }),
      fileChange('f2', 'r1', { path: 'old.txt', status: 'rejected', diff: '+b' }),
    ],
  })
  // (what is closed is not counted)
  await waitFor(() => expect(listTabs()[1]).toHaveTextContent('Changed 1'))
  expect(screen.getByRole('status')).toHaveTextContent(
    'No git here, or it did not answer in time: this is what this chat’s agents changed. Your own edits are not listed.',
  )
  expect(changeItems()).toEqual(['Proposed · 1', 'T · Orchestrator', 'a.py in src changed', 'Closed · 1'])
  const closed = within(screen.getByRole('tree', { name: 'Changed' })).getByRole('treeitem', { name: 'Closed · 1' })
  expect(closed).toHaveAttribute('aria-expanded', 'false')
  await userEvent.click(closed)
  expect(changeItems()).toEqual([
    'Proposed · 1',
    'T · Orchestrator',
    'a.py in src changed',
    'Closed · 1',
    'T · Orchestrator',
    'old.txt changed, you said no',
  ])
  expect(JSON.parse(localStorage.getItem('koloni-changes-open') ?? '')).toEqual({ '/Closed': true })
  await userEvent.click(within(screen.getByRole('tree', { name: 'Changed' })).getByRole('treeitem', { name: /^a\.py/ }))
  expect(screen.queryByRole('button', { name: 'Approve' })).toBeNull()
  rerender(<Shown {...props({ changes: [] })} />)
  await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('Nothing changed.'))
  expect(listTabs()[1]).toHaveTextContent(/^Changed$/)
})

test('K-degisenler, sample A: "Show folders as a tree" puts the files in their folders, open at first, a shut one remembered in this browser; unticked, each file has its folder after it; the count stays', async () => {
  localStorage.setItem('koloni-files-list', JSON.stringify('changes'))
  gitChanges = [
    { path: 'src/a.py', status: 'M' },
    { path: 'new.txt', status: '?' },
    { path: 'src/sub/b.py', status: 'A' },
  ]
  panel()
  await waitFor(() => expect(listTabs()[1]).toHaveTextContent('Changed 3'))
  const asTree = screen.getByRole('checkbox', { name: 'Show folders as a tree' })
  expect(asTree).not.toBeChecked()
  expect(changeItems()).toEqual([
    'Not by an agent · 3',
    'a.py in src changed',
    'b.py in src/sub new',
    'new.txt new, not in git',
  ])
  const rows = () => within(screen.getByRole('tree', { name: 'Changed' })).getAllByRole('treeitem')
  await userEvent.click(asTree)
  expect(changeItems()).toEqual([
    'Not by an agent · 3',
    'src',
    'sub',
    'b.py new',
    'a.py changed',
    'new.txt new, not in git',
  ])
  expect(rows()[1]).toHaveAttribute('aria-expanded', 'true')
  expect(rows()[3]).toHaveAttribute('aria-level', '4')
  expect(listTabs()[1]).toHaveTextContent('Changed 3')
  expect(JSON.parse(localStorage.getItem('koloni-changes-shape') ?? '')).toBe('tree')
  await userEvent.click(within(screen.getByRole('tree', { name: 'Changed' })).getByRole('treeitem', { name: 'sub' }))
  expect(changeItems()).toEqual(['Not by an agent · 3', 'src', 'sub', 'a.py changed', 'new.txt new, not in git'])
  expect(JSON.parse(localStorage.getItem('koloni-changes-open') ?? '')).toEqual({ '/Not by an agent/src/sub': false })
  await userEvent.click(asTree)
  expect(changeItems()).toEqual([
    'Not by an agent · 3',
    'a.py in src changed',
    'b.py in src/sub new',
    'new.txt new, not in git',
  ])
})

test('K-devir-4: a file’s history, under More: the last agents on it - each a link to the agent, or to its chat when another; where KOLONİ has nothing on record it says so', async () => {
  useApp.setState({ conv: convState() })
  const one = (over: Partial<FileHistory>): FileHistory => ({
    at: '2026-10-29T09:12:00Z',
    agent_id: 'a1',
    agent_role: 'Coder',
    agent_name: '',
    conversation_id: 'c',
    conversation_title: 'Fix greeting',
    kind: 'modify',
    status: 'taken in',
    ...over,
  })
  history = {
    'hello.py': [
      one({}),
      one({
        agent_id: 'a2',
        agent_role: 'Reviewer',
        agent_name: 'Reviewer 2',
        conversation_id: 'c2',
        conversation_title: 'Other',
        status: 'discarded',
      }),
    ],
  }
  panel()
  await userEvent.click(await within(treeOf()).findByRole('treeitem', { name: 'hello.py' }))
  const historyOf = async () => {
    await userEvent.click(screen.getByRole('button', { name: 'More' }))
    await userEvent.click(screen.getByRole('menuitem', { name: /^Its history/ }))
    return screen.findByRole('region', { name: 'Its history' })
  }
  const line = await historyOf()
  expect(
    within(line)
      .getAllByRole('listitem')
      .map(one => one.textContent),
  ).toEqual([
    expect.stringMatching(/^Coder \d\d:\d\d.*changed, taken in$/),
    expect.stringMatching(/^Reviewer 2 \d\d:\d\d.*changed, thrown away, in chat Other$/),
  ])
  await userEvent.click(within(line).getByRole('button', { name: /^Coder/ }))
  expect(useApp.getState().selectedNodeId).toBe('agent:a1')
  expect(asked.filter(a => a.includes('/file-history'))).toEqual(['GET /api/projects/p/file-history?path=hello.py'])
  await userEvent.click(within(treeOf()).getByRole('treeitem', { name: 'README.md' }))
  expect(screen.queryByRole('region', { name: 'Its history' })).toBeNull()
  await historyOf()
  expect(asked).toContain('GET /api/projects/p/file-history?path=README.md')
  expect(await screen.findByText('KOLONİ has nothing on record of it.')).toBeInTheDocument()
})

test('K-dallar: on a branch it reads that branch from git, read only - its tree, its code (no preview), its changes - and nothing of the chat', async () => {
  disk[''].push(entry('page.html'))
  gitChanges = [{ path: 'hello.py', status: 'M' }]
  gitDiffs['hello.py'] = "@@ -1 +1 @@\n-print('hi')\n+print('bye')\n"
  const written = view('v1', 'page.html')
  panel(
    {
      branch: 'refs/heads/feature',
      views: [written],
      changes: [fileChange('f1', 'r1', { path: 'README.md', status: 'proposed' })],
    },
    'page.html',
  )
  expect(await screen.findByText('feature')).toBeInTheDocument()
  expect(screen.getByRole('status', { name: '' })).toHaveTextContent('feature, read only')
  await waitFor(() => expect(asked).toContain('GET /api/projects/p/files?path=&ref=refs%2Fheads%2Ffeature'))
  expect(asked).toContain('GET /api/projects/p/changes?ref=refs%2Fheads%2Ffeature')
  // (the page opens on its code from the branch: no preview, no Preview | Code, no line of who last worked on it)
  await waitFor(() => expect(asked).toContain('GET /api/projects/p/file?path=page.html&ref=refs%2Fheads%2Ffeature'))
  expect(screen.queryByRole('button', { name: 'Preview' })).toBeNull()
  expect(asked.some(one => one.includes('/file-history') || one.includes('/raw/'))).toBe(false)
  // (the chat's change waits for nobody here)
  expect(screen.queryByText('1 file waits')).toBeNull()
  await userEvent.click(listTabs()[1])
  await userEvent.click(
    await within(screen.getByRole('tree', { name: 'Changed' })).findByRole('treeitem', { name: /hello\.py/ }),
  )
  await waitFor(() =>
    expect(asked).toContain('GET /api/projects/p/changes/diff?path=hello.py&ref=refs%2Fheads%2Ffeature'),
  )
  await userEvent.click(screen.getByRole('button', { name: 'Back to the project' }))
  expect(useApp.getState().filesRef).toBeNull()
})

test('B-342: a change done with that changes nothing is no diff to open on: the page opens as it is', () => {
  const written = view('v2', 'site/page.html')
  render(
    <Shown
      {...props({
        views: [written],
        changes: [
          fileChange('f1', 'r1', { path: 'site/page.html', status: 'rejected', diff: '', additions: 0, deletions: 0 }),
        ],
        asked: { key: 'site/page.html', n: 1 },
      })}
    />,
  )
  expect(screen.queryByText('No textual difference.')).toBeNull()
  expect(screen.queryByRole('button', { name: 'Diff' })).toBeNull()
  expect(document.querySelector('iframe')).not.toBeNull()
})

test('B-338: a file added outside KOLONİ is in the tree once the user comes back to the page - read again at most every 2 s', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true, toFake: ['Date'] })
  panel()
  await within(treeOf()).findByRole('treeitem', { name: 'hello.py' })
  disk[''] = [...disk[''], entry('outside.txt')]
  act(() => window.dispatchEvent(new Event('focus')))
  expect(within(treeOf()).queryByRole('treeitem', { name: 'outside.txt' })).toBeNull() // (just opened: not yet)
  vi.setSystemTime(Date.now() + 3000)
  act(() => window.dispatchEvent(new Event('focus')))
  expect(await within(treeOf()).findByRole('treeitem', { name: 'outside.txt' })).toBeInTheDocument()
  vi.useRealTimers()
})

test('K-degisenler, sample A: the lines of a group go by when your message came - across days, whatever the clock writes', async () => {
  localStorage.setItem('koloni-files-list', JSON.stringify('changes'))
  const asked = (run: string, at: string) =>
    ({
      id: run,
      conversation_id: 'c',
      run_id: run,
      agent_id: null,
      role: 'user',
      content: run,
      created_at: at,
      status: 'complete',
    }) as never
  // (as text, "01:05 PM" or "13:05" of the next day sorts before "11:00 PM" or "23:00" of the day before)
  useApp.setState({
    conv: convState({ messages: [asked('late', '2026-11-07T11:05:00Z'), asked('early', '2026-11-06T21:00:00Z')] }),
  })
  panel({
    changes: [
      fileChange('l', 'late', { agent_id: 'r1', path: 'l.py', status: 'proposed' }),
      fileChange('e', 'early', { agent_id: 'r1', path: 'e.py', status: 'proposed' }),
    ],
  })
  await waitFor(() =>
    expect(changeItems()).toEqual([
      'Proposed · 2',
      'T · Orchestrator · “early”',
      'e.py changed',
      'T · Orchestrator · “late”',
      'l.py changed',
    ]),
  )
})

test('K-degisenler, sample A: with git, the count is what git lists - as the top bar counts it', async () => {
  gitChanges = [
    { path: 'a.py', status: 'M' },
    { path: 'b.py', status: 'M' },
  ]
  panel({ changes: [fileChange('p', 'r1', { path: 'c.py', status: 'proposed' })] })
  await waitFor(() => expect(listTabs()[1]).toHaveTextContent('Changed 2'))
})

test('K-degisenler, sample A: a kept copy opens on what it holds, with the way to its card', async () => {
  localStorage.setItem('koloni-files-list', JSON.stringify('changes'))
  const held = {
    id: 'g',
    run_id: 'r1',
    agent_id: 'c',
    status: 'kept',
    files: [],
    kept_in: 'C:/kept',
    created_at: 't',
    decided_at: null,
  } as never
  const coder = agent('r1', 'completed', { id: 'c', name: 'Coder', copy: { state: 'own' } })
  useApp.setState({ conv: convState({ merges: [held] }), selectedNodeId: null })
  panel({ agents: [lead, coder] })
  await userEvent.click(
    await within(screen.getByRole('tree', { name: 'Changed' })).findByRole('treeitem', { name: /^Coder's copy/ }),
  )
  expect(await screen.findByRole('region', { name: 'a.txt' })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Look' }))
  expect(useApp.getState().selectedNodeId).toBe('agent:c')
})

test('a copy at work is under Working copies in Files, on a tab of its own; a tab clicked is shown; a diff side by side or in one column is remembered', async () => {
  const coder = agent('r1', 'running', { id: 'c', name: 'Coder', copy: { state: 'own' } })
  panel(
    { agents: [lead, coder], changes: [fileChange('f1', 'r1', { status: 'proposed', diff: '@@ -1 +1 @@\n-a\n+b\n' })] },
    'src/a.py',
  )
  await userEvent.click(await within(treeOf()).findByRole('treeitem', { name: /^Coder's copy/ }))
  expect(within(treeOf()).getByRole('treeitem', { name: /^Working copies/ })).toBeInTheDocument()
  expect(await screen.findByRole('region', { name: 'a.txt' })).toBeInTheDocument()
  expect(tabs()).toEqual(['a.py', "Coder's copy"])
  await userEvent.click(screen.getByRole('tab', { name: 'a.py' }))
  expect(screen.getByRole('tab', { name: 'a.py' })).toHaveAttribute('aria-selected', 'true')
  await userEvent.click(await screen.findByRole('button', { name: 'One column' }))
  expect(screen.getByRole('button', { name: 'Side by side' })).toBeInTheDocument()
  expect(localStorage.getItem('koloni-diff-split')).toBe('false')
})

test('K-39-betik: Always run in this chat that could not be saved says so, over the page', async () => {
  useApp.setState({ conv: convState(), setPageScripts: vi.fn().mockRejectedValue(new Error('down')) })
  panel({ views: [view('v1', 'a.html')] }, 'a.html')
  await userEvent.click(screen.getByRole('button', { name: 'Always run in this chat' }))
  expect(await screen.findByRole('alert')).toHaveTextContent(/^It could not be saved\. Try again\.$/)
})

// --- Show in folder and Open (0.1.12) -------------------------------------------------------------

const posted = (address: string) =>
  vi
    .mocked(fetch)
    .mock.calls.filter(([url, init]) => url === address && init?.method === 'POST')
    .map(([, init]) => JSON.parse(String(init?.body)))

test('a file not text keeps its sentence, with Show in folder and Open under it; on its row and under More too - each posts its path', async () => {
  disk[''].push(entry('deck.pptx'))
  texts['deck.pptx'] = { binary: true }
  panel({}, 'deck.pptx')
  const empty = (await screen.findByText('Not text: there is no code to show.')).closest('.view-empty') as HTMLElement
  // under the sentence, in words
  const show = within(empty).getByRole('button', { name: 'Show deck.pptx in its folder' })
  expect(show).toHaveTextContent('Show in folder')
  const open = within(empty).getByRole('button', { name: 'Open deck.pptx with its program' })
  expect(open).toHaveTextContent('Open')
  // and at its row's end
  const row = within(treeOf()).getByRole('treeitem', { name: 'deck.pptx' })
  expect(within(row).getByRole('button', { name: 'Show deck.pptx in its folder' })).toBeInTheDocument()
  expect(within(row).getByRole('button', { name: 'Open deck.pptx with its program' })).toBeInTheDocument()
  expect(screen.getAllByRole('button', { name: 'Show deck.pptx in its folder' })).toHaveLength(2)
  await userEvent.click(show)
  await userEvent.click(open)
  await userEvent.click(screen.getByRole('button', { name: 'More' }))
  await userEvent.click(screen.getByRole('menuitem', { name: /^Show in folder/ }))
  await userEvent.click(screen.getByRole('button', { name: 'More' }))
  await userEvent.click(screen.getByRole('menuitem', { name: /^Open/ }))
  expect(posted('/api/projects/p/reveal')).toEqual([{ path: 'deck.pptx' }, { path: 'deck.pptx' }])
  expect(posted('/api/projects/p/open-file')).toEqual([{ path: 'deck.pptx' }, { path: 'deck.pptx' }])
})

test('Open is offered for a PDF, an Office file or a picture only - in any case; anything else has Show in folder alone', async () => {
  const names = [
    'Report.PDF',
    'deck.pptx',
    'chart.png',
    'notes.md',
    'data.csv',
    'page.xml',
    'sheet.ods',
    'log.txt',
    'run.bat',
    'tool.exe',
    'page.html',
    'icon.svg',
    'deck.pptm',
    'Makefile',
  ]
  disk[''].push(...names.map(name => entry(name)))
  panel()
  await within(treeOf()).findByRole('treeitem', { name: 'run.bat' })
  const offered = names.filter(name => {
    const row = within(treeOf()).getByRole('treeitem', { name })
    expect(within(row).getByRole('button', { name: `Show ${name} in its folder` })).toBeInTheDocument()
    return within(row).queryByRole('button', { name: `Open ${name} with its program` }) !== null
  })
  expect(offered).toEqual(['Report.PDF', 'deck.pptx', 'chart.png'])
})

test('a row’s button posts its own path and does not open the row; its buttons are a tab stop only on the row the arrows are on', async () => {
  panel()
  const row = await within(treeOf()).findByRole('treeitem', { name: 'hello.py' })
  const show = within(row).getByRole('button', { name: 'Show hello.py in its folder' })
  expect(show).toHaveAttribute('tabindex', '-1')
  await userEvent.click(show)
  expect(posted('/api/projects/p/reveal')).toEqual([{ path: 'hello.py' }])
  expect(asked).not.toContain('GET /api/projects/p/file?path=hello.py')
  expect(screen.queryByRole('tab', { name: 'hello.py' })).toBeNull()
  // in a folder: its path in the project
  await userEvent.click(within(treeOf()).getByRole('treeitem', { name: 'src' }))
  const inSrc = await within(treeOf()).findByRole('treeitem', { name: 'a.py' })
  await userEvent.click(within(inSrc).getByRole('button', { name: 'Show a.py in its folder' }))
  expect(posted('/api/projects/p/reveal')).toEqual([{ path: 'hello.py' }, { path: 'src/a.py' }])
  // the row the arrows are on: its buttons follow it in the tab order
  await userEvent.click(inSrc)
  expect(within(inSrc).getByRole('button', { name: 'Show a.py in its folder' })).toHaveAttribute('tabindex', '0')
})

test('what the server refuses is said beside the button', async () => {
  vi.spyOn(api, 'post').mockRejectedValueOnce({ detail: 'no such file' })
  panel()
  const row = await within(treeOf()).findByRole('treeitem', { name: 'hello.py' })
  await userEvent.click(within(row).getByRole('button', { name: 'Show hello.py in its folder' }))
  expect(await within(row).findByRole('alert')).toHaveTextContent('no such file')
})

test('a branch looked at has no Show in folder: its files are git’s, not on disk', async () => {
  texts['hello.py'] = { text: "print('hi')\n" }
  panel({ branch: 'refs/heads/feature' }, 'hello.py')
  await within(treeOf()).findByRole('treeitem', { name: 'hello.py' })
  expect(await screen.findByText('1')).toHaveClass('diff-no')
  expect(screen.queryByRole('button', { name: /in its folder$/ })).toBeNull()
})

test('Enter on a button of a row is the button’s, not the row’s', async () => {
  panel()
  const row = await within(treeOf()).findByRole('treeitem', { name: 'hello.py' })
  const show = within(row).getByRole('button', { name: 'Show hello.py in its folder' })
  show.focus()
  await userEvent.keyboard('{Enter}')
  expect(posted('/api/projects/p/reveal')).toEqual([{ path: 'hello.py' }])
  expect(screen.queryByRole('tab', { name: 'hello.py' })).toBeNull()
})

test('Find a file asks for its name and lists what is found, each opened on its tab; Esc empties it first, a list chosen too', async () => {
  found = { paths: ['src/deep/pay.py'], more: false }
  panel()
  const box = screen.getByRole('searchbox', { name: 'Find a file' })
  await userEvent.type(box, 'pay')
  const row = await within(await screen.findByRole('tree', { name: 'Found' })).findByRole('treeitem', {
    name: /^pay\.py in src\/deep/,
  })
  expect(screen.getByRole('status')).toHaveTextContent('1 file')
  expect(asked.filter(one => one.includes('/files/find'))).toEqual(['GET /api/projects/p/files/find?name=pay'])
  await userEvent.click(row)
  expect(tabs()).toEqual(['pay.py'])
  box.focus()
  await userEvent.keyboard('{Escape}')
  expect(box).toHaveValue('')
  expect(treeOf()).toBeInTheDocument()
  found = { paths: [], more: false }
  await userEvent.type(box, 'zz')
  expect(await screen.findByText('No file has this name.')).toBeInTheDocument()
  await userEvent.click(listTabs()[1])
  expect(box).toHaveValue('')
  expect(listTabs()[1]).toHaveAttribute('aria-pressed', 'true')
})

test('with no file open the Workspace shows all that changed, git first; git’s own in folders not opened yet are dotted', async () => {
  gitChanges = [
    { path: 'src/deep/a.py', status: 'M' },
    { path: 'old.txt', status: 'M' },
  ]
  panel({ changes: [fileChange('f1', 'r1', { path: 'zz.py', status: 'proposed' })] })
  await waitFor(() =>
    expect(screen.getAllByRole('button', { name: /^Fold .*\./ }).map(one => one.getAttribute('aria-label'))).toEqual([
      'Fold src/deep/a.py',
      'Fold old.txt',
    ]),
  )
  expect(within(treeOf()).getByRole('treeitem', { name: 'src changed' })).toHaveAttribute('aria-expanded', 'false')
  await userEvent.click(screen.getByRole('button', { name: /^old\.txt/ }))
  expect(tabs()).toEqual(['old.txt'])
})

test('a picture KOLONİ’s own browser saved is shown and opened from More; nothing else KOLONİ or git keeps apart offers either', async () => {
  // (the user, 31 December 2026: both were there for `.koloni/browser/shots/…png`, and did nothing but a red "not shown")
  const shot = '.koloni/browser/shots/32d7d585-61f5baba.png'
  expect(handedOn(shot)).toBe(true)
  for (const path of [
    '.koloni/browser/profile/x.png',
    '.koloni/browser/shots/sub/x.png',
    '.koloni/browser/shots/x.html',
    '.KOLONI/browser/shots/x.png',
    '.koloni/worktrees/ab12/tree/a.png',
    '.koloni/copies/ab12/a.png',
    '.git/config',
    'vendor/.git/hooks/a.png',
    'C:/elsewhere/a.png',
  ])
    expect(handedOn(path), path).toBe(false)
  for (const path of ['a.png', 'docs/browser/shots/a.png', '.github/a.png']) expect(handedOn(path), path).toBe(true)
  const { unmount } = panel({}, shot)
  await userEvent.click(await screen.findByRole('button', { name: 'More' }))
  await userEvent.click(screen.getByRole('menuitem', { name: /^Show in folder/ }))
  await userEvent.click(screen.getByRole('button', { name: 'More' }))
  await userEvent.click(screen.getByRole('menuitem', { name: /^Open/ }))
  expect(posted('/api/projects/p/reveal')).toEqual([{ path: shot }])
  expect(posted('/api/projects/p/open-file')).toEqual([{ path: shot }])
  unmount()
  panel({}, '.koloni/browser/profile/x.png')
  await userEvent.click(await screen.findByRole('button', { name: 'More' }))
  expect(screen.queryByRole('menuitem', { name: /^(Show in folder|Open)/ })).toBeNull()
})
