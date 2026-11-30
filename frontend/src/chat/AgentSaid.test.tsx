import { render, screen, within } from '@testing-library/react'
import { expect, test } from 'vitest'
import type { Message } from '../api/types'
import { agent, assistantMessage } from '../test-fixtures'
import { AgentSaid } from './AgentSaid'

const coder = agent('r', 'completed', { id: 'kid', parent_agent_id: 'r', role_name: 'Coder', depth: 1 })
const report = (did: string): Message => ({
  ...assistantMessage('n', 'r', `Coder finished.\n\n## Done\nWrote the guides.\n\n${did}`),
  role: 'agent',
  agent_id: 'r',
  from_agent_id: 'kid',
})
const SAW =
  'What it did, from KOLONİ\'s record: read 4 files, wrote 5 ("docs/user_guide/hyperparameter_tuning.md", "docs/guides/sklearn_migration.md", "changelog/0.9.x.md", +2 more), ran 1 command, last test run passed ("C:\\\\Users\\\\Murat\\\\Desktop\\\\Skyulf\\\\.venv\\\\Scripts\\\\python.exe -m p…", exit 0: checked already - no need to run it again), 0 web.'

test('KOLONİ’s record under a folded report is a list: its counts, the files it wrote and its test command, unquoted', () => {
  render(<AgentSaid message={report(SAW)} from="Coder" agent={coder} />)
  const did = screen.getByRole('list', { name: 'What it did · from KOLONİ’s record' })
  const items = within(did).getAllByRole('listitem')
  expect(items.slice(0, 5).map(li => li.textContent)).toEqual([
    'read 4 files',
    'wrote 5',
    'ran 1 command',
    '✓ tests passed',
    '0 web',
  ])
  expect(within(did).getByText('tests passed', { exact: false })).toHaveClass('did-ok')
  expect(within(did).getByTitle('docs/guides/sklearn_migration.md')).toHaveClass('mono')
  expect(within(did).getByText('+2 more')).toBeInTheDocument()
  expect(within(did).getByText('C:\\Users\\Murat\\Desktop\\Skyulf\\.venv\\Scripts\\python.exe -m p…')).toHaveClass(
    'did-command',
  )
  expect(
    within(did).getByText('exit 0: checked already - no need to run it again').closest('.did-detail'),
  ).not.toBeNull()
  expect(did).not.toHaveTextContent('"')
  // In sight while the report is folded; the report's words are not.
  expect(screen.getByRole('button', { name: /^Coder · done/ })).toHaveAttribute('aria-expanded', 'false')
  expect(screen.queryByText('Wrote the guides.')).toBeNull()
})

test('a failed run and failed commands in the danger colour, the agents it opened in its label', () => {
  render(
    <AgentSaid
      message={report(
        "What it did (with the 2 agents it opened), from KOLONİ's record: read 1 file, wrote 0, ran 3 commands (1 failed), last test run failed (exit 1), 0 web.",
      )}
      from="Coder"
      agent={coder}
    />,
  )
  const did = screen.getByRole('list', { name: 'What it did, with the 2 agents it opened · from KOLONİ’s record' })
  expect(within(did).getByText('tests failed · exit 1', { exact: false })).toHaveClass('did-bad')
  expect(within(did).getByText(', 1 failed')).toHaveClass('did-bad')
})

test('a line in another wording stands as it is, whole', () => {
  const line = "What it did, from KOLONİ's record: read 2 files, ran 1 command, last the one that ran the suite."
  render(<AgentSaid message={report(line)} from="Coder" agent={coder} />)
  expect(screen.getByText(line)).toHaveClass('muted')
  expect(screen.queryByRole('list')).toBeNull()
})
