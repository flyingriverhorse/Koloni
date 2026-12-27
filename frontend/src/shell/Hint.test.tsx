import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, onTestFinished, test, vi } from 'vitest'
import type { Merge, Project, Provider } from '../api/types'
import { LimitsTab } from '../models/LimitsTab'
import { BacklogPage } from '../backlog/BacklogPage'
import { TodayView } from '../usage/TodayView'
import { SecretWanted } from '../commands/SecretWanted'
import { MergeCard } from '../changes/MergeCard'
import { memoryRecord, projectMemory, toolCall } from '../test-fixtures'
import { MemoryPage } from '../memory/MemoryPage'
import { useApp } from '../state/store'
import { Hint } from './Hint'
import { openSettings } from '../test-settings'

test('a short explanation behind ⓘ: shown while hovered, kept by a click or a key, closed by Esc - the hint only - a click elsewhere or its button', async () => {
  const panelHeard = vi.fn()
  document.addEventListener('keydown', panelHeard, true)
  render(
    <div>
      <input aria-label="Field" aria-describedby="note rest" />
      <span id="note">The first sentence.</span> <Hint id="rest">The second. And the third.</Hint>
      <button type="button">Elsewhere</button>
    </div>,
  )
  const button = screen.getByRole('button', { name: 'About this' })
  const rest = screen.getByText('The second. And the third.')
  // Closed, it is on the page all the same: the field and the button are described by it.
  expect(rest).not.toBeVisible()
  expect(screen.getByLabelText('Field')).toHaveAccessibleDescription('The first sentence. The second. And the third.')
  expect(button).toHaveAccessibleDescription('The second. And the third.')
  expect(button).toHaveAttribute('aria-expanded', 'false')

  await userEvent.hover(button)
  expect(rest).toBeVisible()
  await userEvent.unhover(button)
  await waitFor(() => expect(rest).not.toBeVisible())

  await userEvent.click(button)
  await userEvent.unhover(button)
  await new Promise(done => setTimeout(done, 200))
  expect(rest).toBeVisible()
  expect(button).toHaveAttribute('aria-expanded', 'true')
  await userEvent.keyboard('{Escape}')
  expect(rest).not.toBeVisible()
  expect(button).toHaveFocus()
  expect(panelHeard).not.toHaveBeenCalled()

  await userEvent.keyboard('{Enter}')
  expect(rest).toBeVisible()
  // The focus gone on: it would cover what the focus went to.
  await userEvent.tab()
  expect(rest).not.toBeVisible()
  await userEvent.click(button)
  expect(rest).toBeVisible()
  await userEvent.click(screen.getByRole('button', { name: 'Elsewhere' }))
  expect(rest).not.toBeVisible()
  await userEvent.click(button)
  await userEvent.click(button)
  expect(rest).not.toBeVisible()
  document.removeEventListener('keydown', panelHeard, true)
})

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

test('a note with a hint loses nothing: its first sentence stands, the rest is behind ⓘ, and its field points at both for its description', async () => {
  await openSettings()
  const nav = within(screen.getByRole('navigation', { name: 'Settings sections' }))
  const section = async (name: string) => {
    await userEvent.click(nav.getByRole('button', { name }))
    const fold = screen.queryByRole('button', { name: /^Rarely needed/ })
    if (fold?.getAttribute('aria-expanded') === 'false') await userEvent.click(fold)
  }
  await section('Limits and money')
  const field = screen.getByLabelText('Agents at work, all chats together')
  const first = screen.getByText('When that many are at work, a new one waits for its turn.')
  const rest = screen.getByText(
    /^When that many are at work, a new agent .* The Chats list shows which chats are at work\.$/,
  )
  expect(first.closest('.hint')).toBeNull()
  expect(rest).not.toBeVisible()
  // The field is described by its line and by the rest, in that order, and not by the button that opens it - closed as
  // well as open (e2e/31 holds the browser to that).
  expect(field).toHaveAttribute('aria-describedby', `${first.parentElement!.id} ${rest.id}`)
  expect(field).toHaveAccessibleDescription(/^When that many .* its turn\. When that many .* holds no slot\. The Chats/)
  // every hint on this page, section by section: none of them open, each with something in it;
  // and what warns of what a setting runs, spends or does not hold is never behind one: it is read before the field is set
  const warnings: [string, RegExp][] = [
    ['When you’re asked', /Each look is one request on your plan or your bill/],
    ['Limits and money', /A CLI that reports no tokens is not held to it/],
    ['Limits and money', /Agents on a CLI spend your subscription together/],
    ['Limits and money', /A model that reports no tokens is not held to it/],
    ['Memory and web', /A search through a CLI is one model run on your plan/],
  ]
  let shown = ''
  for (const [name, warning] of warnings) {
    if (name !== shown) {
      await section(name)
      const hints = Array.from(document.querySelectorAll('.hint-bubble'))
      expect(hints.length, name).toBeGreaterThan(0)
      for (const hint of hints) {
        expect(hint).not.toBeVisible()
        expect(hint.textContent!.trim().length).toBeGreaterThan(20)
      }
      shown = name
    }
    expect(screen.getByText(warning).closest('.hint')).toBeNull()
  }
  vi.restoreAllMocks()
})

