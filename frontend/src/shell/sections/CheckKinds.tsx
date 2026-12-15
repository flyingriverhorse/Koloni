import { useState } from 'react'
import type { AppSettings } from '../../api/types'
import { GUIDE } from '../guide'
import { Row } from './part'

/** S5a: the kinds of work run_checks checks where they changed, as Settings names them; S5b's Pages ("ui"); 0.1.7's Config, Scripts and Code style and types (0.1.14: Slides, Diagrams and Data gone - such files are said not checked, with the documents). */
export const CHECK_KINDS: [kind: string, label: string][] = [
  ['docs', 'Documents'],
  ['ui', 'Pages'],
  ['config', 'Config'],
  ['scripts', 'Scripts'],
  ['style', 'Code style and types'],
]
/** 0.1.10 (checked/proof.py OFF_UNLESS_TICKED): off unless ticked - a project that never changed it has it off (0.1.14: A test for the change, the other, gone). */
const OFF_UNLESS_TICKED = ['ui']
/** None switched. */
const NONE: Record<string, boolean> = {}
/** What they check, in sight under the boxes. */
export const CHECK_KINDS_NOTE =
  'When the Orchestrator calls run_checks, KOLONİ checks such files that changed without a model: links and headings (a Word file, a deck, a diagram or a data file is said not checked), JSON, YAML and TOML files that parse (a package.json, pyproject.toml, GitHub workflow or Compose file in its expected shape), shell and PowerShell scripts that parse (read by their own shell, never run), the project’s own ruff, eslint, tsc and mypy where it has them (each asks before it runs unasked, a yes for that line); ticked, a changed page (or the running preview, for a component) in its own browser at 375, 768 and 1280 px for console errors and sideways scrolling. A sure problem is said in run_checks’ answer, for the Orchestrator to fix. Pages is off unless ticked.'

/** Each box as a set of kinds has it: on unless switched off (a kind left out is on), but Pages, off unless ticked. */
const on = (kind: string, from: Record<string, boolean>) => from[kind] ?? !OFF_UNLESS_TICKED.includes(kind)

/**
 * Settings › How agents work › More (When the work is done › More before 0.2.0): Check by kind of work. Each box follows what is saved until it is ticked
 * here, box by box (`part.useField` follows a field whole: a box changed elsewhere would be sent back old while
 * another is not saved); a box ticked back as it is saved follows again. What its Save sends: the boxes ticked here.
 */
export function useCheckKinds(settings: AppSettings) {
  const saved: Record<string, boolean> = settings.check_kinds ?? NONE
  const [typed, setTyped] = useState({ base: saved, boxes: NONE })
  let boxes = typed.boxes
  if (typed.base !== saved) {
    // (Saved elsewhere, or by this Save: a box typed as it now is saved follows it again.)
    boxes = Object.fromEntries(Object.entries(boxes).filter(([kind, value]) => value !== on(kind, saved)))
    setTyped({ base: saved, boxes })
  }
  const tick = (kind: string, value: boolean) => {
    const rest = Object.fromEntries(Object.entries(boxes).filter(([one]) => one !== kind))
    setTyped({ base: saved, boxes: value === on(kind, saved) ? rest : { ...rest, [kind]: value } })
  }
  const changed = Object.keys(boxes).length > 0
  const patch = changed ? { check_kinds: boxes } : {}
  // (Yours: a box saved other than a new KOLONİ has it.)
  const set = CHECK_KINDS.some(([kind]) => on(kind, saved) !== on(kind, {}))
  const view = (
    <Row
      label="Check by kind of work"
      doc={GUIDE.checked}
      from={changed ? 'dirty' : set ? 'here' : 'usual'}
      warn={
        <span id="check-kinds-note" className="choice-note">
          {CHECK_KINDS_NOTE}
        </span>
      }
    >
      {/* (As the branch's way below: the boxes side by side, each label whole, wrapping where they do not fit.) */}
      <fieldset className="choice" aria-label="Check by kind of work" aria-describedby="check-kinds-note">
        {CHECK_KINDS.map(([kind, label]) => (
          <label key={kind}>
            <input
              type="checkbox"
              checked={boxes[kind] ?? on(kind, saved)}
              onChange={e => tick(kind, e.target.checked)}
            />{' '}
            <span>{label}</span>
          </label>
        ))}
      </fieldset>
    </Row>
  )
  return { patch, view, set }
}
