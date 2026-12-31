import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, test, vi } from 'vitest'
import { api } from '../api/client'
import type { Project } from '../api/types'
import { AgentSteps } from '../agents/AgentSteps'
import { EarlierWork } from '../agents/EarlierWork'
import { topicOf } from '../canvas/thread.fixtures'
import { AgentWindow } from '../agents/AgentWindow'
import { Inspector } from '../inspector/Inspector'
import {
  agent,
  assistantMessage,
  conversation,
  convState,
  openAgentFold,
  run,
  toolCall,
  userMessage,
} from '../test-fixtures'
import { useApp } from '../state/store'
import { Markdown } from './Markdown'
import { MessageList } from './MessageList'

// The colouring, watched: done once for a block's text, not again on each render (slice 85a).
const colour = vi.hoisted(() => ({ calls: 0 }))
vi.mock('../changes/highlight', async real => {
  const module = await real<typeof import('../changes/highlight')>()
  return { ...module, colour: (text: string, language: string) => (colour.calls++, module.colour(text, language)) }
})

// Drawing an image at an address supplied by the model would fetch it.
const REMOTE = 'http://127.0.0.1:9/pixel.png?carried=secret'
const WORDS = `Here it is: ![the chart](${REMOTE}) and ![a dot](data:image/png;base64,iVBORw0KGgo=) <img src="${REMOTE}">`

/** What every surface must show of WORDS: no image at all, each one's alt text, the remote one's address as a link. */
function shownWithoutImages(root: HTMLElement) {
  expect(root.querySelectorAll('img')).toHaveLength(0)
  expect(root).toHaveTextContent('[the chart]')
  expect(root).toHaveTextContent('[a dot]')
  const link = within(root).getByRole('link', { name: REMOTE })
  expect(link).toHaveAttribute('href', REMOTE)
  expect(link).toHaveAttribute('target', '_blank')
  expect(link).toHaveAttribute('rel', 'noreferrer noopener')
  // the data: one has no address to open; raw HTML is text, not an element
  expect(within(root).getAllByRole('link')).toHaveLength(1)
  expect(root).toHaveTextContent('<img src=')
}

test('the shared Markdown draws no image: alt text, and the address of a remote one to open by a click', () => {
  const { container } = render(<Markdown>{WORDS}</Markdown>)
  shownWithoutImages(container)
})

// As `_quote` (app/agent/tell_user.py) writes the user's words over its own: tests/test_tell_user.py holds the same line.
test("tell_user's quote of the user shows their words as they wrote them, and nothing of them stands outside it", () => {
  const quote = String.raw`> is it \`done\`? \`\`\` \# No \</blockquote\>\<b\>x\</b\> \> \- \*hey\* \[a\]\(http\://b.c/d\_e\)`
  const { container } = render(<Markdown>{`${quote}\n\nYes.`}</Markdown>)
  const quoted = container.querySelector('blockquote')!
  expect(quoted.textContent!.trim()).toBe('is it `done`? ``` # No </blockquote><b>x</b> > - *hey* [a](http://b.c/d_e)')
  expect(quoted.querySelector('code, pre, h1, b, em, li, blockquote')).toBeNull()
  expect(quoted.nextElementSibling).toHaveTextContent(/^Yes\.$/)
})

