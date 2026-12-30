import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError } from '../api/client'
import type { GitState } from '../api/types'
import { useApp } from '../state/store'
import { agent, convState, gitEntry as entry, gitState as state, gitTop as top } from '../test-fixtures'
import { ScmButton, SourceControl } from './SourceControl'
import { OPEN_CANVAS, take, useScm, type Area } from './scm'

const Scm = ({ projectId, hidden }: { projectId: string; hidden?: boolean }) => (
  <>
    <ScmButton projectId={projectId} />
    <SourceControl projectId={projectId} hidden={hidden} />
  </>
)

/**
 * Source control on a repository that answers `git` (the latest given: a later read sees a later state): the small
 * window open, or the full page on one of its parts.
 */
function shown(git: GitState | null = state(), page: Area | null = null, more: Record<string, unknown> = {}) {
  const answers = { git }
  const get = vi.spyOn(api, 'get').mockImplementation(async (path: string) => {
    if (path.endsWith('/git/state')) return answers.git as never
    for (const [end, answer] of Object.entries(more)) if (path.includes(end)) return answer as never
    if (path.includes('/changes/diff')) return { diff: `@@ -1 +1 @@\n-old line\n+new line of ${path}` } as never
    return [] as never
  })
  useScm.setState({ open: true, page, git: git && top(), gitOf: 'p1' })
  render(<Scm projectId="p1" />)
  return { get, answers }
}

const opener = () => screen.getByRole('button', { name: /^Changes: Source Control/ })
const small = () => screen.queryByRole('complementary', { name: 'Source control' })
const full = () => screen.queryByRole('region', { name: 'Source control' })
const press = (name: string | RegExp) => userEvent.click(screen.getByRole('button', { name }))
const tick = (file: string) => screen.getByRole('checkbox', { name: `${file} in the next commit` })
const box = () => screen.findByRole('textbox', { name: 'Commit message' })
const question = () => screen.findByRole('alertdialog')
const answer = async (name: string) => userEvent.click(within(await question()).getByRole('button', { name }))
/** One of All commands' rows, found by its name. */
async function command(name: string) {
  await press('All commands')
  await userEvent.type(screen.getByRole('combobox', { name: 'Find a command' }), name)
  return screen.getAllByRole('option').find(one => one.querySelector('b')?.textContent === name)!
}
/** A button that sends takes a press only a moment after its words changed (`SendAct`): that moment is over. */
function later() {
  const now = performance.now() + 1000
  vi.spyOn(performance, 'now').mockReturnValue(now)
}
/** What a push says it is of: the branch, its last commit and the one it follows, as the page showed them. */
const SHOWN = { branch: 'feat/halve', head: 'aaaa'.repeat(10), upstream: 'origin/feat/halve' }
const COMMIT = { message: 'Add halve(x)', amend: null, signoff: false, hooks: true }

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
  // (what one test left written, open or chosen is not the next one's)
  cleanup()
  useScm.setState(useScm.getInitialState(), true)
  useApp.setState(useApp.getInitialState(), true)
})

describe('the two places', () => {
  it('open by the Changes button and by Full page; never both at once, and one draft, one choice of file between them', async () => {
    shown()
    act(() => useScm.getState().setOpen(false))
    expect(opener()).toHaveAccessibleName('Changes: Source Control, 4 changed')
    await userEvent.click(opener())
    expect(opener()).toHaveAttribute('aria-pressed', 'true')
    await userEvent.type(await box(), 'Add halve(x)')
    // A file's name: its tab, the window as it was. Full page: the window is gone, the focus is in the page.
    await press('README.md')
    expect(useApp.getState().filesAt.key).toBe('README.md')
    expect(small()).not.toBeNull()
    await press('Full page')
    expect(small()).toBeNull()
    expect(screen.getByRole('heading', { name: 'Source control' })).toHaveFocus()
    await press('README.md')
    expect(screen.getByRole('region', { name: 'README.md' })).toBeInTheDocument()
    expect(await box()).toHaveValue('Add halve(x)')
    await userEvent.type(await box(), ' and more')
    // Back: the window as it was, the focus on the button the page was opened from.
    await press('Back to the chat')
    expect(full()).toBeNull()
    expect(await box()).toHaveValue('Add halve(x) and more')
    await waitFor(() => expect(screen.getByRole('button', { name: 'Full page' })).toHaveFocus())
    // The links at its bottom open the page's other parts.
    for (const name of ['History', 'Branches', 'Take back']) {
      await press(name)
      expect(screen.getByRole('tab', { name: new RegExp(`^${name}`) })).toHaveAttribute('aria-selected', 'true')
      await press('Back to the chat')
      await waitFor(() => expect(screen.getByRole('button', { name })).toHaveFocus())
    }
    await press('Close Source control')
    expect(small()).toBeNull()
    expect(opener()).toHaveFocus()
  })

  it('keep what is written while another page is on screen, and each project’s words its own', async () => {
    shown()
    await userEvent.type(await box(), 'For p1')
    cleanup()
    useScm.setState({ git: top(), gitOf: 'p2' })
    render(<Scm projectId="p2" />)
    expect(await box()).toHaveValue('')
    await userEvent.type(await box(), 'For p2')
    cleanup()
    render(<Scm projectId="p1" hidden />)
    expect(small()).toBeNull()
    expect(await screen.findByLabelText('Commit message')).toHaveValue('For p1')
  })

  it('has the page’s parts moved between by the arrows', async () => {
    shown(state(), 'changes')
    const tab = await screen.findByRole('tab', { name: /^Changes/ })
    tab.focus()
    await userEvent.keyboard('{ArrowLeft}')
    expect(screen.getByRole('tab', { name: /^Take back/ })).toHaveFocus()
    await userEvent.keyboard('{ArrowRight}{ArrowRight}')
    expect(screen.getByRole('tab', { name: 'History' })).toHaveAttribute('aria-selected', 'true')
  })

  it('say why git could not be read, and read it again', async () => {
    const get = vi.spyOn(api, 'get').mockRejectedValueOnce(new ApiError(500, 'the server is not reached'))
    useScm.setState({ open: true })
    render(<Scm projectId="p1" />)
    expect(await screen.findByRole('alert')).toHaveTextContent('the server is not reached')
    get.mockResolvedValue(state() as never)
    await press('Try again')
    expect(await box()).toBeInTheDocument()
  })

  it('in no git: the window lists what this chat changed on record, and makes the folder a repository', async () => {
    const project = { id: 'p1', name: 'shop', root_path: 'C:/shop', git_start: null }
    useApp.setState({
      projects: [project as never],
      conv: { ...convState({}), conversation: { ...convState({}).conversation, project_id: 'p1' } },
    })
    const { answers } = shown(null, null, { '/git-start': { offered: true, why_not: null } })
    expect(await screen.findByText('Not in git yet')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Changes' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Full page' })).toBeNull()
    expect(screen.queryByRole('textbox')).toBeNull()
    const post = vi.spyOn(api, 'post').mockResolvedValue(project)
    answers.git = state()
    await press('Make this a git repository')
    expect(post).toHaveBeenCalledWith('/projects/p1/git-start')
    expect(await box()).toBeInTheDocument()
  })
})

