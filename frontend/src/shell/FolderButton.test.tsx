import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ComponentProps } from 'react'
import { afterEach, expect, test, vi } from 'vitest'
import { ApiError, api } from '../api/client'
import type { FolderBrowse, Folders, ListedConversation, Project } from '../api/types'
import { conversation } from '../test-fixtures'
import { FolderBrowser } from './FolderBrowser'
import { ProjectPanel } from './FolderButton'
import { HOLDS, WIDE } from './Folders'
import { usePanel } from './usePanel'

afterEach(() => vi.restoreAllMocks())

const folder = (id: string, name: string, created_at = '2026-10-01T00:00:00Z') =>
  ({ id, name, root_path: `C:\\work\\${name}`, created_at }) as Project
const chat = (id: string, project_id: string | null, updated_at: string): ListedConversation => ({
  ...conversation,
  id,
  project_id,
  updated_at,
  kept: false,
  reports: 0,
  backlog_task: null,
  answered: false,
  archived_at: null,
})
const [agent, game, notes] = [folder('a', 'Skyulf-Agent'), folder('g', 'oyun-projesi'), folder('n', 'notes')]

const listing = (path: string, entries: Partial<FolderBrowse['entries'][number]>[] = []): FolderBrowse => {
  const names = path.split('\\')
  return {
    path,
    parts: names.map((name, at) => ({ name: at === 0 ? `${name}\\` : name, path: names.slice(0, at + 1).join('\\') })),
    shortcuts: [{ name: 'Home', path: 'C:\\Users\\me' }],
    blocked: null,
    entries: entries.map(entry => ({
      name: 'x',
      path: `${path}\\${entry.name}`,
      koloni: false,
      git: false,
      hidden: false,
      blocked: false,
      ...entry,
    })),
    more: false,
  }
}

type Props = Omit<ComponentProps<typeof ProjectPanel>, 'at'>

/** The panel with what opens it: on its tab, which the tests' button stands in for. */
function Tab(props: Props) {
  const at = usePanel()
  return (
    <>
      <button ref={at.button} type="button" onClick={() => at.setOpen(true)}>
        tab
      </button>
      <ProjectPanel {...props} at={at} />
    </>
  )
}

function tab(over: Partial<Props> = {}) {
  const props = {
    project: agent,
    projects: [agent, game, notes],
    // (the latest first, as the server lists them)
    conversations: [
      chat('c1', 'n', '2026-10-24T09:00:00Z'),
      chat('c2', 'a', '2026-10-24T08:00:00Z'),
      chat('c3', 'g', '2026-10-20T08:00:00Z'),
    ],
    conversation: null,
    onFolders: vi.fn(async () => {}),
    onDefault: vi.fn(async () => {}),
    onMove: vi.fn(async () => {}),
    onPart: vi.fn(async () => {}),
    onNew: vi.fn(async () => {}),
    onClose: vi.fn(),
    onOpenFolder: vi.fn(async (path: string) => folder('new', path.split('\\').at(-1)!)),
    onBrowse: vi.fn(async (path: string | null) => listing(path ?? 'C:\\Users\\me')),
    full: false,
    ...over,
  }
  render(
    <div className="app">
      <Tab {...props} />
    </div>,
  )
  return props
}

const theTab = () => screen.getByRole('button', { name: 'tab' })
const press = () => userEvent.click(theTab())
const panel = () => screen.getByRole('dialog', { name: 'This project' })

test('the project’s panel has its folder, New chat, its page and its branch, and the folders to change to only when asked', async () => {
  const onProjectPage = vi.fn()
  const { onNew } = tab({ onProjectPage, branch: <button type="button">Branch: main</button> })
  await press()
  expect(within(panel()).getByRole('heading', { name: 'Skyulf-Agent' })).toBeInTheDocument()
  expect(within(panel()).getByText('C:\\work\\Skyulf-Agent')).toBeInTheDocument()
  expect(
    within(panel())
      .getAllByRole('button')
      .map(b => b.textContent),
  ).toEqual(['New chat', 'Project page', 'Branch: main', 'Change main folder', 'Close this tab'])
  expect(panel()).not.toHaveTextContent('Full access')
  await userEvent.click(within(panel()).getByRole('button', { name: 'Project page' }))
  expect(onProjectPage).toHaveBeenCalledOnce()
  expect(theTab()).toHaveFocus()
  await press()
  await userEvent.click(within(panel()).getByRole('button', { name: 'New chat' }))
  expect(onNew).toHaveBeenCalledWith('a')
  expect(screen.queryByRole('dialog')).toBeNull()
})