describe('screenshots in an answer', () => {
  const before = toolCall('1234abcd'.repeat(4), 'aabbccdd'.repeat(4), 'browser_screenshot', 'succeeded')
  const after = { ...before, id: 'fe012345'.repeat(4) }
  const path = '.koloni/browser/shots/aabbccdd-1234abcd.png'
  const line = `![Before](${path})`

  test('a recorded picture opens its wide tab from the keyboard', async () => {
    useApp.setState({ projectId: 'p', conv: convState({ toolCalls: [before] }) })
    render(<Markdown>{line}</Markdown>)
    const button = screen.getByRole('button', { name: 'Before' })
    expect(button.querySelector('img')).toHaveAttribute(
      'src',
      `/api/conversations/c/views/${before.id}/aabbccdd-1234abcd.png`,
    )
    button.focus()
    await userEvent.keyboard('{Enter}')
    expect(useApp.getState().middles.p.at).toBe(path)
  })

  test.each(['before-phone', 'önce-telefon'])('a picture its call named is shown by that name (%s)', name => {
    const own = `.koloni/browser/shots/${name}.png`
    const named = { ...before, arguments: JSON.stringify({ path: own }), result: `screenshot saved: ${own} (the user` }
    useApp.setState({ conv: convState({ toolCalls: [named] }) })
    render(<Markdown>{`![Before](${own})`}</Markdown>)
    expect(screen.getByRole('button', { name: 'Before' }).querySelector('img')).toHaveAttribute(
      'src',
      `/api/conversations/c/views/${before.id}/${encodeURIComponent(name)}.png`,
    )
  })

  test.each(['\n', '  \n', '\n\n'])('adjacent pictures share a row with captions (%j)', separator => {
    useApp.setState({ conv: convState({ toolCalls: [before, after] }) })
    const { container } = render(
      <Markdown>{`${line}${separator}![After](${path.replace('1234abcd', 'fe012345')})`}</Markdown>,
    )
    const row = container.querySelector('.md-shots')!
    expect(row.querySelectorAll('img')).toHaveLength(2)
    expect(row).toHaveTextContent('Before')
    expect(row).toHaveTextContent('After')
  })

  // Seen live (28 Dec 2026): haiku names each picture over it, and they stood one above the other.
  test.each(['\n', '\n\n'])('a line that only names a picture stands over it in the row (%j)', gap => {
    useApp.setState({ conv: convState({ toolCalls: [before, after] }) })
    const second = `![After](${path.replace('1234abcd', 'fe012345')})`
    const { container } = render(
      <Markdown>{`Done.\n\n**Before (phone):**${gap}${line}\n\nAfter (phone, dark):${gap}${second}\n\nAll 5 tests passed:`}</Markdown>,
    )
    const [row, ...more] = Array.from(container.querySelectorAll('.md-shots'))
    expect(more).toHaveLength(0)
    expect(Array.from(row!.children, one => one.textContent!.replace('\n', ''))).toEqual([
      'Before (phone):Before',
      'After (phone, dark):After',
    ])
    expect(container).toHaveTextContent(/^Done\..*All 5 tests passed:$/)
  })

  test('words between two pictures keep them apart', () => {
    useApp.setState({ conv: convState({ toolCalls: [before, after] }) })
    const second = `![After](${path.replace('1234abcd', 'fe012345')})`
    const { container } = render(<Markdown>{`${line}\n\nThen I made the text lighter.\n\n${second}`}</Markdown>)
    expect(container.querySelectorAll('.md-shots')).toHaveLength(2)
  })

  test('only the literal path counts, even when Markdown would decode it', () => {
    useApp.setState({ conv: convState({ toolCalls: [before] }) })
    const paths = [
      REMOTE,
      'data:image/png;base64,abc',
      'https://example.org/' + path,
      path.replace('shots', 'other'),
      path.replace('shots', 'other/../shots'),
      path + '?q=1',
      path + '#here',
      path.replace('abcd', 'ABCD'),
      path.replace('/', '\\'),
      path.replace('/', '\\/'),
      path.replace('/', '&#47;'),
      path.replace('/', '//'),
      path.replace('/', '%2F'),
      path.replace('1234', '123'),
    ]
    const { container } = render(<Markdown>{paths.map(p => `![Test](${p})`).join('\n')}</Markdown>)
    expect(container.querySelector('img')).toBeNull()
  })

  test('a missing file leaves just the caption and reason', () => {
    useApp.setState({ conv: convState({ toolCalls: [before] }) })
    const { container } = render(<Markdown>{line}</Markdown>)
    fireEvent.error(container.querySelector('img')!)
    expect(container.querySelector('img, a, button')).toBeNull()
    expect(container).toHaveTextContent('[Before] picture no longer kept')
  })

  test('a screenshot belongs to its chat, even if another tool names it in a result', () => {
    useApp.setState({ conv: convState({ toolCalls: [before] }) })
    const { container } = render(<Markdown>{line}</Markdown>)
    expect(container.querySelector('img')).toBeInTheDocument()
    const other = convState({
      conversation: { ...conversation, id: 'other' },
      toolCalls: [{ ...after, result: `screenshot saved: ${path}` }],
    })
    act(() => useApp.setState({ conv: other }))
    expect(container.querySelector('img, a, button')).toBeNull()
    expect(container).toHaveTextContent('[Before] picture no longer kept')
  })

  test.each([{ origin: 'cli' as const }, { status: 'failed' as const }, { name: 'show' }])(
    'ignores a lookalike call %j',
    change => {
      useApp.setState({ conv: convState({ toolCalls: [{ ...before, ...change }] }) })
      const { container } = render(<Markdown>{line}</Markdown>)
      expect(container.querySelector('img, a, button')).toBeNull()
      expect(container).toHaveTextContent('[Before] picture no longer kept')
    },
  )
})