describe('the ticks', () => {
  it('put a file in the next commit and take it out - a renamed one by both its names', async () => {
    shown(state({ staged: [entry('src/kept.txt', 'R', { was: 'src/keep.txt' })] }))
    const post = vi.spyOn(api, 'post').mockResolvedValue({ marked: [], left_out: [] })
    await box()
    expect(tick('src/kept.txt')).toBeChecked()
    expect(screen.getByText('src, was src/keep.txt')).toBeInTheDocument()
    await userEvent.click(tick('README.md'))
    expect(post).toHaveBeenLastCalledWith('/projects/p1/git/stage', {
      paths: ['README.md'],
      secrets_too: false,
      marks_too: false,
    })
    await userEvent.click(tick('src/kept.txt'))
    expect(post).toHaveBeenLastCalledWith('/projects/p1/git/unstage', { paths: ['src/kept.txt', 'src/keep.txt'] })
  })

  it('leave a secret out of Tick all, and say so; ticked alone, it is asked about first', async () => {
    shown()
    const post = vi.spyOn(api, 'post').mockResolvedValueOnce({ marked: [], left_out: [] })
    await box()
    await press('Tick all')
    expect(post).toHaveBeenLastCalledWith('/projects/p1/git/stage', {
      paths: ['README.md', 'notes.md'],
      secrets_too: false,
      marks_too: false,
    })
    expect(await screen.findByRole('status')).toHaveTextContent('Left out, as it may hold a secret: .env.')
    post.mockResolvedValueOnce({ marked: [], left_out: ['.env'] }).mockResolvedValueOnce({ marked: [], left_out: [] })
    await userEvent.click(tick('.env'))
    expect(await question()).toHaveTextContent('.env may hold a secret (by its name')
    await answer('Put it in anyway')
    expect(post).toHaveBeenLastCalledWith('/projects/p1/git/stage', {
      paths: ['.env'],
      secrets_too: true,
      marks_too: false,
    })
  })

  it('show a secret’s lines as any file’s, with one word that it is named like one', async () => {
    const { get } = shown(state(), 'changes')
    await box()
    expect(tick('.env').closest('li')).toHaveTextContent(/^\.envsecretnew$/)
    await press('.env')
    const card = within(screen.getByRole('region', { name: '.env' }))
    expect(card.getByRole('button', { name: 'Open file' })).toBeInTheDocument()
    expect(get).toHaveBeenCalledWith('/projects/p1/changes/diff?path=.env&side=worktree')
  })

  it('give the lines of a renamed file the name it had, for what is asked about them', async () => {
    shown(state({ staged: [entry('settings.txt', 'R', { was: '.env', secret: true })] }), 'changes')
    await box()
    await press('settings.txt')
    expect(document.querySelector('[data-ask="settings.txt"]')).toHaveAttribute('data-ask-was', '.env')
  })

  it('are of each chat’s files on the page, under its name - and of none, said so', async () => {
    const by = { agent: 'coder', at: '2026-12-26T10:00:00', conversation_id: 'c9' }
    useApp.setState({ conversations: [{ id: 'c9', title: 'Checkout on one page' } as never] })
    shown(state({ staged: [], changed: [entry('a.py'), entry('b.py', 'M', { by })] }), 'changes')
    const post = vi.spyOn(api, 'post').mockResolvedValue({ marked: [], left_out: [] })
    const list = within(await screen.findByRole('region', { name: 'Changed files' }))
    expect(list.getAllByRole('heading', { level: 3 }).map(one => one.textContent)).toEqual([
      'Checkout on one page',
      'Not by an agent, as far as KOLONİ knows',
    ])
    await userEvent.click(list.getAllByRole('button', { name: /^Tick these/ })[0])
    expect(post).toHaveBeenLastCalledWith('/projects/p1/git/stage', {
      paths: ['b.py'],
      secrets_too: false,
      marks_too: false,
    })
    expect(screen.getByRole('region', { name: 'b.py' })).toHaveTextContent('in “Checkout on one page”')
    await press('a.py')
    expect(screen.getByRole('region', { name: 'a.py' })).toHaveTextContent('No agent is on record for this change')
  })
})

describe('throwing changes away', () => {
  it('asks before what cannot be brought back, says what stayed, and is off for what is ticked', async () => {
    shown(state(), 'changes')
    const post = vi.spyOn(api, 'post').mockResolvedValueOnce({ discarded: [], stayed: [], not_kept: ['.env'] })
    await box()
    await press('.env')
    await press('Throw away .env')
    expect(post).toHaveBeenLastCalledWith('/projects/p1/git/discard', { paths: ['.env'], for_good: false })
    expect(await question()).toHaveTextContent('KOLONİ cannot bring .env back once thrown away')
    post.mockResolvedValueOnce({ discarded: [], stayed: ['.env'], not_kept: [] })
    await answer('Throw away for good')
    expect(post).toHaveBeenLastCalledWith('/projects/p1/git/discard', { paths: ['.env'], for_good: true })
    expect(await screen.findByRole('alert')).toHaveTextContent('.env stayed as it is')
    await press('calc.py')
    expect(screen.getByRole('button', { name: 'Throw away calc.py' })).toHaveAttribute('aria-disabled', 'true')
    expect(screen.getByRole('button', { name: 'Throw away calc.py' })).toHaveAttribute(
      'title',
      'It is in the next commit: untick it first.',
    )
  })

  it('asks before all that is not ticked goes', async () => {
    shown(state(), 'changes')
    const post = vi.spyOn(api, 'post').mockResolvedValue({ discarded: [], stayed: [], not_kept: [] })
    await box()
    await press('Throw all away')
    expect(post).not.toHaveBeenCalled()
    expect(await question()).toHaveTextContent('Throw away all 3 changes that are not ticked?')
    await answer('Throw all away')
    expect(post).toHaveBeenLastCalledWith('/projects/p1/git/discard', {
      paths: ['.env', 'README.md', 'notes.md'],
      for_good: false,
    })
  })

  it('is of the files shown while one is looked for, as ticking is - and says so', async () => {
    const files = ['a.md', 'b.md', 'c.py', 'd.py', 'e.py'].map(path => entry(path))
    shown(state({ staged: [], changed: files, untracked: [] }), 'changes')
    const post = vi
      .spyOn(api, 'post')
      .mockResolvedValue({ marked: [], left_out: [], discarded: [], stayed: [], not_kept: [] })
    await userEvent.type(await screen.findByRole('searchbox', { name: 'Find a file' }), '.md')
    expect(screen.queryByRole('button', { name: 'Tick all' })).toBeNull()
    await press('Tick the shown')
    expect(post).toHaveBeenLastCalledWith('/projects/p1/git/stage', {
      paths: ['a.md', 'b.md'],
      secrets_too: false,
      marks_too: false,
    })
    await press('Throw away the shown')
    expect(await question()).toHaveTextContent('Throw away the 2 changes shown that are not ticked?')
    await answer('Throw away the shown')
    expect(post).toHaveBeenLastCalledWith('/projects/p1/git/discard', { paths: ['a.md', 'b.md'], for_good: false })
  })

  it('waits while an agent works - ticking and committing do not - and says what the server refused', async () => {
    shown(
      state({
        busy: 'Coder is at work',
        discards: [{ id: 'd1', path: 'x', kind: 'changed', created_at: '2026-12-26T00:00:00' }],
      }),
      'changes',
    )
    expect(await screen.findByText(/^Coder is at work\. You can look, tick and commit/)).toBeInTheDocument()
    const post = vi.spyOn(api, 'post').mockRejectedValue(new ApiError(422, 'not a file the repository lists there'))
    await press('README.md')
    await press('Throw away README.md')
    await press('Throw all away')
    await userEvent.click(screen.getByRole('tab', { name: /^Take back/ }))
    for (const name of ['Undo this commit', 'Set my changes aside', 'With new files too', 'Bring back x'])
      await press(name)
    expect(post).not.toHaveBeenCalled()
    await userEvent.click(screen.getByRole('tab', { name: /^Changes/ }))
    await userEvent.click(tick('README.md'))
    expect(await screen.findByRole('alert')).toHaveTextContent('not a file the repository lists there')
  })

  it('has each brought back by its id, under Take back', async () => {
    shown(
      state({ discards: [{ id: 'd1', path: 'README.md', kind: 'changed', created_at: '2026-12-26T00:00:00' }] }),
      'back',
    )
    const post = vi.spyOn(api, 'post').mockResolvedValue(undefined)
    expect(await screen.findByRole('region', { name: 'Thrown away' })).toHaveTextContent('its changes')
    await press('Bring back README.md')
    expect(post).toHaveBeenLastCalledWith('/projects/p1/git/discards/d1/undo', undefined)
  })
})