test('a new chat refused says why, and the panel stays', async () => {
  tab({ onNew: vi.fn(async () => Promise.reject(new ApiError(422, 'the folder is gone'))) })
  await press()
  await userEvent.click(within(panel()).getByRole('button', { name: 'New chat' }))
  expect(await within(panel()).findByRole('alert')).toHaveTextContent('the folder is gone')
})

test('a plain chat’s panel says so and has the folders to give it by last use; its page is what runs without asking', async () => {
  const onProjectPage = vi.fn()
  const { onMove } = tab({ project: null, onProjectPage })
  await press()
  expect(within(panel()).getByText('A plain chat: no files and no commands.')).toBeInTheDocument()
  expect(
    within(panel())
      .getAllByRole('button')
      .map(b => b.textContent),
  ).toEqual([
    'New chat',
    'Runs without asking in this chat',
    expect.stringMatching(/^notesC:\\work\\notes · /),
    expect.stringMatching(/^Skyulf-AgentC:\\work\\Skyulf-Agent · /),
    expect.stringMatching(/^oyun-projesiC:\\work\\oyun-projesi · /),
    'Choose a folder on this computerAny folder can be a project',
    'Close this tab',
  ])
  await userEvent.click(within(panel()).getByRole('button', { name: /^oyun-projesi/ }))
  expect(onMove).toHaveBeenCalledWith('g')
  expect(screen.queryByRole('dialog')).toBeNull()
  await press()
  await userEvent.click(within(panel()).getByRole('button', { name: 'Runs without asking in this chat' }))
  expect(onProjectPage).toHaveBeenCalledOnce()
})

// K-buyuk-proje: the folder's map, as GET /projects/{id}/map says it (only the paths are read).
const mapOf = (...paths: string[]) => ({ parts: paths.map(path => ({ path })) })

// The places never opened, as GET /folders says them: here KOLONİ's own, on the Desktop.
const never: Folders = {
  never: [{ path: 'C:\\Users\\me\\Desktop\\koloni', why: 'it is KOLONİ’s own code and settings' }],
}
const withDocs = { ...agent, also_in: [], read_in: ['D:\\docs'] } as unknown as Project
function inChat(lists: { also_in: string[]; read_in: string[]; named_in?: string[] }, over: Partial<Props> = {}) {
  vi.spyOn(api, 'get').mockImplementation(async (url: string) => (url === '/folders' ? never : mapOf('./')))
  return tab({ project: withDocs, conversation: { ...conversation, ...lists }, ...over })
}
const alsoIn = () => within(panel()).getByRole('region', { name: 'Other folders this chat may use' })

test('the chat’s other folders change at any time: write access is taken back mid-turn too', async () => {
  const { onFolders } = inChat({ also_in: ['C:\\api'], read_in: [] })
  await press()
  await userEvent.click(
    within(alsoIn()).getByRole('button', { name: 'Access to C:\\api: read and write; click for read' }),
  )
  expect(onFolders).toHaveBeenLastCalledWith({ also_in: [], read_in: ['C:\\api'] })
})

test('with no other folder it says so', async () => {
  inChat({ also_in: [], read_in: [] })
  await press()
  expect(alsoIn()).toHaveTextContent('None. Agents see only this project.')
})