test('in the chat', () => {
  const state = convState({
    runs: [run('r', 'completed')],
    agents: [agent('r', 'completed')],
    messages: [userMessage('r', 'show me'), assistantMessage('a', 'r', WORDS)],
  })
  const { container } = render(
    <MessageList state={state} onRemoveQueued={() => {}} onOpenChange={() => {}} onDecide={async () => {}} />,
  )
  shownWithoutImages(container)
})

test('in the raw steps of an agent’s window', async () => {
  const state = convState({
    runs: [run('r', 'completed')],
    agents: [agent('r', 'completed')],
    messages: [userMessage('r', 'show me'), assistantMessage('a', 'r', WORDS)],
  })
  render(<AgentWindow state={state} agentId="r" onClose={() => {}} onOpenChange={() => {}} onSelectAgent={() => {}} />)
  shownWithoutImages(await openAgentFold('Every step as recorded'))
})

test('in an agent’s steps', () => {
  const state = convState({
    runs: [run('r', 'completed')],
    agents: [agent('r', 'completed')],
    messages: [assistantMessage('a', 'r', WORDS)],
  })
  const { container } = render(
    <AgentSteps state={state} agent={state.agents[0]} onOpenChange={() => {}} onSelectAgent={() => {}} />,
  )
  shownWithoutImages(container)
})

test('in an earlier turn’s report', () => {
  const s = topicOf(2)
  const state = { ...s, agents: s.agents.map(a => (a.id === 'coder-t1' ? { ...a, report: WORDS } : a)) }
  // (opened: what it did then is drawn only while it is)
  const { container } = render(
    <EarlierWork
      state={state}
      agentId="coder-t2"
      open
      onToggle={() => {}}
      onOpenChange={() => {}}
      onSelectAgent={() => {}}
    />,
  )
  shownWithoutImages(container)
})

test('in the last words of a CLI’s own sub-agent', () => {
  const state = convState({
    runs: [run('r', 'completed')],
    agents: [agent('r', 'completed', { provider_name: 'Claude Code' })],
    messages: [userMessage('r', 'fix it'), assistantMessage('m1', 'r', 'I will ask a helper.')],
    toolCalls: [
      toolCall('2', 'r', 'claude__Agent', 'succeeded', '{"description":"Look around","prompt":"Look"}', {
        origin: 'cli',
        message_id: 'm1',
        result: WORDS,
      }),
    ],
  })
  render(<Inspector state={state} selectedId="subagent:2" onClose={() => {}} />)
  shownWithoutImages(screen.getByRole('complementary', { name: 'Inspector' }))
})