describe('lists past 5000 files', () => {
  // (thousands of rows: looked up by their label or words, not by role - a role query over them takes a minute; and
  // each render of them is slow, under CI's coverage the more: a wait of its own)
  const slow = { timeout: 20_000 }
  const button = (words: string) =>
    Array.from(document.querySelectorAll<HTMLButtonElement>('button')).find(
      one => one.getAttribute('aria-label') === words || one.textContent === words,
    )!
  const asked = () =>
    waitFor(() => {
      const found = document.querySelector<HTMLElement>('[role="alertdialog"]')
      expect(found).not.toBeNull()
      return found!
    }, slow)
  const click = (dialog: HTMLElement, name: string) => fireEvent.click(within(dialog).getByRole('button', { name }))

  it('go in pieces, one after another, and are asked about once', async () => {
    const all = Array.from({ length: 5001 }, (_, at) => entry(`f${at}.txt`, '?'))
    shown(state({ staged: [], changed: [], untracked: all }), 'changes')
    const post = vi.spyOn(api, 'post')
    post
      .mockResolvedValueOnce({ marked: [], left_out: [] })
      .mockResolvedValueOnce({ marked: [], left_out: ['f5000.txt'] })
    await waitFor(() => expect(button('Tick all')).toBeDefined(), slow)
    fireEvent.click(button('Tick all'))
    const left = await asked()
    expect(post.mock.calls.map(([, body]) => (body as { paths: string[] }).paths.length)).toEqual([5000, 1])
    expect(left).toHaveTextContent('f5000.txt may hold a secret')
    click(left, 'Leave it out')
    await waitFor(() => expect(document.querySelector('[role="alertdialog"]')).toBeNull(), slow)
    // Thrown away: the first piece cannot all be kept (it touched nothing) - one question, and the yes sends both.
    post.mockReset()
    post
      .mockResolvedValueOnce({ discarded: [], stayed: [], not_kept: ['f4999.txt'] })
      .mockResolvedValueOnce({ discarded: [], stayed: ['f1.txt'], not_kept: [] })
      .mockResolvedValueOnce({ discarded: [], stayed: ['f5000.txt'], not_kept: [] })
    await waitFor(() => expect(button('Throw all away')).not.toHaveAttribute('aria-disabled'), slow)
    fireEvent.click(button('Throw all away'))
    click(await asked(), 'Throw all away')
    await waitFor(() => expect(post).toHaveBeenCalledTimes(1), slow)
    const forGood = await asked()
    expect(forGood).toHaveTextContent('KOLONİ cannot bring f4999.txt back')
    click(forGood, 'Throw away for good')
    await waitFor(
      () => expect(document.querySelector('[role="alert"]')).toHaveTextContent('f1.txt, f5000.txt stayed as it is'),
      slow,
    )
    const [first, ...yes] = post.mock.calls.map(([, body]) => body as { paths: string[]; for_good: boolean })
    expect(yes.map(one => [one.paths.length, one.for_good])).toEqual([
      [5000, true],
      [1, true],
    ])
    expect(yes[0].paths).toEqual(first.paths)
    expect(new Set([...first.paths, ...yes[1].paths])).toEqual(new Set(all.map(one => one.path)))
  }, 60_000)
})