test('its panel lists each other folder, shortened, with its access, which a click turns; × takes one off', async () => {
  const { onFolders } = inChat({ also_in: ['C:\\api'], read_in: ['C:\\Users\\me\\Desktop\\Skyulf'] })
  await press()
  expect(within(alsoIn()).getByText('Desktop\\Skyulf')).toHaveAttribute('title', 'C:\\Users\\me\\Desktop\\Skyulf')
  const read = within(alsoIn()).getByRole('button', {
    name: 'Access to C:\\Users\\me\\Desktop\\Skyulf: read; click for read and write',
  })
  expect(read).toHaveTextContent(/^read$/)
  expect(
    within(alsoIn()).getByRole('button', { name: 'Access to C:\\api: read and write; click for read' }),
  ).toHaveTextContent('read and write')
  await userEvent.click(read)
  expect(onFolders).toHaveBeenLastCalledWith({ also_in: ['C:\\api', 'C:\\Users\\me\\Desktop\\Skyulf'], read_in: [] })
  await userEvent.click(within(alsoIn()).getByRole('button', { name: 'Remove C:\\api from this chat' }))
  expect(onFolders).toHaveBeenLastCalledWith({ also_in: [], read_in: ['C:\\Users\\me\\Desktop\\Skyulf'] })
})

test('a folder a message only named says so: open to read, not one you listed as read only (F708 G125)', async () => {
  inChat({ also_in: [], read_in: ['C:\\api', 'D:\\docs'], named_in: ['C:\\api'] })
  await press()
  const rowOf = (path: string) =>
    within(alsoIn())
      .getByRole('button', { name: `Access to ${path}: read; click for read and write` })
      .closest('.folder-row')
  expect(rowOf('C:\\api')).toHaveTextContent('named in a message')
  expect(rowOf('D:\\docs')).not.toHaveTextContent('named in a message')
})

test('a chat not in this folder, or a plain chat, has no other folders in the panel', async () => {
  const get = vi.spyOn(api, 'get')
  tab()
  await press()
  expect(within(panel()).queryByRole('region', { name: 'Other folders this chat may use' })).toBeNull()
  // (nor a part to work in: no map is read)
  expect(get).not.toHaveBeenCalled()
})

test('a folder refused to a plain chat says why; one that is no 409 offers no new chat', async () => {
  const { onMove } = tab({
    project: null,
    onMove: vi.fn(async () => Promise.reject(new ApiError(422, 'not a folder'))),
  })
  await press()
  await userEvent.click(within(panel()).getByRole('button', { name: /^notes/ }))
  expect(onMove).toHaveBeenCalledWith('n')
  expect(within(panel()).getByRole('alert')).toHaveTextContent('not a folder')
  expect(within(panel()).queryByRole('button', { name: /^Open a new chat/ })).toBeNull()
})

test('the main folder is changed: the others by last use and none; one the server refuses offers a new chat, with no folder too', async () => {
  const onMove = vi
    .fn()
    .mockRejectedValueOnce(new ApiError(409, 'this chat changed files'))
    .mockResolvedValue(undefined)
  const { onNew } = tab({ onMove })
  await press()
  const change = () => within(panel()).getByRole('button', { name: 'Change main folder' })
  await userEvent.click(change())
  const folders = within(panel()).getByRole('region', { name: 'Change the main folder' })
  expect(folders).toHaveTextContent('A chat with messages keeps its folder: a new chat opens in the one you pick.')
  expect(
    within(folders)
      .getAllByRole('button')
      .map(b => b.textContent),
  ).toEqual([
    expect.stringMatching(/^notes/),
    expect.stringMatching(/^oyun-projesi/),
    expect.stringMatching(/^Choose a folder/),
    expect.stringMatching(/^Chat without a folder/),
  ])
  await userEvent.click(within(folders).getByRole('button', { name: /^Chat without a folder/ }))
  expect(onMove).toHaveBeenCalledWith(null)
  expect(within(panel()).getByRole('alert')).toHaveTextContent('this chat changed files')
  await userEvent.click(within(panel()).getByRole('button', { name: 'Open a new chat with no folder' }))
  expect(onNew).toHaveBeenCalledWith(null)
  expect(screen.queryByRole('dialog')).toBeNull()
  await press()
  await userEvent.click(change())
  await userEvent.click(within(panel()).getByRole('button', { name: /^oyun-projesi/ }))
  expect(onMove).toHaveBeenLastCalledWith('g')
  expect(screen.queryByRole('dialog')).toBeNull()
})

