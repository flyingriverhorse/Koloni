// learn-source.spec.ts: the scripted model's guide to docs-ogren is written once the spec lets it (a file, outside the
// project), so that its line at work can be looked at for as long as that takes.
import { existsSync, mkdirSync, rmSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { OUTSIDE_DIR } from './paths.mjs'

const GATE = path.join(OUTSIDE_DIR, 'learn-gate')

export const letLearn = () => {
  mkdirSync(OUTSIDE_DIR, { recursive: true })
  writeFileSync(GATE, '')
}
export const holdLearning = () => rmSync(GATE, { force: true })

export const learnHolds = messages =>
  String(messages[0].content).startsWith('You are asked one thing: to write a short guide') &&
  /docs-ogren/.test(String(messages[1].content)) &&
  !existsSync(GATE)