describe('a commit', () => {
  it('holds what is ticked, asks for its message as it is pressed, and empties it once it is made', async () => {
    shown()
    const post = vi.spyOn(api, 'post').mockResolvedValue({ commit: 'abc123', busy: null })
    const message = await box()
    await press('Commit 1 file')
    expect(post).not.toHaveBeenCalled()
    expect(message).toHaveFocus()
    expect(screen.getByRole('alert')).toHaveTextContent('Write what the commit is about first.')
    await userEvent.type(message, 'Add halve(x)')
    expect(screen.queryByRole('alert')).toBeNull()
    await press('Commit 1 file')
    expect(post).toHaveBeenLastCalledWith('/projects/p1/git/commit', COMMIT)
    await waitFor(() => expect(message).toHaveValue(''))
  })

  it.each([
    ['Ctrl+Enter', '{Control>}{Enter}{/Control}'],
    ['⌘+Enter', '{Meta>}{Enter}{/Meta}'],
  ])('is made by %s in the message, as by the button - and nothing else is: not a push', async (_, keys) => {
    shown()
    const post = vi.spyOn(api, 'post').mockResolvedValue({ commit: 'abc123', busy: null })
    const message = await box()
    message.focus()
    await userEvent.keyboard(`Add halve(x){Enter}`)
    expect(post).not.toHaveBeenCalled()
    await userEvent.keyboard(keys)
    expect(post).toHaveBeenLastCalledWith('/projects/p1/git/commit', { ...COMMIT, message: 'Add halve(x)\n' })
    cleanup()
    vi.restoreAllMocks()
    // Nothing ticked, commits to send: the big button is Push; the key in the message sends nothing.
    shown(state({ staged: [] }))
    const none = vi.spyOn(api, 'post')
    await userEvent.type(await box(), 'Words')
    expect(screen.getByRole('button', { name: 'Push 2 commits' })).toBeInTheDocument()
    await userEvent.keyboard(keys)
    expect(none).not.toHaveBeenCalled()
  })

  it('is asked about while an agent works, and keeps its message where the answer is to wait', async () => {
    shown()
    const post = vi.spyOn(api, 'post').mockResolvedValueOnce({ commit: null, busy: 'Coder is at work' })
    await userEvent.type(await box(), 'Add halve(x)')
    await press('Commit 1 file')
    expect(await question()).toHaveTextContent('Coder is at work. A commit now may take half-done files.')
    expect(await box()).toHaveValue('Add halve(x)')
    post.mockResolvedValueOnce({ commit: 'abc123', busy: null })
    await answer('Commit anyway')
    expect(post).toHaveBeenLastCalledWith('/projects/p1/git/commit', { ...COMMIT, anyway: true })
  })

  it('keeps a message written since, here or in another project', async () => {
    shown()
    let made: (answer: unknown) => void = () => {}
    vi.spyOn(api, 'post').mockReturnValue(new Promise(resolve => (made = resolve)))
    await userEvent.type(await box(), 'Words')
    await press('Commit 1 file')
    await userEvent.type(await box(), ' written since')
    cleanup()
    useScm.setState({ git: top(), gitOf: 'p2' })
    render(<Scm projectId="p2" />)
    await userEvent.type(await box(), 'For p2')
    await act(async () => made({ commit: 'abc123', busy: null }))
    expect(await box()).toHaveValue('For p2')
    expect(useScm.getState().drafts.p1.message).toBe('Words written since')
  })

  it('is signed off, without hooks, or the last one changed, by Options - said under the button, and kept but the last', async () => {
    shown(state(), 'changes')
    const post = vi.spyOn(api, 'post').mockResolvedValue({ commit: 'abc123', busy: null })
    await userEvent.type(await box(), 'Add halve(x)')
    await press('Options')
    const choice = (name: string) => screen.getByRole('menuitemcheckbox', { name })
    await userEvent.click(choice('Sign off (Signed-off-by)'))
    await userEvent.click(choice('Skip the repository’s commit hooks'))
    await userEvent.click(choice('Change the last commit instead'))
    await userEvent.keyboard('{Escape}')
    expect(screen.getByRole('button', { name: 'Change the last commit, with 1 file' })).toHaveAccessibleDescription(
      'Signed off, no hooks.',
    )
    await press('Change the last commit, with 1 file')
    expect(post).toHaveBeenLastCalledWith('/projects/p1/git/commit', {
      message: 'Add halve(x)',
      amend: state().head,
      signoff: true,
      hooks: false,
    })
    // (the next one is a commit of its own; still signed off, without hooks)
    expect(await screen.findByRole('button', { name: 'Commit 1 file' })).toHaveAccessibleDescription(
      'Signed off, no hooks.',
    )
  })

  it('that is on the remote already is not changed or undone, and that is the reason', async () => {
    shown(state({ ahead: 0 }), 'changes')
    const post = vi.spyOn(api, 'post')
    await box()
    await press('Options')
    const amend = screen.getByRole('menuitemcheckbox', { name: 'Change the last commit instead' })
    expect(amend).toHaveAttribute('aria-disabled', 'true')
    expect(amend).toHaveAccessibleDescription(/^GitHub has it already\./)
    await userEvent.keyboard('{Escape}')
    await userEvent.click(screen.getByRole('tab', { name: /^Take back/ }))
    expect(screen.getByRole('button', { name: 'Undo this commit' })).toHaveAttribute('title', 'GitHub has it already.')
    await press('Undo this commit')
    expect(post).not.toHaveBeenCalled()
  })

  it('is undone under Take back while it is on no remote', async () => {
    shown(state(), 'back')
    const post = vi.spyOn(api, 'post').mockResolvedValue(undefined)
    await userEvent.click(await screen.findByRole('button', { name: 'Undo this commit' }))
    expect(post).toHaveBeenLastCalledWith('/projects/p1/git/commit/undo', { sha: SHOWN.head })
  })

  it('waits for who commits, where git does not know', async () => {
    const { answers } = shown(state({ identity: null }))
    const put = vi.spyOn(api, 'put').mockResolvedValue({ name: 'Ada L.', email: 'ada@example.com' })
    const form = within(await screen.findByRole('form', { name: 'Who commits' }))
    expect(screen.queryByRole('button', { name: /^Commit/ })).toBeNull()
    await userEvent.type(form.getByRole('textbox', { name: 'Your name' }), 'Ada L.')
    await userEvent.type(form.getByRole('textbox', { name: 'Your e-mail' }), 'ada@example.com')
    answers.git = state()
    await userEvent.click(form.getByRole('button', { name: 'Save' }))
    expect(put).toHaveBeenCalledWith('/projects/p1/git/identity', { name: 'Ada L.', email: 'ada@example.com' })
    expect(await screen.findByRole('button', { name: 'Commit 1 file' })).toBeInTheDocument()
  })
})

