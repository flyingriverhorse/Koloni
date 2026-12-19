import { expect, test } from 'vitest'
import { titleOf } from './agentStatus'

test('K-isimler: the Lead reads as the Orchestrator; names stay as records have them - an old chat’s team lead too', () => {
  expect(titleOf('Lead')).toBe('Orchestrator')
  expect(titleOf('Frontend lead')).toBe('Frontend lead')
  expect(titleOf('Coder 2')).toBe('Coder 2')
})