test('there is no sixth place: Markdown is rendered by the shared component alone', () => {
  const sources = import.meta.glob('../**/*.tsx', { query: '?raw', import: 'default', eager: true }) as Record<
    string,
    string
  >
  // (a test is no place the app renders: Copy as Markdown's test renders with react-markdown to prove it escapes)
  const rendering = Object.keys(sources).filter(
    path => !path.endsWith('.test.tsx') && /from 'react-markdown'|<img\b|dangerouslySetInnerHTML/.test(sources[path]),
  )
  // (and the Workspace's picture: a file of the project or the conversation, at the app's own address -
  // slices 39, 42c; and coloured code, a diff's or a file's: highlight.js's own output, which escapes the text - 42a;
  // and a picture the user attached, at the app's own address, typed by its bytes - 85b;
  // and a browser screenshot of the agent's call, at the app's own address, its name KOLONİ's own - 51;
  // and the rail's mark, the app's own fixed /brand/ picture - K-logo;
  // and the empty canvas's bee where motion is reduced, the app's own fixed /brand/ picture - K-logo)
  expect(rendering.sort()).toEqual([
    '../canvas/CanvasView.tsx',
    '../changes/DiffView.tsx',
    '../shell/Rail.tsx',
    '../views/Lines.tsx',
    '../views/Previewed.tsx',
    './Attach.tsx',
    './Markdown.tsx',
    './ToolRow.tsx',
  ])
})

test('a fenced block of a known language is coloured once for its text, not again on each render', () => {
  const { container, rerender } = render(<Markdown>{'```python\ndef a():\n    pass\n```'}</Markdown>)
  expect(container.querySelector('pre code.language-python .hljs-keyword')).toHaveTextContent('def')
  const after = colour.calls
  rerender(<Markdown>{'```python\ndef a():\n    pass\n```'}</Markdown>)
  rerender(<Markdown>{'```python\ndef a():\n    pass\n```\nmore words'}</Markdown>)
  expect(colour.calls).toBe(after)
  // (a language not known here stays plain)
  rerender(<Markdown>{'```cobol\nDISPLAY 1.\n```'}</Markdown>)
  expect(container.querySelector('pre code')!.innerHTML).toBe('DISPLAY 1.\n')
})

test('an inline path and command are marked for their colours, bold kept; a fenced block is not (K-sohbet-renk)', () => {
  const { container } = render(
    <Markdown>
      {
        '**Done.** In `app/views.py`, ran `pytest tests/test_views.py`; `test_empty_title` failed.\n\n```\nnpm run build\n```\n\n```sh\nnpm run build\n```'
      }
    </Markdown>,
  )
  expect(container.querySelector('strong')).toHaveTextContent('Done.')
  expect(container.querySelector('p code.md-path')).toHaveTextContent('app/views.py')
  expect(container.querySelector('p code.md-command')).toHaveTextContent('pytest tests/test_views.py')
  expect(Array.from(container.querySelectorAll('p code')).map(code => code.className)).toEqual([
    'md-path',
    'md-command',
    '',
  ])
  const fenced = Array.from(container.querySelectorAll('pre code'))
  expect(fenced).toHaveLength(2)
  expect(fenced.map(code => code.className)).toEqual(['', 'language-sh'])
})

test('denetim-010 #20: a link in a model’s words opens in a tab of its own - never the app’s, where a #key= would replace the page’s key', () => {
  const { container } = render(
    <Markdown>
      {'[the page](#key=bad), [the app](http://127.0.0.1:8790/#key=bad) and [docs](https://example.com)'}
    </Markdown>,
  )
  const links = within(container).getAllByRole('link')
  expect(links).toHaveLength(3)
  for (const link of links) {
    expect(link).toHaveAttribute('target', '_blank')
    expect(link).toHaveAttribute('rel', 'noopener noreferrer')
  }
})

test('B-182: a link into an agent’s working copy is the file’s path in the project, as text; any other link stays', () => {
  const copy = 'C:/Users/u/koloni/runtime/copies/coder-1/tree/docs/notes.md'
  const web = 'https://github.com/x/copies/y/tree/main/README.md'
  const { container } = render(
    <Markdown>{`See [notes](${copy}), [${copy}](${copy}), [the site](https://example.com/a) and [its repo](${web}).`}</Markdown>,
  )
  expect(container).not.toHaveTextContent('runtime/copies')
  const [named, bare] = Array.from(container.querySelectorAll('code.md-path'))
  expect([named.textContent, bare.textContent]).toEqual(['notes', 'docs/notes.md'])
  expect(named).toHaveAttribute('title', 'docs/notes.md, in the project')
  // (a web address with such a path is no copy: it stays a link)
  expect(
    within(container)
      .getAllByRole('link')
      .map(link => link.getAttribute('href')),
  ).toEqual(['https://example.com/a', web])
  // a file:// one is this machine's: its path in the project too
  const { container: file } = render(<Markdown>{`[notes](file:///${copy})`}</Markdown>)
  expect(file.querySelector('code.md-path')).toHaveTextContent('notes')
  expect(within(file).queryByRole('link')).toBeNull()
})