describe('sending and bringing', () => {
  const where = { branch: 'feat/halve', remote: 'origin', to: 'develop', head: 'b'.repeat(40) }

  it.each([
    [
      'publish',
      'feat/halve is not on origin yet. Publish it there, with 2 commits? It leaves this computer.',
      'Publish',
    ],
    [
      'elsewhere',
      'Push 2 commits of feat/halve to develop on origin? A plain git push would not send it there.',
      'Push there',
    ],
    ['protected', 'Push 2 commits straight to develop on origin?', 'Push to develop'],
  ])('asks first where a push would %s, and sends nothing more before the yes', async (ask, words, yes) => {
    shown(state(), 'changes')
    const post = vi
      .spyOn(api, 'post')
      .mockResolvedValueOnce({ commit: 'def456', busy: null })
      .mockResolvedValueOnce({ said: null, ask, count: 2, ...where })
      .mockResolvedValueOnce({ said: 'pushed', ask: null, ...where })
    await userEvent.type(await box(), 'Add halve(x)')
    await press('Options')
    await userEvent.click(screen.getByRole('menuitem', { name: 'Commit and push' }))
    expect(await question()).toHaveTextContent(words)
    expect(post.mock.calls.map(([path]) => path)).toEqual(['/projects/p1/git/commit', '/projects/p1/git/push'])
    // (the commit just made: the page has not read git again yet)
    expect(post).toHaveBeenLastCalledWith('/projects/p1/git/push', { ...SHOWN, head: 'def456' })
    await answer(yes)
    expect(post).toHaveBeenLastCalledWith('/projects/p1/git/push', { ...SHOWN, [ask]: true, ...where })
    expect(await screen.findByRole('status')).toHaveTextContent('pushed')
  })

  it.each(['Push to develop', 'Not now'])(
    'does nothing by the second half of a double click on %s, whatever comes to stand under it',
    async name => {
      shown(state({ staged: [] }))
      const post = vi
        .spyOn(api, 'post')
        .mockResolvedValueOnce({ said: null, ask: 'protected', ...where })
        .mockResolvedValue({ said: 'sent', ask: null, ...where })
      await box()
      await press('Push 2 commits')
      await answer(name)
      const sent = post.mock.calls.length
      fireEvent.click(screen.getByRole('button', { name: 'README.md' }), { detail: 2 })
      fireEvent.click(tick('README.md'), { detail: 3 })
      expect(useApp.getState().filesAt.key).toBeNull()
      await act(async () => {})
      expect(post).toHaveBeenCalledTimes(sent)
      expect(sent).toBe(name === 'Not now' ? 1 : 2)
      // The next press is one of its own.
      await press('README.md')
      expect(useApp.getState().filesAt.key).toBe('README.md')
    },
  )

  it('publishes only after asking, and keeps that yes for the next question', async () => {
    shown(state({ staged: [], upstream: null, ahead: null, behind: null }))
    const post = vi
      .spyOn(api, 'post')
      .mockResolvedValueOnce({ said: null, ask: 'publish', ...where })
      .mockResolvedValueOnce({ said: null, ask: 'protected', ...where })
      .mockResolvedValueOnce({ said: 'set up', ask: null, ...where })
    await box()
    await press('Publish this branch')
    await answer('Publish')
    await waitFor(async () => expect(await question()).toHaveTextContent('Push straight to develop'))
    await answer('Push to develop')
    expect(post).toHaveBeenLastCalledWith('/projects/p1/git/push', {
      publish: true,
      protected: true,
      upstream: null,
      ...where,
    })
  })

  it('sends nothing on a yes to what is another by now: asked anew, with how many go', async () => {
    shown(state({ staged: [] }))
    const now = { ...where, head: 'c'.repeat(40), count: 3 }
    const changed = 'This is not what you were shown, and nothing was sent.'
    const post = vi
      .spyOn(api, 'post')
      .mockResolvedValueOnce({ said: null, ask: 'publish', ...where })
      .mockResolvedValueOnce({ said: null, ask: 'protected', ...where })
      .mockRejectedValueOnce(new ApiError(409, '409 Conflict', { said: changed, ask: 'protected', ...now }))
      .mockRejectedValueOnce(new ApiError(409, '409 Conflict', { said: changed, ask: 'moved', ...now, count: 4 }))
      .mockResolvedValueOnce({ said: 'sent', ask: null, ...now })
    await box()
    await press('Push 2 commits')
    await answer('Publish')
    await waitFor(async () => expect(await question()).toHaveTextContent('Push straight to develop on origin?'))
    await answer('Push to develop')
    await waitFor(async () =>
      expect(await question()).toHaveTextContent(`${changed} Push 3 commits straight to develop on origin?`),
    )
    expect(screen.queryByRole('alert')).toBeNull()
    // (the earlier yeses were to something else: none of them is kept)
    await answer('Push to develop')
    const { count: _count, ...named } = now
    expect(post).toHaveBeenLastCalledWith('/projects/p1/git/push', { protected: true, ...named })
    await waitFor(async () =>
      expect(await question()).toHaveTextContent(`${changed} Push 4 commits to develop on origin?`),
    )
    await answer('Push')
    expect(post).toHaveBeenLastCalledWith('/projects/p1/git/push', named)
    expect(await screen.findByRole('status')).toHaveTextContent('sent')
  })

  it('says any other refusal of a push as it is', async () => {
    shown(state({ staged: [] }))
    vi.spyOn(api, 'post').mockRejectedValue(new ApiError(422, 'git push failed: no'))
    await box()
    await press('Push 2 commits')
    expect(await screen.findByRole('alert')).toHaveTextContent('git push failed: no')
  })

  it('offers to follow the branch that is there already, with nothing sent', async () => {
    shown(state({ staged: [], upstream: null, ahead: null, behind: null, there: 'origin/main' }))
    const post = vi
      .spyOn(api, 'post')
      .mockResolvedValueOnce({ said: null, ask: 'publish', there: 'origin/main', ...where })
      .mockResolvedValueOnce({ said: 'set up to track', ask: null })
    await box()
    await press('Full page')
    await userEvent.click(await command('Push'))
    expect(await question()).toHaveTextContent('feat/halve does not follow origin/main, though that is there.')
    await answer('Follow origin/main')
    expect(post.mock.calls.map(([path]) => path)).toEqual(['/projects/p1/git/push', '/projects/p1/git/track'])
  })

  it.each([
    [{ ahead: 2 }, 'Push 2 commits', 'push', SHOWN],
    [{ ahead: 0, behind: 3 }, 'Pull 3 commits', 'pull', {}],
    [{ changed: [], ahead: 1, behind: 3 }, 'Pull 3, then put yours on top', 'pull', { rebase: true }],
  ])('does one thing by the big button: %o', async (over, name, path, body) => {
    shown(state({ staged: [], ...over }))
    const post = vi.spyOn(api, 'post').mockResolvedValue({ said: 'git said so', ask: null })
    await box()
    await press(name)
    expect(post.mock.calls).toEqual([[`/projects/p1/git/${path}`, body]])
    expect(await screen.findByRole('status')).toHaveTextContent('git said so')
  })

  it('has Push in the strip while commits wait, in every part of the page - and a look at the remote', async () => {
    shown(state(), 'changes')
    const post = vi.spyOn(api, 'post').mockResolvedValue({ said: '', ask: null })
    await box()
    const strip = () => within(screen.getByRole('region', { name: 'Where your work stands' }))
    for (const name of [/^Changes/, 'History', /^Branches/, /^Take back/]) {
      await userEvent.click(screen.getByRole('tab', { name }))
      expect(strip().getByRole('button', { name: 'Push 2 commits' })).toBeInTheDocument()
    }
    await press('Look at GitHub again')
    expect(post).toHaveBeenLastCalledWith('/projects/p1/git/fetch', {})
  })
})

describe('files both sides changed', () => {
  it('have no tick and no lines: settled in an editor and said so, or by the Orchestrator', async () => {
    useApp.setState({ projectId: 'p1' })
    const { get } = shown(state({ staged: [], conflicted: [entry('calc.py', 'U')], under_way: 'a merge' }))
    const post = vi.spyOn(api, 'post').mockResolvedValue({ marked: [], left_out: [] })
    expect(await screen.findByText('1 file to settle.')).toBeInTheDocument()
    expect(screen.queryByRole('checkbox', { name: /calc/ })).toBeNull()
    expect(screen.getByRole('button', { name: 'Finish the merge' })).toHaveAttribute('aria-disabled', 'true')
    await press('Settle it')
    expect(get.mock.calls.filter(([path]) => String(path).includes('/changes/diff'))).toEqual([])
    await press('It is settled: calc.py')
    expect(post).toHaveBeenLastCalledWith('/projects/p1/git/stage', {
      paths: ['calc.py'],
      secrets_too: false,
      marks_too: false,
    })
    await press('Ask the Orchestrator to settle it')
    expect(useApp.getState().drafts['new in p1']).toMatch(/"calc\.py" is in conflict/)
    // (asked from the page: back to the chat, where its message box is)
    expect(post).toHaveBeenCalledTimes(1)
  })

  it('with git’s marks still in it is asked about once, and settled on the yes', async () => {
    shown(state({ staged: [], conflicted: [entry('calc.py', 'U')], under_way: 'a merge' }), 'changes')
    const post = vi
      .spyOn(api, 'post')
      .mockResolvedValueOnce({ left_out: [], marked: ['calc.py'] })
      .mockResolvedValueOnce({ left_out: [], marked: ['calc.py'] })
      .mockResolvedValueOnce({ left_out: [], marked: [] })
    await screen.findByText('1 file to settle.')
    await press('calc.py')
    await press('It is settled: calc.py')
    expect(await question()).toHaveTextContent('calc.py still has conflict marks (<<<<<<<)')
    expect(within(await question()).getByRole('button', { name: 'Not yet' })).toHaveFocus()
    await answer('Not yet')
    expect(post).toHaveBeenCalledTimes(1)
    await press('It is settled: calc.py')
    await answer('Settle anyway')
    expect(post).toHaveBeenLastCalledWith('/projects/p1/git/stage', {
      paths: ['calc.py'],
      secrets_too: false,
      marks_too: true,
    })
    expect(screen.queryByRole('alertdialog')).toBeNull()
  })
})

