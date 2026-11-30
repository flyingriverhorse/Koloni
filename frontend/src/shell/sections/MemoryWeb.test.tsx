import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test } from 'vitest'
import type { Project } from '../../api/types'
import { useApp } from '../../state/store'
import { useMemoryLinks } from './MemoryWeb'

const project = { id: 'p', name: 'demo', root_path: 'C:/demo', memory_links: [] } as unknown as Project
const LONG = 'C:\\Users\\Murat\\Desktop\\work\\clients\\a-rather-long-client-name\\2026\\projects\\Skyulf'

function Links({ of }: { of: Project }) {
  return <>{useMemoryLinks(of).view}</>
}

const others = (n: number) =>
  Array.from({ length: n }, (_, i) => ({
    ...project,
    id: `o${i}`,
    name: `Project ${String.fromCharCode(74 - i)}`,
    root_path: i === 1 ? LONG : `C:/p${i}`,
  }))

afterEach(() => useApp.setState({ projects: [] }))

test('each other project is one row: its name is the tick’s label, its whole folder in the title', async () => {
  useApp.setState({ projects: [project, ...others(3)] })
  render(<Links of={project} />)
  const row = screen.getByLabelText('Also look in the memory of Project I').closest('label')!
  expect(within(row).getByTitle(LONG)).toHaveTextContent(LONG)
  expect(within(row).getByTitle(LONG).lastElementChild).toHaveTextContent(/^Skyulf$/)
  await userEvent.click(within(row).getByText('Project I'))
  expect(screen.getByLabelText('Also look in the memory of Project I')).toBeChecked()
  // A few: no box of their own, no count.
  expect(screen.queryByText(/chosen$/)).toBeNull()
})

test('the ones it looks in now first, then by name; past 8, a box of its own and how many are chosen', async () => {
  useApp.setState({ projects: [project, ...others(10)] })
  render(<Links of={{ ...project, memory_links: ['o5'] }} />)
  const names = () => screen.getAllByRole('checkbox').map(box => box.getAttribute('aria-label')!.slice(27))
  expect(names()).toEqual([
    'Project E',
    'Project A',
    'Project B',
    'Project C',
    'Project D',
    'Project F',
    'Project G',
    'Project H',
    'Project I',
    'Project J',
  ])
  expect(screen.getByText('1 of 10 chosen')).toBeInTheDocument()
  expect(screen.getAllByRole('checkbox')[0].closest('.memory-links')).toHaveClass('memory-links-many')
  // Ticked, a row stays where it is.
  await userEvent.click(screen.getByLabelText('Also look in the memory of Project J'))
  expect(names().at(-1)).toBe('Project J')
  expect(screen.getByText('2 of 10 chosen')).toBeInTheDocument()
})