const local: Provider = {
  id: 'p1',
  name: 'Local',
  kind: 'openai_compat',
  base_url: 'http://127.0.0.1:8080/v1',
  default_model: null,
  executable: null,
  mode: null,
  options: null,
  for_agents: false,
  note: null,
  models: [],
  only_listed: false,
  max_running: null,
  plan: false,
  step_down_at: null,
  day_limit: null,
  month_limit: null,
  has_key: false,
  position: 0,
  created_at: 't',
  updated_at: 't',
}

/**
 * The other pages made plainer: what warns of what a thing runs, spends, sends or does not hold is in sight there too -
 * on the page, not behind an ⓘ nor in a closed "How this works".
 */
const elsewhere: [string, () => Promise<void>, RegExp[]][] = [
  [
    'Memory',
    async () => {
      // A preference suggested.
      useApp.setState({ projectId: 'p', projects: [project], providers: [local] })
      onTestFinished(() => useApp.setState({ projectId: null, projects: [], providers: [] }))
      const none = vi.fn(async () => {})
      const suggested = memoryRecord('s1', {
        tier: 'preference',
        status: 'proposed',
        origin: 'auto',
        text: 'short answers',
        about: null,
      })
      render(
        <MemoryPage
          memory={projectMemory({ suggestions: [suggested] })}
          onReject={none}
          onRestore={none}
          onConfirm={none}
          onCorrect={none}
          onWrite={none}
          onSaveRules={none}
          onSaveProjectNotes={none}
          onSavePreferences={none}
          onAddPreference={none}
          onReload={none}
          onOlder={none}
          onSearch={vi.fn()}
        />,
      )
      fireEvent.click(screen.getByRole('tab', { name: /^Your rules/ }))
    },
    [/Every project: told to every agent in every project as your instruction\./],
  ],
  [
    'The secret card',
    async () => {
      render(<SecretWanted call={toolCall('s', 'r', 'ask_secret', 'pending', '{"name":"API_KEY"}')} who="Lead" />)
    },
    [/a command can still print it encoded, send it, or write it to a file/],
  ],
  [
    'To-do',
    async () => {
      const none = vi.fn(async () => {})
      render(
        <BacklogPage
          backlog={[]}
          error={null}
          providers={[]}
          onAdd={none}
          onChange={none}
          onDelete={none}
          onDecide={none}
          onOpen={vi.fn()}
        />,
      )
    },
    [/Nothing on this list starts by itself: tell the Orchestrator in a chat which tasks to work on\./],
  ],
  [
    'Today',
    async () => {
      const day = {
        turns: 1,
        agents: ['Lead'],
        changed_files: [],
        waiting: 0,
        failed: 0,
        input_tokens: null,
        output_tokens: null,
        tokens_at_least: false,
        cost: null,
        conversations: [
          { conversation_id: 'c1', title: 'Docs', turns: 1, changed_files: 0, failed: 0, files: [], failed_runs: [] },
        ],
      }
      render(<TodayView currentId="c1" onLoad={vi.fn(async () => day)} onWords={vi.fn()} />)
      await screen.findByRole('button', { name: 'Say it in words' })
    },
    [/One paid request; a model sums up the day\./],
  ],
  [
    'Models, Limits',
    async () => {
      render(
        <>
          <LimitsTab provider={{ ...local, base_url: 'https://api.example.com/v1' }} onSave={vi.fn()} />
          <LimitsTab provider={{ ...local, id: 'cc', kind: 'claude_cli', base_url: null }} onSave={vi.fn()} />
        </>,
      )
    },
    [
      /Its runs then show no cost on Usage and count nothing in KOLONİ’s monthly budget\./,
      /Past it, a new message whose Orchestrator runs here asks you first, a model picked by tier is the next one of its tier, and no sub-agent is opened here./,
      /A role that always runs on one tier, or on one model, is never stepped down: your own rule wins\./,
    ],
  ],
  [
    'The approval cards',
    async () => {
      // (Sample A folds what only explains a button under Details: never how far a yes reaches, nor what is deleted.)
      const file = {
        path: 'a.txt',
        kind: 'new',
        state: 'ready',
        whole: false,
        diff: '',
        additions: 1,
        deletions: 0,
        note: null,
      } as const
      const kept: Merge = {
        id: 'g',
        run_id: 'r',
        agent_id: 'c',
        status: 'kept',
        files: [file],
        kept_in: 'C:/copies/c',
        check: null,
        commit: null,
        created_at: 't',
        decided_at: null,
      }
      render(
        <>
          <MergeCard merge={kept} name="Coder" onDecide={vi.fn()} />
          <MergeCard merge={{ ...kept, id: 'h', status: 'pending', kept_in: null }} name="Tester" onDecide={vi.fn()} />
        </>,
      )
      // And nothing folded on these cards says what reaches further, is deleted, runs, is sent or spent.
      for (const fold of Array.from(document.querySelectorAll('.card-more-body')))
        expect(fold.textContent).not.toMatch(
          /every chat|from now on|asks again|delete|discard|runs?|sen[dt]s?|spen[dt]|pay|always/i,
        )
    },
    [
      /Discard deletes that folder\./,
      /Tester made these in a working copy of its own\. Until you decide it holds these files/,
    ],
  ],
]

test.each(elsewhere)(
  '%s: its warnings are in sight, never behind ⓘ or in a closed fold',
  async (_page, show, warnings) => {
    await show()
    for (const warning of warnings) {
      const shown = screen.getByText(warning)
      expect(shown.closest('.hint')).toBeNull()
      expect(shown.closest('details:not([open])')).toBeNull()
    }
    cleanup()
  },
)