describe('a merge all settled', () => {
  const merging = () => state({ staged: [entry('calc.py')], under_way: 'a merge', merge_message: "Merge branch 'x'" })

  it('has git’s own message in the box, and is finished with it', async () => {
    shown(merging())
    const post = vi.spyOn(api, 'post').mockResolvedValue({ commit: 'abc', busy: null })
    expect(await box()).toHaveValue("Merge branch 'x'")
    await press('Finish the merge')
    expect(post).toHaveBeenLastCalledWith('/projects/p1/git/commit', { ...COMMIT, message: "Merge branch 'x'" })
  })

  it('does not write over what you wrote, nor come back into a box you emptied', async () => {
    const { answers } = shown()
    await userEvent.type(await box(), 'Mine')
    answers.git = merging()
    act(() => useApp.setState(s => ({ gitSwitches: s.gitSwitches + 1 })))
    await screen.findByRole('button', { name: 'Finish the merge' })
    expect(await box()).toHaveValue('Mine')
    await userEvent.clear(await box())
    expect(await box()).toHaveValue('')
    // (the merge over: the box is as any other)
    answers.git = state()
    act(() => useApp.setState(s => ({ gitSwitches: s.gitSwitches + 1 })))
    await screen.findByRole('button', { name: 'Commit 1 file' })
    expect(await box()).toHaveValue('')
  })
})

describe('what is set aside', () => {
  const stash = { index: 0, sha: 'a'.repeat(40), at: 1764300000, message: 'On main: for later' }

  it('is put away, brought back by the commit it is, and deleted only after asking', async () => {
    shown(state({ stashes: 1 }), 'back', { '/git/stashes': [stash] })
    const post = vi.spyOn(api, 'post').mockResolvedValue({ said: '' })
    await screen.findByText('On main: for later')
    await press('Set my changes aside')
    expect(post).toHaveBeenLastCalledWith('/projects/p1/git/stash', { untracked: false })
    await press('With new files too')
    expect(post).toHaveBeenLastCalledWith('/projects/p1/git/stash', { untracked: true })
    await press('Bring back “On main: for later”, and keep it here')
    expect(post).toHaveBeenLastCalledWith('/projects/p1/git/stashes/apply', { sha: stash.sha, pop: false })
    await press('Bring back “On main: for later”')
    expect(post).toHaveBeenLastCalledWith('/projects/p1/git/stashes/apply', { sha: stash.sha, pop: true })
    post.mockClear()
    await press('Delete “On main: for later”')
    expect(post).not.toHaveBeenCalled()
    expect(await question()).toHaveTextContent('What it holds is nowhere else, and gone for good.')
    await answer('Delete it')
    expect(post).toHaveBeenLastCalledWith('/projects/p1/git/stashes/drop', { sha: stash.sha })
  })
})

describe('Branches', () => {
  const feature = {
    name: 'feature',
    ref: 'refs/heads/feature',
    remote: false,
    ahead: 1,
    behind: 0,
    joined: false,
    worktree: null,
    sha: 'a1b2c3d',
    subject: 'fix the login',
    last_at: null,
  }

  it('has yours, the agents’ and the remote’s apart; the chosen one is switched to, or says why not', async () => {
    shown(state(), 'branches')
    const others = [
      { ...feature, name: 'koloni/fix', ref: 'refs/heads/koloni/fix', worktree: 'C:/copy' },
      { ...feature, name: 'origin/main', ref: 'refs/remotes/origin/main', remote: true },
    ]
    act(() => useScm.setState({ git: top({ branches: [feature, ...others] }) }))
    const card = (name: string) => within(screen.getByRole('region', { name }))
    await screen.findByRole('region', { name: 'Your branches' })
    expect(card('Your branches').getByRole('button', { name: /^feature/ })).toBeInTheDocument()
    expect(card('Agents’ copies').getByRole('button', { name: /^koloni\/fix/ })).toBeInTheDocument()
    expect(card('On GitHub').getByRole('button', { name: /^origin\/main/ })).toBeInTheDocument()
    const post = vi.spyOn(api, 'post').mockResolvedValue(top({ branch: 'feature' }))
    await userEvent.click(card('Agents’ copies').getByRole('button', { name: /^koloni\/fix/ }))
    expect(card('The chosen branch').getByRole('button', { name: 'Switch to it' })).toHaveAttribute('aria-disabled')
    expect(
      card('The chosen branch').getByText(/^To switch: It is open in its own folder, C:\/copy/),
    ).toBeInTheDocument()
    await userEvent.click(card('Your branches').getByRole('button', { name: /^feature/ }))
    await press('Switch to it')
    expect(post).toHaveBeenCalledWith('/projects/p1/git/switch', { name: 'feature', new: false })
  })

  it.each([
    ['a branch’s files', 'Look at its files', () => expect(useApp.getState().filesRef).toBe('refs/heads/feature')],
    ['an agent’s copy', /^Look Docs/, () => expect(useApp.getState().selectedNodeId).toBe('agent:docs')],
  ])(
    'opens %s on the canvas: the page asked away, the window closed first where it would lie over it',
    async (_, name, opened) => {
      for (const narrow of [true, false]) {
        vi.stubGlobal('matchMedia', (query: string) => ({ matches: narrow && query === '(max-width: 1199px)' }))
        useApp.setState({
          conv: convState({
            agents: [agent('r', 'completed', { id: 'docs', name: 'Docs writer', copy: { state: 'own' } })],
            merges: [
              {
                id: 'g',
                run_id: 'r',
                agent_id: 'docs',
                status: 'kept',
                files: [],
                kept_in: 'C:/koloni/kept',
                created_at: '2026-11-28T00:00:00Z',
                decided_at: null,
              },
            ],
          }),
          selectedNodeId: null,
          filesRef: null,
        })
        vi.spyOn(api, 'get').mockResolvedValue(state() as never)
        useScm.setState({
          open: true,
          page: 'branches',
          branch: feature.ref,
          git: top({ branches: [feature] }),
          gitOf: 'p',
        })
        render(<Scm projectId="p" />)
        const canvas = vi.fn()
        window.addEventListener(OPEN_CANVAS, canvas)
        await userEvent.click(await screen.findByRole('button', { name }))
        window.removeEventListener(OPEN_CANVAS, canvas)
        expect(canvas).toHaveBeenCalledTimes(1)
        opened()
        expect(useScm.getState().open).toBe(!narrow)
        cleanup()
        vi.restoreAllMocks()
      }
    },
  )
})

