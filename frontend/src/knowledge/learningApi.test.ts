import { afterEach, expect, test, vi } from 'vitest'
import { api } from '../api/client'
import type { KnowledgeItem } from '../api/types'
import { useApp } from '../state/store'
import { readLearning, stopLearning } from './learningApi'

const item = (id: string, learning: boolean, guide = '') => ({ id, state: { learning, guide } }) as KnowledgeItem

afterEach(() => vi.restoreAllMocks())

test('what is learned is read again by itself, every source once it has ended or could not be read', async () => {
  useApp.setState({ projectId: 'p', knowledge: [item('a', true), item('b', false)] })
  const all = [item('a', false, 'new'), item('b', false)]
  const get = vi.spyOn(api, 'get').mockResolvedValue(item('a', true, 'more'))
  await readLearning(['a'])
  expect(get.mock.calls).toEqual([['/knowledge/a?project_id=p']])
  expect(useApp.getState().knowledge).toEqual([item('a', true, 'more'), item('b', false)])
  // Ended: the others may have changed with it.
  get.mockResolvedValueOnce(all[0]).mockResolvedValueOnce(all)
  await readLearning(['a'])
  expect(get).toHaveBeenLastCalledWith('/projects/p/knowledge')
  expect(useApp.getState().knowledge).toEqual(all)
  // None named: every one.
  get.mockResolvedValueOnce([item('b', true)])
  await readLearning([])
  expect(useApp.getState().knowledge).toEqual([item('b', true)])
  // Removed meanwhile, or no answer.
  get.mockRejectedValueOnce(new Error('gone')).mockResolvedValueOnce([])
  await readLearning(['a'])
  expect(useApp.getState().knowledge).toEqual([])
})

test('Stop asks for that source, and then how all of them stand', async () => {
  useApp.setState({ projectId: 'p', knowledge: [item('a', true)] })
  const post = vi.spyOn(api, 'post').mockResolvedValue(undefined)
  vi.spyOn(api, 'get').mockResolvedValue([item('a', false)])
  expect(await stopLearning('a')).toBe(true)
  expect(post).toHaveBeenCalledWith('/knowledge/a/stop?project_id=p')
  expect(useApp.getState().knowledge).toEqual([item('a', false)])
})

test('Stop pressed as it ended is no fault; a refusal of one that goes on is', async () => {
  useApp.setState({ projectId: 'p', knowledge: [item('a', true)] })
  vi.spyOn(api, 'post').mockRejectedValue(new Error('409'))
  const get = vi.spyOn(api, 'get').mockResolvedValue([item('a', false)])
  expect(await stopLearning('a')).toBe(false)
  get.mockResolvedValue([item('a', true)])
  await expect(stopLearning('a')).rejects.toThrow('409')
})
