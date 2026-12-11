import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { api } from '../api/client'
import type { Project } from '../api/types'
import { useApp } from '../state/store'
import { GitStartSaid } from './GitStartSaid'

afterEach(() => vi.restoreAllMocks())

const opened = (git_start: string | null, id = 'p') =>
  ({ id, name: 'demo', root_path: 'C:/demo', git_start }) as Project

test('a folder opened as a project: what KOLONİ said of its git shows where the user is, until closed', async () => {
  const said = 'KOLONİ made this folder a git repository and committed 2 files as its first commit (abc1234).'
  vi.spyOn(api, 'post').mockResolvedValue(opened(said) as never)
  render(<GitStartSaid />)
  expect(screen.queryByRole('status', { name: 'The folder’s git' })).toBeNull()

  await useApp.getState().openFolder('C:/demo')

  expect(await screen.findByRole('status', { name: 'The folder’s git' })).toHaveTextContent(said)
  await userEvent.click(screen.getByRole('button', { name: 'Close what KOLONİ said of the folder’s git' }))
  expect(screen.queryByRole('status', { name: 'The folder’s git' })).toBeNull()
})

test('why no first commit was made is said the same way; a folder opened before, or a repository already, says nothing', async () => {
  const why = 'KOLONİ made no first commit in this folder: git was not found on this machine.'
  vi.spyOn(api, 'post').mockResolvedValueOnce(opened(why, 'q') as never)
  render(<GitStartSaid />)
  await useApp.getState().openFolder('C:/other')
  expect(await screen.findByRole('status', { name: 'The folder’s git' })).toHaveTextContent(why)

  useApp.setState({ gitSaid: null })
  vi.spyOn(api, 'post').mockResolvedValueOnce(opened(why, 'q') as never) // (already a project: answered with it)
  await useApp.getState().openFolder('C:/other')
  vi.spyOn(api, 'post').mockResolvedValueOnce(opened(null, 'r') as never)
  await useApp.getState().openFolder('C:/repo')
  expect(screen.queryByRole('status', { name: 'The folder’s git' })).toBeNull()
})
