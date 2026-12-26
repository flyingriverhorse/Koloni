import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { act } from 'react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { Project, Provider } from '../api/types'
import { useApp } from '../state/store'
import { convState } from '../test-fixtures'
import { PAGE_PLACES } from './ProjectPage'
import { APP_OLD_NAMES, APP_SECTIONS, nameOf } from './sectionNames'
import { SETTINGS } from './settings/list'
import { OpenedSettings, settingsServer } from '../test-settings'
import { useVoice } from '../voice/voice'

// 0.1.11, "Settings in one place": one list of sections - no levels. Where a link or Ctrl+K lands, the keyboard in the
// list, and where every setting is now.

const project: Project = {
  id: 'p',
  name: 'demo',
  root_path: 'C:/demo',
  created_at: 't',
  measure_command: null,
  test_commands: {},
  memory_links: [],
  also_in: [],
  read_in: [],
  pass_env: null,
  held_env: [],
  koloni: { rules_kept: false, rules: null, broken: [] },
}
const WRITER = { choice: 'auto', by: 'processor', why: null, failed: false, card: null }
const other = { ...project, id: 'o', name: 'other' }

/** Settings as the app opens it, with the Project page's window: a place asked of the store is the one shown. */
const Opened = ({ folder = project as Project | null }) => <OpenedSettings folder={folder} />

beforeEach(() => {
  settingsServer(
    {},
    {
      '/projects/p/others-instructions': { paths: [], more: 0, partial: false },
      '/projects/p/map': { parts: [], git: true, partial: false, not_copied: [], big: false },
    },
  )
  act(() => useVoice.setState({ models: { package: true, parts: [], writer: WRITER } as never }))
  const agy = { id: 'a', name: 'agy', kind: 'agy_cli', default_model: 'gemini', models: [] } as unknown as Provider
  useApp.setState({ conv: convState(), projects: [project, other], providers: [agy], settingsAsked: null })
})
afterEach(() => {
  useApp.setState({ conv: null, projects: [], providers: [], settingsAsked: null })
  vi.restoreAllMocks()
})

const nav = () => within(screen.getByRole('navigation', { name: 'Settings sections' }))
const current = () =>
  nav()
    .getAllByRole('button')
    .filter(b => b.getAttribute('aria-current') === 'true')
    .map(b => b.querySelector('b')!.textContent)

test('the list is buttons in their order, reached by the keyboard; a section chosen keeps the focus on its button, a place asked for puts it on the heading', async () => {
  render(<Opened />)
  const buttons = nav().getAllByRole('button')
  buttons[0].focus()
  for (const button of buttons.slice(1)) {
    await userEvent.tab()
    expect(button).toHaveFocus()
  }
  // (the last is the project's own page; back up to Voice, chosen from the keyboard)
  for (let i = 0; i < 2; i++) await userEvent.tab({ shift: true })
  expect(nav().getByRole('button', { name: 'Voice' })).toHaveFocus()
  await userEvent.keyboard('{Enter}')
  expect(current()).toEqual(['Voice'])
  expect(nav().getByRole('button', { name: 'Voice' })).toHaveFocus()
  // A place asked for from elsewhere (a link, Ctrl+K): the focus is on its section's heading.
  act(() => useApp.getState().askSettings('memory'))
  expect(current()).toEqual(['Memory and web'])
  expect(screen.getByRole('heading', { name: 'Memory and web' })).toHaveFocus()
})

test('each place a link or Ctrl+K asks for lands on its section - what is rarely needed there, its fold open; a setting, its row; a place of the Project page, its window over Settings', () => {
  render(<Opened />)
  for (const [key, name] of APP_SECTIONS) {
    act(() => useApp.getState().askSettings(key))
    expect(current(), key).toEqual([name])
  }
  for (const [key, name] of APP_SECTIONS.filter(([key]) => key !== 'data')) {
    act(() => useApp.getState().askSettings(`more-${key}`))
    expect(current(), key).toEqual([name])
    expect(screen.getByRole('button', { name: /^Rarely needed/ }), key).toHaveAttribute('aria-expanded', 'true')
  }
  // (writer, Written down by, is there only once the speech models are known)
  for (const { key, section } of SETTINGS.filter(one => !one.hidden)) {
    act(() => useApp.getState().askSettings(`set-${key}`))
    expect(current(), key).toEqual([nameOf(section)])
    expect(document.getElementById(`set-row-${key}`), key).toBeVisible()
  }
  for (const { place } of PAGE_PLACES) {
    act(() => useApp.getState().askSettings(place))
    expect(screen.getByRole('dialog', { name: 'Project · demo' }), place).toBeVisible()
    expect(screen.getByRole('region', { name: 'Settings' }), place).toBeInTheDocument()
  }
})

/**
 * Every setting Settings and the Project page have a field for, by its field's name, and where it is since 0.1.11's one
 * list (its place before, after #). Each is found once, walking every section with its fold open, then the Project
 * page. (The chat's level, Plan first and model stay under the message box; its folders on their own button,
 * its page scripts over a page's preview; the project map's test commands, slash commands and runs without asking are rows.)
 */
