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
  ['Verdict: MERGE\n\nFinal verdict: HOLD', null],
  ['Verdict: MERGE\n\nMy verdict: HOLD - the SQL injection', null],
  ['Verdict: MERGE\n\n## Verdict\nHOLD', null],
  ['Verdict: MERGE\n\nVerdict (after running tests): HOLD', null],
  ['Verdict: MERGE\n\nVerdict = HOLD', null],
  ['Verdict: MERGE\n\nUpdated verdict: HOLD, the test fails', null],
  ['Verdict: MERGE\n\nVerdict\uff1aHOLD', null],
  ['Verdict: MERGE\n\n\u0130 verdict: HOLD', null],
  ['Verdict: MERGE\n\nThe verdict: HOLD', null],
  ['Verdict: MERGE\n\nReview verdict: HOLD', null],
  ['Previous verdict: HOLD. Now it is fixed.\nVerdict: MERGE', null],
  ['\ufeffVerdict: MERGE', 'MERGE'],
  ['Verdict: MERGE\rVerdict: HOLD', 'HOLD'],
  ['Verdict: MERGE\u0085Verdict: hold', 'HOLD'],
  ['Verdict: MERGE\u000bVerdict: HOLD', 'HOLD'],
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
