import { readFileSync } from 'node:fs'
import { expect, test } from 'vitest'
import { planParts, planSteps } from './planText'

test('a block fenced with four backticks holds shorter fences: nothing in it is a step or the details line', () => {
  const block = '````md\n```\n1. not a step\n```\n## Details\n````'
  const text = `${block}\n1. Read it\n2. Write it`
  expect(planSteps(text)?.map(step => step.title)).toEqual(['Read it', 'Write it'])
  expect(planParts(`${text}\n\n## Details\nthe files`)).toEqual({ plain: text, details: 'the files' })
  expect(planParts(text).details).toBeNull()
})

// The page's half of one fixture the server's reading is held to too (tests/test_plan_list.py): it lists what these boxes say.
const { cases } = JSON.parse(
  readFileSync('../tests/data/plan_steps.json', 'utf-8'), // (run from frontend/)
) as { cases: { note: string; text: string; lines: string[] | null }[] }

test.each(cases)('the boxes of a plan are its steps: $note', ({ text, lines }) => {
  expect(planSteps(planParts(text).plain)?.map(step => step.line) ?? null).toEqual(lines)
})