const WHERE: [string | RegExp, string][] = [
  ['Answer in', 'How agents work'], // # The app › Agents
  ['Full access', 'How agents work'], // Permission level
  ['Plan first', 'How agents work'],
  ['Model', 'How agents work'],
  ['Summarise a long context at', 'How agents work'], // Rarely needed; # The app › Agents
  ['Advisor model', 'How agents work'], // Rarely needed; # The app › Agents
  ['Add them, tell me', 'How agents work'], // Rarely needed; # The app › Agents
  ['Advisor asks in one answer', 'How agents work'],
  ['Name', 'How agents work'], // # Slash commands, Rarely needed
  ['A judge looks at commands', 'When you’re asked'],
  ['Judge model', 'When you’re asked'], // # The app › Agents
  ['The Orchestrator decides', 'When you’re asked'],
  ['It goes on after', 'When you’re asked'],
  ['Longest command', 'When you’re asked'], // Rarely needed
  [/^Planted test key/, 'When you’re asked'], // Rarely needed
  ['Monthly budget', 'Limits and money'],
  ['Tokens one message’s work may take', 'Limits and money'],
  ['Agents at work, all chats together', 'Limits and money'], // Rarely needed
  ['Agents at the same time', 'Limits and money'], // Rarely needed
  ['Sub-agent levels', 'Limits and money'], // Rarely needed
  ['Sub-agents per request', 'Limits and money'], // Rarely needed
  ['Tokens of one discussion', 'Limits and money'], // Rarely needed
  ['Candidates at most', 'Limits and money'], // Rarely needed
  ['Evolve rounds', 'Limits and money'], // Rarely needed
  ['Stuck after', 'Limits and money'], // Rarely needed; # The app › Agents
  ['A background agent runs at most', 'Limits and money'], // Rarely needed; # The app › Agents
  ['Your own search (SearXNG)', 'Memory and web'],
  ['A CLI first', 'Memory and web'],
  [/^Let agy search too/, 'Memory and web'], // (with an agy provider)
  ['Knowledge reads at most, files', 'Memory and web'], // Rarely needed; # The app › Agents
  ['Knowledge reads at most, size', 'Memory and web'], // Rarely needed; # The app › Agents
  [/^Show a desktop notification/, 'When you’re asked'],
  ['The whole answer', 'Voice'],
  ['A summary', 'Voice'],
  ['Microphone', 'Voice'],
  ['Voice', 'Voice'],
  ['Rate', 'Voice'],
  ['Normal, 1.5 s', 'Voice'], // When you pause, it waits
  ['Let me interrupt while it reads', 'Voice'],
  ['Automatic', 'Voice'], // Written down by
  ['How the Orchestrator speaks', 'Voice'],
  [/^Include API keys and secrets/, 'Your data'],
  ['Secret variables commands may see', 'Project page'],
  ['Measure command', 'Project page'],
  ['Also look in the memory of other', 'Project page'],
]

test('each setting is set in one place, the one it moved to: walking every section with its fold open, then the Project page, each field is found exactly once', async () => {
  render(<Opened />)
  const seen = new Map<string | RegExp, string[]>(WHERE.map(([label]) => [label, []]))
  const look = (where: string, root = within(screen.getByRole('region', { name: 'Settings' }))) => {
    for (const [label] of WHERE) {
      const found = root
        .queryAllByLabelText(label)
        .filter(field => field.matches('input, select, textarea') && !field.closest('[hidden]'))
      if (found.length) seen.get(label)!.push(`${where} ×${found.length}`)
    }
  }
  for (const [, section] of APP_SECTIONS) {
    await userEvent.click(nav().getByRole('button', { name: new RegExp(`^${section}`) }))
    const fold = document.querySelector('.st-fold[aria-expanded="false"]')
    if (fold) await userEvent.click(fold)
    look(section)
  }
  act(() => useApp.getState().askSettings('project'))
  look('Project page', within(screen.getByRole('dialog', { name: 'Project · demo' })))
  for (const [label, where] of WHERE) expect(seen.get(label), String(label)).toEqual([`${where} ×1`])
})

/** What a hint, a note or a comment names as "Settings › …" in the app's own words, read from the source. */
const sources = import.meta.glob(['../**/*.{ts,tsx}', '!../**/*.test.{ts,tsx}', '!../api/generated.ts'], {
  query: '?raw',
  import: 'default',
  eager: true,
}) as Record<string, string>

test('every “Settings › …” the app’s words point to is a section there is, by its name - none a level (0.1.11), even where the words wrap', () => {
  const names = APP_SECTIONS.map(([, name]) => name)
  // (A path broken over two lines - in a note or a comment - is read as one.)
  const named = Object.entries(sources).flatMap(([file, text]) =>
    [...text.replace(/\s*\n\s*(?:\*|\/\/)?\s*/g, ' ').matchAll(/Settings › ([^'"`]{1,60})/g)].map(
      m => [file, m[1]] as const,
    ),
  )
  expect(named.length).toBeGreaterThan(20)
  for (const [file, rest] of named)
    expect(
      names.some(name => rest.startsWith(name)),
      `${file}: Settings › ${rest}`,
    ).toBe(true)
  // Nor by a level's name or an old section's in its other form.
  const old = Object.values(APP_OLD_NAMES).flat()
  for (const [file, text] of Object.entries(sources))
    expect(text.replace(/\s+/g, ' '), file).not.toMatch(
      new RegExp(`Settings › (This chat|This project|The app|${old.map(one => `${one}\\b`).join('|')})`),
    )
  // (Nor a level's name leading a path of its own: "The app › …".)
  for (const [file, text] of Object.entries(sources))
    expect(text, file).not.toMatch(/\b(The app|This project|This chat) ›/)
})
