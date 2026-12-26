import { expect, test } from 'vitest'
import type { ConvState } from '../state/applyEvent'
import { stepsOf } from './AgentSteps'

const REPORT = '## Done\nIt prints hi.\n\nNothing is open.'

function shown(words: string[], report: string) {
  const messages = words.map((content, n) => ({
    id: `m${n}`,
    content,
    role: 'assistant',
    agent_id: 'coder',
    discussion_id: null,
  }))
  const { steps, said } = stepsOf({ messages, toolCalls: [] } as unknown as ConvState, 'coder', report)
  return steps.map(([message]) => said(message))
}

test('a report put together of two messages is not said again in the steps', () => {
  const after = 'I changed no files.'
  expect(shown(['I look.', REPORT, after], `${REPORT}\n\n${after}`)).toEqual(['I look.'])
})

test('words that are only a part of a block of the report stay', () => {
  expect(shown(['It prints hi.', REPORT], REPORT)).toEqual(['It prints hi.'])
})