test('a folder is added from KOLONİ’s folder browser, to read at first; one refused says why in the browser', async () => {
  const onFolders = vi
    .fn()
    .mockRejectedValueOnce(new ApiError(422, "'C:\\work\\Skyulf' is never opened"))
    .mockResolvedValue(undefined)
  const { onBrowse } = inChat(
    { also_in: [], read_in: [] },
    {
      onFolders,
      onBrowse: vi.fn(async (path: string | null) => listing(path ?? 'C:\\Users\\me', [{ name: 'Skyulf', git: true }])),
    },
  )
  await press()
  await userEvent.click(within(alsoIn()).getByRole('button', { name: 'Add a folder' }))
  // (beside the main folder)
  expect(onBrowse).toHaveBeenCalledWith('C:\\work')
  const browser = await screen.findByRole('dialog', { name: 'Add a folder' })
  await userEvent.click(await within(browser).findByRole('button', { name: /^Skyulf/ }))
  await userEvent.click(within(browser).getByRole('button', { name: 'Add "Skyulf"' }))
  expect(onFolders).toHaveBeenLastCalledWith({ also_in: [], read_in: ['C:\\work\\Skyulf'] })
  expect(await within(browser).findByRole('alert')).toHaveTextContent('is never opened')
  await userEvent.click(within(browser).getByRole('button', { name: 'Add "Skyulf"' }))
  expect(screen.queryByRole('dialog', { name: 'Add a folder' })).toBeNull()
  expect(theTab()).toHaveFocus()
})

test('the other folders are saved as the folder’s default only where they are not that already', async () => {
  const { onDefault } = inChat({ also_in: ['C:\\api'], read_in: ['D:\\docs'] })
  await press()
  await userEvent.click(within(alsoIn()).getByRole('button', { name: 'Also in new chats' }))
  expect(onDefault).toHaveBeenCalledWith({ also_in: ['C:\\api'], read_in: ['D:\\docs'] })
})

test('one folder of the chat is kept for the project: added to its default at that access, the rest of it as it was', async () => {
  // (D:\docs is the project's to read in already; the chat writes in it now.)
  const { onDefault } = inChat({ also_in: ['C:\\api', 'D:\\docs'], read_in: ['E:\\notes'] })
  await press()
  await userEvent.click(within(alsoIn()).getByRole('button', { name: 'Keep C:\\api for this project' }))
  expect(onDefault).toHaveBeenLastCalledWith({ also_in: ['C:\\api'], read_in: ['D:\\docs'] })
  await userEvent.click(within(alsoIn()).getByRole('button', { name: 'Keep D:\\docs for this project' }))
  expect(onDefault).toHaveBeenLastCalledWith({ also_in: ['D:\\docs'], read_in: [] })
})

test('a folder the project keeps already, at that access or to write in, or inside one, is not offered again', async () => {
  inChat(
    { also_in: ['D:\\docs\\api'], read_in: ['D:\\docs', 'E:\\notes'] },
    { project: { ...withDocs, also_in: ['D:\\docs'], read_in: [] } },
  )
  await press()
  expect(
    within(alsoIn())
      .getAllByRole('button', { name: /^Keep / })
      .map(b => b.getAttribute('aria-label')),
  ).toEqual(['Keep E:\\notes for this project'])
})

test.each([
  ['the folder’s own defaults', ['D:\\docs']],
  ['the same folders in another order', ['D:\\b', 'D:\\a']],
])('with %s there is nothing to save', async (_, read_in) => {
  inChat(
    { also_in: [], read_in },
    { project: { ...withDocs, read_in: ['D:\\docs', 'D:\\a', 'D:\\b'].filter(f => read_in.includes(f)) } },
  )
  await press()
  expect(within(alsoIn()).queryByRole('button', { name: 'Also in new chats' })).toBeNull()
})

