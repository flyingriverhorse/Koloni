import { readFileSync } from 'node:fs'
import { expect, test } from 'vitest'
import { planParts, planSteps, readingPlan } from './planText'

test('the wide plan omits only unchecked steps, keeping examples, additions and details', () => {
  const example = '```\n1. Read it\n```'
  const text = `${example}\n1. Read it\n2. Write it\n\n## Details\n1. Read it`
  expect(readingPlan(text, ['1. Read it'], ['Check it'])).toBe(
    `${example}\n2. Write it\n\nThe user added, in their own words:\n- Check it\n\n## Details\n\n1. Read it`,
  )
})

test('unchecking a step removes its paragraphs and code up to the next step or heading', () => {
  const first = '### Step 1: Delete the table'
  const second = '### Step 2: Check the result'
  const text = `${first}\n\nDrop it.\n\n~~~\n## Example\n~~~\n${second}\nLook here.\n## Notes\nKeep this.`
  expect(readingPlan(text, [first], [])).toBe(`${second}\nLook here.\n## Notes\nKeep this.`)
  expect(readingPlan(text, [second], [])).toBe(text.replace(`${second}\nLook here.\n`, ''))
})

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
) as { cases: { note: string; text: string; lines: string[] | null; words: string[] }[] }

test.each(cases)('the boxes of a plan are its steps: $note', ({ text, lines, words }) => {
  const steps = planSteps(planParts(text).plain)
  expect(steps?.map(step => step.line) ?? null).toEqual(lines)
  expect(steps?.map(step => step.words) ?? []).toEqual(words)
})
