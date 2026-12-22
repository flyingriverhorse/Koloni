import { expect, test } from 'vitest'
import { isExperimental } from './experimental'

test('agy (0.1.8) and Copilot run Native (0.1.10) are experimental; nothing else is', () => {
  expect(isExperimental('agy_cli')).toBe(true)
  expect(isExperimental('copilot_cli', 'native')).toBe(true)
  expect(isExperimental('copilot_cli', 'session')).toBe(false)
  expect(isExperimental('codex_cli')).toBe(false)
  expect(isExperimental('codex_cli', 'native')).toBe(false)
  expect(isExperimental('claude_cli', 'step')).toBe(false)
  expect(isExperimental('claude_cli', 'native')).toBe(false)
})