describe('a press', () => {
  it('counts for what the button said, not for what it has come to say since', async () => {
    const { answers } = shown()
    const post = vi.spyOn(api, 'post').mockImplementation(async () => {
      answers.git = state({ staged: [] })
      return { commit: 'abc123', busy: null } as never
    })
    const sent = () => post.mock.calls.map(([path]) => String(path).split('/').pop())
    await userEvent.type(await box(), 'Add halve(x)')
    const button = screen.getByRole('button', { name: 'Commit 1 file' })
    button.focus()
    await userEvent.keyboard('{Enter}')
    await waitFor(() => expect(button).toHaveTextContent('Push 2 commits'))
    // The same button, still with the focus: Enter again, Enter held down, a click - meant for the commit.
    expect(button).toHaveFocus()
    await userEvent.keyboard('{Enter}')
    await userEvent.click(button)
    later()
    fireEvent.keyDown(button, { key: 'Enter', repeat: true })
    expect(sent()).toEqual(['commit'])
    // A moment later it is what it says.
    await userEvent.keyboard('{Enter}')
    expect(sent()).toEqual(['commit', 'push'])
  })

  it('twice, as a double click, counts once - whatever it left under the pointer', async () => {
    shown(state({ staged: [] }), 'changes')
    const post = vi.spyOn(api, 'post')
    for (const button of await screen.findAllByRole('button', { name: 'Push 2 commits' }))
      fireEvent.click(button, { detail: 2 })
    expect(post).not.toHaveBeenCalled()
  })

  it('that asks is not answered by the second half of its double click', async () => {
    shown(state({ staged: [] }), 'changes')
    const asked = { branch: 'x', remote: 'origin', to: 'main', there: null, ask: 'protected' }
    const post = vi.spyOn(api, 'post').mockResolvedValue(asked)
    fireEvent.click((await screen.findAllByRole('button', { name: 'Push 2 commits' }))[0])
    const yes = within(await screen.findByRole('alertdialog')).getAllByRole('button')[0]
    fireEvent.click(yes, { detail: 2 })
    expect(screen.getByRole('alertdialog')).toBeInTheDocument()
    expect(post).toHaveBeenCalledTimes(1)
    fireEvent.click(yes, { detail: 1 })
    await waitFor(() => expect(post).toHaveBeenCalledTimes(2))
  })

  it('without a pointer is taken at once, and on a button that sends nothing after its words changed too', async () => {
    shown(state(), 'changes')
    const post = vi.spyOn(api, 'post').mockResolvedValue({ commit: null, busy: null, said: '', ask: null })
    await userEvent.type(await box(), 'Words')
    await press('README.md')
    const toggle = await screen.findByRole('button', { name: 'One column' })
    fireEvent.click(toggle)
    expect(toggle).toHaveTextContent('Side by side')
    fireEvent.click(toggle)
    expect(toggle).toHaveTextContent('One column')
    // (the one that commits sends nothing: ticked just now, it is pressed at once)
    const commit = screen.getByRole('button', { name: 'Commit 1 file' })
    await press('Options')
    fireEvent.click(screen.getByRole('menuitemcheckbox', { name: 'Change the last commit instead' }))
    expect(commit).toHaveTextContent('Change the last commit, with 1 file')
    fireEvent.click(commit)
    expect(post).toHaveBeenLastCalledWith('/projects/p1/git/commit', {
      ...COMMIT,
      message: 'Words',
      amend: state().head,
    })
    await waitFor(() => expect(commit).not.toHaveAttribute('aria-disabled'))
    fireEvent.click(screen.getByRole('button', { name: 'Push 2 commits' }))
    expect(post).toHaveBeenLastCalledWith('/projects/p1/git/push', SHOWN)
  })
})

describe('a question about what goes out or cannot be taken back', () => {
  const asked = { branch: 'x', remote: 'origin', to: 'main', there: null }
  it.each([
    ['publish', 'Not now'],
    ['protected', 'Not now'],
    ['elsewhere', 'Not now'],
  ])('starts on its no: %s', async (ask, no) => {
    shown(state({ staged: [] }))
    vi.spyOn(api, 'post').mockResolvedValue({ ...asked, ask })
    await userEvent.click(await screen.findByRole('button', { name: 'Push 2 commits' }))
    expect(within(await question()).getByRole('button', { name: no })).toHaveFocus()
  })

  it('starts on its no: a secret, a commit under an agent’s work, throwing away, for good, deleting what was set aside', async () => {
    const stash = { index: 0, sha: 'a'.repeat(40), at: null, message: 'for later' }
    const { answers } = shown(state({ stashes: 1 }), 'changes', { '/stashes': [stash] })
    const post = vi.spyOn(api, 'post')
    const no = async (name: string) => {
      expect(within(await question()).getByRole('button', { name })).toHaveFocus()
      await answer(name)
    }
    await userEvent.type(await box(), 'Words')
    post.mockResolvedValueOnce({ marked: [], left_out: ['.env'] })
    await userEvent.click(tick('.env'))
    await no('Leave it out')
    post.mockResolvedValueOnce({ commit: null, busy: 'Coder is at work' })
    await press('Commit 1 file')
    await no('Wait')
    await press('Throw all away')
    await no('Keep')
    post.mockResolvedValueOnce({ discarded: [], stayed: [], not_kept: ['.env'] })
    await press('.env')
    await press('Throw away .env')
    await no('Keep')
    expect(answers.git?.stashes).toBe(1)
    await userEvent.click(screen.getByRole('tab', { name: /^Take back/ }))
    await press('Delete “for later”')
    await no('Keep it')
    expect(post).toHaveBeenCalledTimes(3)
  })
})

