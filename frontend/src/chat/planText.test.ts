import { expect, test } from 'vitest'
import { planParts, planSteps } from './planText'

test('a block fenced with four backticks holds shorter fences: nothing in it is a step or the details line', () => {
  const block = '````md\n```\n1. not a step\n```\n## Details\n````'
  const text = `${block}\n1. Read it\n2. Write it`
  expect(planSteps(text)?.map(step => step.title)).toEqual(['Read it', 'Write it'])
  expect(planParts(`${text}\n\n## Details\nthe files`)).toEqual({ plain: text, details: 'the files' })
  expect(planParts(text).details).toBeNull()
})
