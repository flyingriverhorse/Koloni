import { expect, test } from 'vitest'
import { isExperimental } from './experimental'

test('agy is experimental; nothing else is', () => {
  expect(isExperimental('agy_cli')).toBe(true)
  for (const kind of ['copilot_cli', 'codex_cli', 'claude_cli'] as const) expect(isExperimental(kind)).toBe(false)
})
