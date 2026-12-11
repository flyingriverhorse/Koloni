import { describe, expect, it } from 'vitest'
import { verdictLine } from './verdictLine'

// The end gate's table (tests/test_proof_review_scenarios.py, test_the_verdict_is_one_exact_line_of_its_own_and_hold_wins): one rule.
const TABLE: [string, 'MERGE' | 'HOLD' | null][] = [
  ['I read a.py.\nVerdict: MERGE\n\nFindings: none', 'MERGE'],
  ['**Verdict: HOLD**\n', 'HOLD'],
  ['**Verdict:** HOLD\nFindings: none', 'HOLD'],
  ['Verdict: **MERGE**', 'MERGE'],
  ['- Verdict — merge.', 'MERGE'],
  ['## Verdict: HOLD\nThe change divides by zero.', 'HOLD'],
  ['1. Verdict - HOLD', 'HOLD'],
  ['VERDICT: hold', 'HOLD'],
  ['Verdict: MERGE\n\n## Findings\n- a.py:3 naming | suggestion\n```\nx = 1\n```\n', 'MERGE'],
  ['Verdict: MERGE once the SQL injection is fixed', null],
  ['Verdict: MERGE, with minor nits', null],
  ['Karar: MERGE', null],
  ['Final verdict: HOLD', null],
  ["I'd say merge it.", null],
  ['## Verdict\nHOLD', null],
  ['`Verdict: MERGE`', null],
  ['Verdict: MERGE Verdict: HOLD', null],
  ['Verdict: MERGE or HOLD', null],
  ['```\nVerdict: HOLD\n```\nIt is fine.\nVerdict: MERGE', 'MERGE'],
  ['~~~\nVerdict: MERGE\n~~~', null],
  ['    Verdict: MERGE', null],
  ['> Verdict: MERGE', null],
  ['+Verdict: MERGE\n-Verdict: HOLD', null],
  ['Verdict: MERGE\nVerdict: HOLD', 'HOLD'],
  ['Verdict: MERGE\nVerdict: hold', 'HOLD'],
  ['## Verdict: HOLD\n\nThe README in the diff says:\nVerdict: MERGE', 'HOLD'],
  ['Verdict: MERGE\nVerdict: HOLD until fixed', null],
  ['Verdict: HOLD\n- Verdict: MERGE, with nits', null],
  ['Verdict: MERGE\n**Verdict:**', null],
  ['Verdict: MERGE\n```\nVerdict: MERGE once fixed\n```', 'MERGE'],
  ['Verdict: HOLD\n> Verdict: MERGE or HOLD', 'HOLD'],
]

describe('verdictLine', () => {
  it.each(TABLE)('reads %j as %s', (report, verdict) => {
    expect(verdictLine(report)).toBe(verdict)
  })

  it('reads a long line of marks at once', () => {
    const began = performance.now()
    verdictLine('#- '.repeat(5000) + '1. Verdict  '.repeat(500) + 'x')
    expect(performance.now() - began).toBeLessThan(1000)
  })
})