test('a folder that holds a place never opened says only KOLONİ’s tools work there, and read and write on it that it is wide', async () => {
  inChat({ also_in: ['C:\\Users\\me\\Desktop'], read_in: ['D:\\docs'] })
  await press()
  expect(await within(alsoIn()).findByText(`C:\\Users\\me\\Desktop: ${HOLDS}`)).toBeInTheDocument()
  expect(within(alsoIn()).getByText(`C:\\Users\\me\\Desktop: ${WIDE}`)).toBeInTheDocument()
  // (one that holds none: neither)
  expect(within(alsoIn()).queryByText(/^D:\\docs: /)).toBeNull()
})

test('a chat that keeps its folder: the server’s reason is said, and a new chat in the other folder is offered', async () => {
  const why = 'this chat changed files; open a new chat for oyun-projesi'
  const { onNew } = tab({ project: null, onMove: vi.fn(async () => Promise.reject(new ApiError(409, why))) })
  await press()
  await userEvent.click(within(panel()).getByRole('button', { name: /^oyun-projesi/ }))
  expect(within(panel()).getByRole('alert')).toHaveTextContent(why)
  await userEvent.click(within(panel()).getByRole('button', { name: 'Open a new chat in oyun-projesi' }))
  expect(onNew).toHaveBeenCalledWith('g')
  expect(screen.queryByRole('dialog')).toBeNull()
})

test('"Choose a folder" opens the browser beside the folder used last; the folder opened there is made a project and the chat’s', async () => {
  const { onBrowse, onOpenFolder, onMove } = tab({ project: null })
  await press()
  await userEvent.click(within(panel()).getByRole('button', { name: /^Choose a folder/ }))
  const browser = await screen.findByRole('dialog', { name: 'Open a folder' })
  expect(onBrowse).toHaveBeenCalledWith('C:\\work')
  expect(browser).toHaveFocus()
  // Nothing behind it is reached while it is open: it stands beside the app, which is inert.
  const app = document.querySelector('.app')!
  expect(app).toHaveAttribute('inert')
  expect(app.contains(browser)).toBe(false)
  await userEvent.click(within(browser).getByRole('button', { name: 'Open "work"' }))
  expect(onOpenFolder).toHaveBeenCalledWith('C:\\work')
  expect(onMove).toHaveBeenCalledWith('new')
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(app).not.toHaveAttribute('inert')
  expect(theTab()).toHaveFocus()
})

