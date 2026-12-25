import { expect, test } from 'vitest'
import type { McpRead, McpServer } from '../api/types'
import { builtinRuns, mergedRead, takenBack } from './cells'

const server = (over: Partial<McpServer> = {}): McpServer => ({
  id: 's1',
  name: 'rea',
  command: ['rea'],
  env_names: [],
  tools: [],
  read_at: '2026-11-26T10:00:00Z',
  read_error: null,
  trusted: true,
  enabled: true,
  ...over,
})

test('a reading that took a server’s trust back is said until it is trusted or changed again', () => {
  const read = (over: Partial<McpRead> = {}): McpRead => ({ server: server(), new: [], changed: [], gone: [], ...over })
  expect(takenBack(server({ trusted: false }), read({ changed: ['scan'] }))).toBe(true)
  // trusted again since, or never read here: not taken back - an untrusted server alone is only watched
  expect(takenBack(server(), read({ changed: ['scan'] }))).toBe(false)
  expect(takenBack(server({ trusted: false }), undefined)).toBe(false)
  // another command or other variables since: watched for themselves, not for what that reading found
  expect(takenBack(server({ trusted: false, command: ['other'] }), read({ changed: ['scan'] }))).toBe(false)
  expect(takenBack(server({ trusted: false, env_names: ['TOKEN'] }), read({ changed: ['scan'] }))).toBe(false)
  // a later reading merged in list by list, nothing named twice; a clean one keeps what was found
  const merged = mergedRead(read({ new: ['a'], changed: ['b'] }), read({ new: ['a', 'c'], gone: ['d'] }))
  expect([merged.new, merged.changed, merged.gone]).toEqual([['a', 'c'], ['b'], ['d']])
  expect(mergedRead(merged, read()).new).toEqual(['a', 'c'])
  expect(mergedRead(undefined, read({ new: ['z'] })).new).toEqual(['z'])
})

test('one of KOLONİ’s own tools: off where switched off, else as its role tile says', () => {
  expect(builtinRuns(true)[0]).toBe('free')
  expect(builtinRuns(false)[0]).toBe('off')
})