describe('“Change the last commit”', () => {
  const last = (sha: string) => top({ current: { sha, subject: 'Before', last_at: null } as never })
  /** Ticked, as History's button does it, with the full page left again. */
  async function ticked() {
    const all = shown(state(), 'changes')
    act(() => useScm.setState({ git: last('aaaaaaa') }))
    await userEvent.type(await box(), 'Better words')
    await press('Options')
    await userEvent.click(screen.getByRole('menuitemcheckbox', { name: 'Change the last commit instead' }))
    await userEvent.keyboard('{Escape}')
    return all
  }
  const isOn = () => screen.queryByRole('button', { name: /^Change the last commit, with/ }) !== null

  it('is said in the small window, and taken off there', async () => {
    await ticked()
    await press('Back to the chat')
    expect(small()).toHaveTextContent('This changes the last commit, “Before”.')
    expect(isOn()).toBe(true)
    await press('Make a new commit instead')
    expect(isOn()).toBe(false)
    expect(small()).not.toHaveTextContent('This changes the last commit')
  })

  it('is done by no command that does not say so', async () => {
    await ticked()
    const post = vi.spyOn(api, 'post').mockResolvedValue({ commit: null, busy: 'Coder is at work' })
    const body = { ...COMMIT, message: 'Better words' }
    await press('Options')
    await userEvent.click(screen.getByRole('menuitem', { name: 'Commit and push' }))
    expect(post).toHaveBeenLastCalledWith('/projects/p1/git/commit', body)
    await answer('Wait')
    for (const name of ['Commit', 'Commit and push']) {
      await userEvent.click(await command(name))
      expect(post).toHaveBeenLastCalledWith('/projects/p1/git/commit', body)
      await answer('Wait')
    }
    expect(post).toHaveBeenCalledTimes(3)
  })

  it('is gone once the project went onto another branch, and does not come back', async () => {
    await ticked()
    act(() => {
      take('p1', last('aaaaaaa'))
      take('p1', { ...last('aaaaaaa'), branch: 'other' })
    })
    await waitFor(() => expect(isOn()).toBe(false))
    expect(useScm.getState().drafts.p1).toMatchObject({ amend: null, message: 'Better words' })
  })

  it('names the commit it was shown for; one that came since is said, and the tick is gone with the old one', async () => {
    const { answers } = await ticked()
    const newer = 'a newer commit came, “From outside”: it is the last one now, and nothing was changed'
    const post = vi.spyOn(api, 'post').mockImplementation(async () => {
      answers.git = state({ head: 'b'.repeat(40) })
      throw new ApiError(422, newer)
    })
    await press('Change the last commit, with 1 file')
    expect(post).toHaveBeenLastCalledWith('/projects/p1/git/commit', {
      ...COMMIT,
      message: 'Better words',
      amend: state().head,
    })
    expect(await screen.findByRole('alert')).toHaveTextContent(newer)
    await waitFor(() => expect(isOn()).toBe(false))
    expect(await box()).toHaveValue('Better words')
    expect(useScm.getState().drafts.p1.amend).toBeNull()
  })

  it('is gone once it was pushed, though more is committed after', async () => {
    const { answers } = await ticked()
    vi.spyOn(api, 'post').mockResolvedValue({ said: 'sent', ask: null })
    answers.git = state({ ahead: 0 })
    await userEvent.click(await command('Push'))
    await waitFor(() => expect(useScm.getState().drafts.p1.amend).toBeNull())
  })
})

describe('a branch that follows another one of this computer', () => {
  it('is said so - and its last commit can be undone, whatever it has over that one', async () => {
    shown(state({ upstream: 'main', upstream_here: true, remote: null, ahead: 0, behind: 0 }), 'back')
    expect(await screen.findByRole('button', { name: 'Undo this commit' })).not.toHaveAttribute('aria-disabled')
    expect(full()).not.toHaveTextContent(/GitHub|a remote again/)
    await press('Back to the chat')
    expect(small()).toHaveTextContent('It follows main, a branch on this computer.')
    expect(screen.queryByRole('button', { name: 'Look again' })).toBeNull()
  })
})

describe('All commands', () => {
  it('keep the chosen one by its name as git is read again, and choose none for you once it is gone', async () => {
    const { answers } = shown(state(), 'changes')
    const post = vi.spyOn(api, 'post')
    await box()
    await press('All commands')
    const chosen = () => screen.getAllByRole('option').find(one => one.ariaSelected === 'true')
    const find = screen.getByRole('combobox', { name: 'Find a command' })
    await userEvent.type(find, 'commit')
    expect(chosen()).toHaveTextContent(/^Commit/)
    const read = async (git: GitState) => {
      answers.git = git
      act(() => useApp.setState(s => ({ gitSwitches: s.gitSwitches + 1 })))
      await act(async () => {})
    }
    // (a merge meanwhile: "Commit" is "Finish the merge" now)
    await read(state({ under_way: 'a merge' }))
    await waitFor(() => expect(screen.getByRole('option', { name: /^Finish the merge/ })).toBeInTheDocument())
    expect(chosen()).toBeUndefined()
    await userEvent.keyboard('{Enter}')
    expect(post).not.toHaveBeenCalled()
    await userEvent.keyboard('{ArrowDown}')
    expect(chosen()).toBe(screen.getAllByRole('option')[0])
  })

  it('are found by your words or git’s, done by Enter, and say why where they are off; Esc closes them', async () => {
    shown(state({ ahead: 0, stashes: 0 }), 'changes')
    const post = vi.spyOn(api, 'post').mockResolvedValue({ said: 'Saved', ask: null })
    await box()
    await press('All commands')
    const find = screen.getByRole('combobox', { name: 'Find a command' })
    expect(find).toHaveFocus()
    await userEvent.type(find, 'git reset')
    const undo = screen.getByRole('option')
    expect(undo).toHaveTextContent('Undo the last commitGitHub has it already.git reset --soft HEAD~1')
    expect(undo).toHaveAttribute('aria-disabled', 'true')
    await userEvent.keyboard('{Enter}')
    expect(post).not.toHaveBeenCalled()
    await userEvent.clear(find)
    await userEvent.type(find, 'include-untracked')
    await userEvent.keyboard('{Enter}')
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(post).toHaveBeenLastCalledWith('/projects/p1/git/stash', { untracked: true })
    await press('All commands')
    await userEvent.type(screen.getByRole('combobox', { name: 'Find a command' }), 'bisect')
    expect(screen.getByText('No command has this word.')).toBeInTheDocument()
    await userEvent.keyboard('{Escape}')
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(screen.getByRole('button', { name: 'All commands' })).toHaveFocus()
  })

  it('open the branch picker, on New branch for that', async () => {
    shown(state(), 'changes')
    await box()
    await userEvent.click(await command('Switch branch'))
    await waitFor(() => expect(screen.getByRole('combobox', { name: 'Switch to a branch' })).toHaveFocus())
    await userEvent.keyboard('{Escape}')
    await userEvent.click(await command('New branch'))
    expect(await screen.findByRole('textbox', { name: /branch/i })).toBeInTheDocument()
  })
})

describe('Write it for me', () => {
  it('writes a request into the chat’s message box after what is typed there, and sends nothing', async () => {
    useApp.setState({ projectId: 'p1', drafts: { 'new in p1': 'Hello' } })
    shown()
    const post = vi.spyOn(api, 'post')
    await box()
    await press('Write it for me')
    expect(useApp.getState().drafts['new in p1']).toMatch(/^Hello\n\nLook at what is staged and commit it/)
    expect(await screen.findByRole('status')).toHaveTextContent('Written into the chat’s message box.')
    expect(post).not.toHaveBeenCalled()
  })

  it('is off with nothing ticked', async () => {
    shown(state({ staged: [] }))
    await box()
    expect(screen.getByRole('button', { name: 'Write it for me' })).toHaveAttribute('title', 'Tick something first.')
  })
})