test('the browser lists folders with their marks; a blocked one is faded and never chosen, though one goes inside it; double-click, Enter and the path move about', async () => {
  const onBrowse = vi.fn(async (path: string | null) =>
    path === 'C:\\Users\\me'
      ? {
          ...listing(path, [
            { name: 'Skyulf-Agent', koloni: true, git: true },
            { name: 'Skyulf', git: true },
            { name: '.ssh', hidden: true, blocked: true },
          ]),
          more: true,
        }
      : listing(path ?? '?', path?.endsWith('Skyulf') ? [{ name: 'src' }] : []),
  )
  const onOpen = vi.fn(async () => {})
  render(<FolderBrowser start="C:\Users\me" onBrowse={onBrowse} onOpen={onOpen} onCancel={() => {}} />)
  const list = await screen.findByRole('list', { name: 'Folders in C:\\Users\\me' })
  const row = (name: RegExp) => within(list).getByRole('button', { name })
  expect(row(/^Skyulf-Agent/)).toHaveTextContent('Skyulf-AgentKOLONİ projectgit')
  expect(row(/^Skyulf(?!-)/)).toHaveTextContent('git')
  const ssh = row(/^\.ssh/)
  expect(ssh).toHaveTextContent('always blocked')
  expect(ssh).toHaveClass('folder-blocked', 'folder-hidden')
  expect(screen.getByText('and more…')).toBeInTheDocument()
  // Nothing chosen: Open is the folder listed; a blocked one clicked is not chosen.
  expect(screen.getByRole('button', { name: 'Open "me"' })).toBeInTheDocument()
  await userEvent.click(ssh)
  expect(ssh).not.toHaveAttribute('aria-pressed')
  expect(screen.getByRole('button', { name: 'Open "me"' })).toBeInTheDocument()
  await userEvent.click(row(/^Skyulf(?!-)/))
  expect(row(/^Skyulf(?!-)/)).toHaveAttribute('aria-pressed', 'true')
  await userEvent.click(screen.getByRole('button', { name: 'Open "Skyulf"' }))
  expect(onOpen).toHaveBeenCalledWith('C:\\Users\\me\\Skyulf')
  // Up and down go from folder to folder, Enter goes in; double-click too (into a blocked one as well).
  row(/^Skyulf-Agent/).focus()
  await userEvent.keyboard('{ArrowDown}')
  expect(row(/^Skyulf(?!-)/)).toHaveFocus()
  await userEvent.keyboard('{Enter}')
  expect(onBrowse).toHaveBeenLastCalledWith('C:\\Users\\me\\Skyulf')
  // (Gone in from the list, the keyboard is on the first folder inside.)
  await vi.waitFor(() => expect(row(/^src/)).toHaveFocus())
  const nav = screen.getByRole('navigation', { name: 'Where' })
  await userEvent.click(within(nav).getByRole('button', { name: 'me' }))
  await userEvent.dblClick(row(/^\.ssh/))
  expect(onBrowse).toHaveBeenLastCalledWith('C:\\Users\\me\\.ssh')
})

test('what the server refuses in the browser is said there; a start it cannot list opens at home', async () => {
  const onBrowse = vi.fn(async (path: string | null) => {
    if (path === 'C:\\gone') throw new ApiError(422, "'C:\\gone' is not an existing folder")
    return listing(path ?? 'C:\\Users\\me')
  })
  const onOpen = vi.fn(async () => Promise.reject(new ApiError(422, 'it is the home folder')))
  render(<FolderBrowser start="C:\gone" onBrowse={onBrowse} onOpen={onOpen} onCancel={() => {}} />)
  expect(await screen.findByRole('list', { name: 'Folders in C:\\Users\\me' })).toBeInTheDocument()
  expect(onBrowse).toHaveBeenLastCalledWith(null)
  await userEvent.click(screen.getByRole('button', { name: 'Open "me"' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('it is the home folder')
})

test('the chat is set to one of its folder’s parts or to the whole project (a labelled native select: the keyboard’s too); what the server refuses is said', async () => {
  vi.spyOn(api, 'get').mockResolvedValue(mapOf('./', 'core/', 'web/'))
  const onPart = vi.fn(async (part: string | null) => {
    if (part === 'web/') throw new ApiError(422, '"web/" is not a folder of the project (a link, or gone)')
  })
  tab({ project: withDocs, conversation: { ...conversation, part: 'core/' }, onPart })
  await press()
  const picker = await within(panel()).findByRole('combobox', { name: 'Agents work in' })
  expect(api.get).toHaveBeenCalledWith('/projects/a/map')
  expect(picker).toHaveValue('core/')
  expect(
    within(picker)
      .getAllByRole('option')
      .map(o => o.textContent),
  ).toEqual(['Whole project', 'core/', 'web/'])
  await userEvent.selectOptions(picker, 'Whole project')
  expect(onPart).toHaveBeenLastCalledWith(null)
  await userEvent.selectOptions(picker, 'web/')
  expect(onPart).toHaveBeenLastCalledWith('web/')
  expect(await within(panel()).findByRole('alert')).toHaveTextContent('"web/" is not a folder of the project')
})

test('a folder whose map has no part besides its root offers no part', async () => {
  vi.spyOn(api, 'get').mockResolvedValue(mapOf('./'))
  tab({ project: withDocs, conversation })
  await press()
  await vi.waitFor(() => expect(api.get).toHaveBeenCalledWith('/projects/a/map'))
  expect(within(panel()).queryByRole('combobox')).toBeNull()
})