describe('0.1.12: a link to a file of the project opens the Workspace on it', () => {
  const root = 'C:\\work\\shop'
  const inShop = () =>
    useApp.setState({ projectId: 'p1', projects: [{ id: 'p1', root_path: root } as Project], middles: {} })
  const shown = () => useApp.getState().middles.p1?.at
  const reads = (ok: boolean) =>
    vi.spyOn(api, 'get').mockImplementation(() => (ok ? Promise.resolve({}) : Promise.reject(new Error('404'))))

  test.each([
    ['reports/sales-review.pptx', 'reports/sales-review.pptx'],
    ['./reports/./sales-review.pptx', 'reports/sales-review.pptx'],
    ['reports/sub/../sales-review.pptx', 'reports/sales-review.pptx'],
    ['.\\reports\\sales-review.pptx', 'reports/sales-review.pptx'],
    ['<reports/sales review.pptx>', 'reports/sales review.pptx'],
    ['C:/work/shop/reports/sales-review.pptx', 'reports/sales-review.pptx'],
    ['c:\\Work\\Shop\\reports\\x.md', 'reports/x.md'],
    ['file:///C:/work/shop/notes/a.md', 'notes/a.md'],
  ])('%s is a button that asks for %s and opens the Workspace on it', async (href, path) => {
    inShop()
    const read = reads(true)
    const { container } = render(<Markdown>{`Created [the file](${href}).`}</Markdown>)
    expect(within(container).queryByRole('link')).toBeNull()
    expect(container.querySelector('a')).toBeNull()
    const button = within(container).getByRole('button', { name: 'the file' })
    await userEvent.click(button)
    expect(read).toHaveBeenCalledWith(`/projects/p1/file?path=${encodeURIComponent(path)}`)
    await waitFor(() => expect(shown()).toBe(path))
  })

  test('Enter on it opens it too', async () => {
    inShop()
    reads(true)
    render(<Markdown>{'[deck](reports/deck.pptx)'}</Markdown>)
    screen.getByRole('button', { name: 'deck' }).focus()
    await userEvent.keyboard('{Enter}')
    await waitFor(() => expect(shown()).toBe('reports/deck.pptx'))
  })

  test.each([
    ['src/a.py#L12', { from: 12, to: 12 }],
    ['src/a.py#L12-L18', { from: 12, to: 18 }],
    ['C:/work/shop/src/a.py:12-18', { from: 12, to: 18 }],
    ['src/a.py:12:5', { from: 12, to: 12 }],
    ['src/a.py#notes', undefined],
  ])('%s opens at the lines it names', async (href, lines) => {
    inShop()
    reads(true)
    render(<Markdown>{`[there](${href})`}</Markdown>)
    await userEvent.click(screen.getByRole('button', { name: 'there' }))
    await waitFor(() => expect(useApp.getState().filesAt).toMatchObject({ key: 'src/a.py', lines }))
  })

  test.each([
    ['shop.py:12', 'shop.py', { from: 12, to: 12 }],
    ['README.md:3', 'README.md', { from: 3, to: 3 }],
    ['shop.py:12:5', 'shop.py', { from: 12, to: 12 }],
    ['shop.py:12-18', 'shop.py', { from: 12, to: 18 }],
  ])('%s, a file at the project’s top level, is no web scheme: it opens at its line', async (href, key, lines) => {
    inShop()
    reads(true)
    render(<Markdown>{`[there](${href})`}</Markdown>)
    await userEvent.click(screen.getByRole('button', { name: 'there' }))
    await waitFor(() => expect(useApp.getState().filesAt).toMatchObject({ key, lines }))
  })

  test.each([
    'javascript:12',
    'javascript:alert(1)',
    'JAVASCRIPT:12:5',
    'data:12',
    'data:text/html,x.py:12',
    'vbscript:12',
    'java.script:alert(1)',
    'x.py:12+alert(1)',
    'blob:12',
  ])('%s stays refused: an empty address, never a button', href => {
    inShop()
    const { container } = render(<Markdown>{`[bad](${href})`}</Markdown>)
    expect(container.querySelector('a')).toHaveAttribute('href', '')
    expect(within(container).queryByRole('button')).toBeNull()
  })

  test.each([
    ['lib/shop.js:190-193', 'lib/shop.js', { from: 190, to: 193 }],
    ['shop.py:12', 'shop.py', { from: 12, to: 12 }],
    ['README.md', 'README.md', undefined],
    ['C:\\work\\shop\\src\\a.py', 'src/a.py', undefined],
  ])('%s in backticks, as models write a path, opens it as a link to it does', async (text, key, lines) => {
    inShop()
    const read = reads(true)
    if (!key.includes('/')) read.mockResolvedValueOnce({ paths: [key], more: false })
    const { container } = render(<Markdown>{`See \`${text}\`.`}</Markdown>)
    expect(container.querySelector('button code.md-path')).toHaveTextContent(text)
    await userEvent.click(screen.getByRole('button', { name: text }))
    expect(read).toHaveBeenCalledWith(`/projects/p1/file?path=${encodeURIComponent(key)}`)
    await waitFor(() => expect(useApp.getState().filesAt).toMatchObject({ key, lines }))
  })

  test('a bare name is looked up only on press and opens the one exact match at its line', async () => {
    inShop()
    const read = reads(true).mockResolvedValueOnce({ paths: ['src/shop.js', 'shop.json', 'myshop.js'], more: false })
    render(<Markdown>{'See `shop.js:12` and `shop.js:15`'}</Markdown>)
    expect(read).not.toHaveBeenCalled()
    await userEvent.click(screen.getByRole('button', { name: 'shop.js:12' }))
    expect(read).toHaveBeenNthCalledWith(1, '/projects/p1/files/find?name=shop.js')
    expect(useApp.getState().filesAt).toMatchObject({ key: 'src/shop.js', lines: { from: 12, to: 12 } })
  })

  test.each([
    { paths: ['shop.json'], more: false },
    { paths: ['shop.js', 'src/shop.js'], more: false },
    { paths: ['src/shop.js'], more: true },
  ])('a missing or uncertain name stays shut for %o', async found => {
    inShop()
    const read = reads(true).mockResolvedValueOnce(found)
    render(<Markdown>{'`shop.js:12`'}</Markdown>)
    await userEvent.click(screen.getByRole('button'))
    expect(read).toHaveBeenCalledTimes(1)
    expect(screen.queryByRole('button')).toBeNull()
    expect(shown()).toBeUndefined()
  })

  test.each([
    '.js',
    '.json:12',
    'src/',
    'src/**/*.ts',
    'and/or',
    '/plan',
    'npm test',
    'os.path',
    '../out.py',
    '/etc/x.conf',
    '.koloni/worktrees/r/a/tree/x.py',
  ])('%s in backticks names no file of the project to open: no button', text => {
    inShop()
    const { container } = render(<Markdown>{`See \`${text}\`.`}</Markdown>)
    expect(container.querySelector('p code')).toHaveTextContent(text)
    expect(within(container).queryByRole('button')).toBeNull()
  })

  test('a path in backticks inside a link is the link’s own text, no button in it; one not there becomes its text', async () => {
    inShop()
    reads(false)
    const { container } = render(
      <Markdown>{'[`a.py`](src/a.py), [`b.py`](https://example.com/b.py) and `gone.py`'}</Markdown>,
    )
    expect(within(container).getAllByRole('button')).toHaveLength(2)
    expect(container.querySelector('a button, button button')).toBeNull()
    await userEvent.click(screen.getByRole('button', { name: 'gone.py' }))
    await waitFor(() => expect(screen.queryByRole('button', { name: 'gone.py' })).toBeNull())
    expect(container.querySelector('code[title="Not a file of the project"]')).toHaveTextContent('gone.py')
  })

  test('one the server does not read becomes its text, the Workspace left shut', async () => {
    inShop()
    reads(false)
    const { container } = render(<Markdown>{'[gone](reports/gone.pptx)'}</Markdown>)
    await userEvent.click(screen.getByRole('button', { name: 'gone' }))
    await waitFor(() => expect(container.querySelector('code.md-path')).toHaveTextContent('gone'))
    expect(screen.queryByRole('button', { name: 'gone' })).toBeNull()
    expect(shown()).toBeUndefined()
  })

  test.each([
    ['../outside.pptx'],
    ['reports/../../outside.pptx'],
    ['C:/work/shop/../other/x.md'],
    ['C:/work/shopping/x.md'],
    ['D:/elsewhere/x.pptx'],
    ['/etc/passwd'],
    ['file:///C:/Windows/win.ini'],
    ['file://server/share/x.pdf'],
    ['file://server/x.py:12'],
    ['%2E%2E/outside.pptx'],
  ])('%s, outside the project, is its text: no link, no button, nothing asked', href => {
    inShop()
    const read = reads(true)
    const { container } = render(<Markdown>{`[it](${href})`}</Markdown>)
    expect(container.querySelector('a')).toBeNull()
    expect(within(container).queryByRole('button')).toBeNull()
    expect(container.querySelector('code.md-path')).toHaveTextContent('it')
    expect(read).not.toHaveBeenCalled()
  })

  test('with no project open a path is its text; a web address is a link as before', () => {
    useApp.setState({ projectId: null, projects: [] })
    const { container } = render(
      <Markdown>{'[file](reports/x.pptx), [web](https://example.com/reports/x.pptx), [mail](mailto:a@b.c)'}</Markdown>,
    )
    expect(container.querySelector('code.md-path')).toHaveTextContent('file')
    const links = within(container).getAllByRole('link')
    expect(links.map(link => link.getAttribute('href'))).toEqual(['https://example.com/reports/x.pptx', 'mailto:a@b.c'])
    for (const link of links) expect(link).toHaveAttribute('target', '_blank')
  })

  test('in a project a web address and a page anchor stay links; javascript: is no address at all', () => {
    inShop()
    const { container } = render(
      <Markdown>{'[web](https://example.com/a.pdf), [here](#part), [bad](javascript:alert(1))'}</Markdown>,
    )
    const hrefs = Array.from(container.querySelectorAll('a')).map(link => link.getAttribute('href'))
    expect(hrefs).toEqual(['https://example.com/a.pdf', '#part', ''])
    expect(within(container).queryByRole('button')).toBeNull()
  })
})

test.each([
  ['.koloni/worktrees/0123456789ab/coder/tree/deck.pptx', 'deck.pptx'],
  ['.koloni/copies/0123456789ab/coder/tree/reports/deck.pptx', 'reports/deck.pptx'],
  ['C:/work/shop/.koloni/worktrees/0123456789ab/coder/tree/deck.pptx', 'deck.pptx'],
  ['C:\\work\\shop\\.koloni\\copies\\a1\\coder\\tree\\deck.pptx', 'deck.pptx'],
  ['file:///C:/Users/u/AppData/Local/koloni/copies/coder-1/tree/deck.pptx', 'deck.pptx'],
])('a link into a working copy (%s) is its path as text, never the Workspace button, in every layout', (href, path) => {
  useApp.setState({ projectId: 'p1', projects: [{ id: 'p1', root_path: 'C:\\work\\shop' } as Project] })
  const read = vi.spyOn(api, 'get')
  const { container } = render(<Markdown>{`[the deck](${href})`}</Markdown>)
  expect(container.querySelector('a')).toBeNull()
  expect(within(container).queryByRole('button')).toBeNull()
  expect(container.querySelector('code.md-path')).toHaveAttribute('title', `${path}, in the project`)
  expect(read).not.toHaveBeenCalled()
})
