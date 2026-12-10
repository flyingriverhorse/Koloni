import { expect, test } from 'vitest'
import { shortName } from './modelName'

test('a name of 40 characters or fewer is shown whole', () => {
  expect(shortName('gpt-6.2-astra')).toBe('gpt-6.2-astra')
  expect(shortName('x'.repeat(40))).toBe('x'.repeat(40))
})

test('a longer one keeps its start and its end, 40 characters in all: two that share their start still differ', () => {
  const one = shortName('claude-sonnet-5-20261101-preview-long-context')
  const two = shortName('claude-sonnet-5-20261101-preview-long-output')
  expect(one).toBe('claude-sonnet-5-2026…review-long-context')
  expect(one).toHaveLength(40)
  expect(two).toHaveLength(40)
  expect(one).not.toBe(two)
})
