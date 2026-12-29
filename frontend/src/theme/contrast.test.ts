// @vitest-environment node
/// <reference types="node" />
import { readFileSync } from 'node:fs'
import { expect, test } from 'vitest'

const css = readFileSync(new URL('./tokens.css', import.meta.url), 'utf8')
const base = readFileSync(new URL('./base.css', import.meta.url), 'utf8')
const tools = readFileSync(new URL('./tools.css', import.meta.url), 'utf8')
const usage = readFileSync(new URL('./usage.css', import.meta.url), 'utf8')
const agents = readFileSync(new URL('./agents.css', import.meta.url), 'utf8')
// The Agents page's own grounds: its rooms, the wood of a category's bar, a cell.
const rooms = (selector: string) =>
  colours(agents.slice(agents.indexOf(selector), agents.indexOf('}', agents.indexOf(selector))))
// Every text colour of the theme, on every ground it is drawn on, by the WCAG 2 ratio: 4.5 or more.
const block = (selector: string) => css.slice(css.indexOf(selector), css.indexOf('}', css.indexOf(selector)))
const colours = (text: string) =>
  Object.fromEntries([...text.matchAll(/(--[\w-]+):\s*(#[0-9a-f]{6})\b/gi)].map(m => [m[1], m[2]]))
const rgb = (hex: string) => [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16))
const hex = (c: number[]) => '#' + c.map(v => Math.round(v).toString(16).padStart(2, '0')).join('')
// The see-through grounds, as colour and alpha: --hover is an rgba(), --accent-soft a colour mixed with transparent.
const layers = (text: string) => {
  const hover = text.match(/--hover:\s*rgba\((\d+),\s*(\d+),\s*(\d+),\s*([\d.]+)\)/)
  const soft = text.match(/--accent-soft:\s*color-mix\(in srgb,\s*(#[0-9a-f]{6})\s+(\d+)%,\s*transparent\)/i)
  return {
    hover: hover && { rgb: hover.slice(1, 4).map(Number), alpha: Number(hover[4]) },
    soft: soft && { rgb: rgb(soft[1]), alpha: Number(soft[2]) / 100 },
  }
}
// How the browser draws a colour at `alpha` over an opaque ground.
const over = (top: number[], alpha: number, ground: string) =>
  hex(top.map((v, i) => v * alpha + rgb(ground)[i] * (1 - alpha)))
const luminance = (hex: string) => {
  const [r, g, b] = rgb(hex)
    .map(c => c / 255)
    .map(c => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4))
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}
const ratio = (a: string, b: string) => {
  const [x, y] = [luminance(a), luminance(b)].sort((p, q) => q - p)
  return (x + 0.05) / (y + 0.05)
}
// Each tag's ground and text, from base.css: an opaque mix, so the row under it does not matter.
const tags = [
  ...base.matchAll(
    /\.(tag(?:-\w+)?) \{[^}]*?background: color-mix\(in srgb, var\((--[\w-]+)\) (\d+)%, var\((--[\w-]+)\)\);\s*color: var\((--[\w-]+)\)/g,
  ),
].map(m => ({ name: m[1], tint: m[2], pct: Number(m[3]) / 100, ground: m[4], fg: m[5] }))

const texts = ['--text', '--text-soft', '--muted', '--faint', '--accent', '--ok', '--warn', '--del']
const flats = ['--bg', '--surface', '--panel']
const light = colours(block(':root'))
const darkOwn = colours(block('.dark'))
const dark = { ...light, ...darkOwn }

test('the dark theme sets each colour itself, and every tag has an opaque ground', () => {
  for (const token of [...texts, ...flats, '--accent-fg', '--accent-fill', '--border-strong'])
    expect(darkOwn[token], `${token} in .dark`).toMatch(/^#[0-9a-f]{6}$/i)
  for (const own of [layers(block(':root')), layers(block('.dark'))]) {
    expect(own.hover, '--hover').not.toBeNull()
    expect(own.soft, '--accent-soft').not.toBeNull()
  }
  expect(tags.map(t => t.name).sort()).toEqual(['tag', 'tag-accent', 'tag-del', 'tag-ok', 'tag-warn'])
})

for (const [name, theme, layer] of [
  ['light', light, layers(block(':root'))],
  ['dark', dark, layers(block('.dark'))],
] as const) {
  test(`every text colour reads on every ground in the ${name} theme`, () => {
    for (const fg of texts)
      for (const bg of flats) expect(ratio(theme[fg], theme[bg]), `${fg} on ${bg}`).toBeGreaterThanOrEqual(4.5)
    expect(ratio(theme['--accent-fg'], theme['--accent-fill']), '--accent-fg on --accent-fill').toBeGreaterThanOrEqual(
      4.5,
    )
  })

  test(`the words on the meadow's ground and on the shelf read in the ${name} theme`, () => {
    for (const fg of ['--text', '--text-soft', '--warn'])
      expect(ratio(theme[fg], theme['--meadow-ground']), fg).toBeGreaterThanOrEqual(4.5)
    expect(ratio(theme['--shelf-text'], theme['--shelf-edge']), 'the shelf').toBeGreaterThanOrEqual(4.5)
    expect(ratio(theme['--jar-ink'], theme['--jar-paper']), 'a jar').toBeGreaterThanOrEqual(4.5)
  })

  test(`the words on a provider's bar, its shelf and its cells read in the ${name} theme`, () => {
    for (const plank of ['--plank', '--plank-lit'])
      expect(ratio(theme['--hive-ink'], theme[plank]), plank).toBeGreaterThanOrEqual(4.5)
    for (const ground of ['--shelf', '--shelf-far', '--comb-cell'])
      for (const fg of ['--text', '--muted', '--ok', '--warn', '--accent'])
        expect(ratio(theme[fg], theme[ground]), `${fg} on ${ground}`).toBeGreaterThanOrEqual(4.5)
  })

  test(`the words on the open scene of KOLONİ's tools and its list read in the ${name} theme`, () => {
    // Its ground is its own colour over the surface, as tools.css mixes it.
    const pct = tools.match(
      /\.scenes-over > \.open-panel \{\s*background: color-mix\(in srgb, var\(--lead\) (\d+)%, var\(--surface\)\)/,
    )
    for (const petal of ['parts', 'program', 'data', 'phone', 'docs', 'design']) {
      const ground = over(rgb(theme[`--petal-${petal}`]), Number(pct![1]) / 100, theme['--surface'])
      for (const fg of ['--text', '--text-soft', '--muted', '--accent', '--warn'])
        expect(ratio(theme[fg], ground), `${fg} on --petal-${petal}`).toBeGreaterThanOrEqual(4.5)
    }
  })

  test(`a role's tool groups read on every ground, and the ground on them, in the ${name} theme`, () => {
    // The group's heading is in its colour; its mark and a tile's check are the ground on it.
    for (const group of ['files', 'commands', 'web', 'browser', 'computer', 'team', 'to-do', 'memory'])
      for (const bg of flats)
        expect(ratio(theme[`--tool-${group}`], theme[bg]), `--tool-${group} on ${bg}`).toBeGreaterThanOrEqual(4.5)
  })

  test(`the words on the Agents page's cells, rooms and bars read in the ${name} theme`, () => {
    const own = { ...rooms(':root'), ...(name === 'dark' && rooms('.dark')) }
    for (const fg of ['--text', '--text-soft', '--muted', '--accent', '--warn'])
      expect(ratio(theme[fg], own['--ag-cell']), `${fg} in a cell`).toBeGreaterThanOrEqual(4.5)
    for (const bg of ['--ag-wood', '--ag-wood-lit'])
      expect(ratio(own['--ag-plank'], own[bg]), `the words on ${bg}`).toBeGreaterThanOrEqual(4.5)
    // A role with no icon shows its letter on its category's colour; one with an icon has that colour on the cell - the
    // pointer over it too -, on its room where it is off, and on the panel (a mark: 3 or more).
    const pct = agents.match(/background: color-mix\(in srgb, var\(--c\) (\d+)%, var\(--text\)\)/)
    const lit = agents.match(
      /\.ag-cell:hover \.ag-wall \{\s*fill: color-mix\(in srgb, var\(--ag-cell\) (\d+)%, var\(--accent-fill\)/,
    )
    const hovered = over(rgb(own['--ag-cell']), Number(lit![1]) / 100, theme['--accent-fill'])
    const marks = ['violet', 'amber', 'green', 'blue', 'rose', 'teal', 'brown', 'olive'].map(one => `--cat-${one}`)
    for (const c of [...marks, '--muted']) {
      const letter = over(rgb(theme[c]), Number(pct![1]) / 100, theme['--text'])
      expect(ratio(own['--ag-cell'], letter), `a letter on ${c}`).toBeGreaterThanOrEqual(4.5)
      for (const bg of [own['--ag-cell'], hovered, own['--ag-room'], own['--ag-room-lit'], theme['--surface']])
        expect(ratio(theme[c], bg), `an icon in ${c} on ${bg}`).toBeGreaterThanOrEqual(3)
    }
    // At work: the ink on each step of the honey, and the letter's honey on the ink.
    for (const honey of ['#ffc44d', '#f3a127', '#dd8212'])
      expect(ratio(theme['--honey-ink'], honey), `the ink on ${honey}`).toBeGreaterThanOrEqual(4.5)
    // (An empty frame says so on its room.)
    for (const fg of ['--text', '--muted'])
      for (const bg of ['--ag-room', '--ag-room-lit'])
        expect(ratio(theme[fg], own[bg]), `${fg} on ${bg}`).toBeGreaterThanOrEqual(4.5)
  })

  test(`every text reads on a hovered or chosen row, and in its tags, in the ${name} theme`, () => {
    for (const bg of flats) {
      const hovered = over(layer.hover!.rgb, layer.hover!.alpha, theme[bg])
      const chosen = over(layer.soft!.rgb, layer.soft!.alpha, theme[bg])
      for (const fg of texts)
        expect(ratio(theme[fg], hovered), `${fg} on a hovered row on ${bg}`).toBeGreaterThanOrEqual(4.5)
      for (const fg of texts)
        expect(ratio(theme[fg], chosen), `${fg} on a chosen row on ${bg}`).toBeGreaterThanOrEqual(4.5)
      // An answer's inline path and command, on inline code's own ground (--hover).
      for (const fg of ['--code-title', '--code-keyword'])
        expect(ratio(theme[fg], hovered), `${fg} in inline code on ${bg}`).toBeGreaterThanOrEqual(4.5)
    }
    for (const tag of tags) {
      const ground = over(rgb(theme[tag.tint]), tag.pct, theme[tag.ground])
      expect(ratio(theme[tag.fg], ground), `.${tag.name} (${tag.fg}), on any row`).toBeGreaterThanOrEqual(4.5)
    }
  })
}

// CIE 1976 distance in L*a*b* (D65): about 2 is the least an eye tells apart; 25 is clearly another colour.
const lab = (hex: string) => {
  const [r, g, b] = rgb(hex).map(c => (c / 255 <= 0.04045 ? c / 255 / 12.92 : ((c / 255 + 0.055) / 1.055) ** 2.4))
  const f = (t: number) => (t > 0.008856 ? Math.cbrt(t) : 7.787 * t + 16 / 116)
  const [x, y, z] = [
    (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047,
    0.2126 * r + 0.7152 * g + 0.0722 * b,
    (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883,
  ].map(f)
  return [116 * y - 16, 500 * (x - y), 200 * (y - z)]
}
const distance = (a: string, b: string) => Math.hypot(...lab(a).map((v, i) => v - lab(b)[i]))

test('the honey in a jar moves only where the system does not ask for less motion', () => {
  const [still, moves] = usage.split('@media (prefers-reduced-motion: no-preference) {')
  expect(moves).toMatch(/animation: jar-fill/)
  expect(still).not.toMatch(/animation|transition|\.jar-wave/)
})

test('muted text is a visible step from faint text in the dark theme (K-38f1)', () => {
  // (The light theme's two are as close; only the dark one was asked for.)
  expect(distance(dark['--muted'], dark['--faint']), '--muted from --faint').toBeGreaterThanOrEqual(5)
})

for (const [name, theme] of [
  ['light', light],
  ['dark', dark],
] as const) {
  test(`a warning is not read as the accent or as a failure, in the ${name} theme`, () => {
    // Honey says "at work, the main action, chosen"; a warning is another colour, and so is a failure.
    expect(distance(theme['--warn'], theme['--accent']), '--warn from --accent').toBeGreaterThanOrEqual(25)
    expect(distance(theme['--warn'], theme['--del']), '--warn from --del').toBeGreaterThanOrEqual(25)
  })

  test(`the strong border is seen against the grounds, in the ${name} theme`, () => {
    for (const bg of ['--bg', '--surface'])
      expect(ratio(theme['--border-strong'], theme[bg]), `--border-strong on ${bg}`).toBeGreaterThanOrEqual(3)
  })

  test(`a member's line to its discussion is seen, and told apart from a sub-agent's grey, and the honey of work, in the ${name} theme`, () => {
    for (const bg of ['--bg', '--surface'])
      expect(ratio(theme['--member-line'], theme[bg]), `--member-line on ${bg}`).toBeGreaterThanOrEqual(3)
    for (const other of ['--border-strong', '--accent'])
      expect(distance(theme['--member-line'], theme[other]), `--member-line from ${other}`).toBeGreaterThanOrEqual(15)
  })
}

// The honeycomb cell (0.1.10): each tone's rim, as cell.css gives it - the plain one's from `.cell` itself.
const cellCss = readFileSync(new URL('./cell.css', import.meta.url), 'utf8')
const edgeOf = (selector: string) =>
  cellCss.match(new RegExp(`\\n${selector.replace(/\./g, '\\.')} \\{\\s*--cell-edge: var\\((--[\\w-]+)\\);`))?.[1]
const cellEdges = {
  plain: edgeOf('.cell'),
  ok: edgeOf('.cell-ok'),
  honey: edgeOf('.cell-honey'),
  warn: edgeOf('.cell-warn'),
}

for (const [name, theme] of [
  ['light', light],
  ['dark', dark],
] as const) {
  test(`a cell's rim reads on every ground, and its three colours are told apart, in the ${name} theme`, () => {
    for (const [tone, edge] of Object.entries(cellEdges)) {
      expect(edge, `.cell-${tone}'s --cell-edge`).toBeDefined()
      for (const bg of flats)
        expect(ratio(theme[edge!], theme[bg]), `.cell-${tone} (${edge}) on ${bg}`).toBeGreaterThanOrEqual(4.5)
    }
    const { ok, honey, warn } = cellEdges
    for (const [a, b] of [
      [ok, honey],
      [ok, warn],
      [honey, warn],
    ])
      expect(distance(theme[a!], theme[b!]), `${a} from ${b}`).toBeGreaterThanOrEqual(25)
  })
}

for (const [name, theme] of [
  ['light', light],
  ['dark', dark],
] as const) {
  test(`what is written on Usage's shelf reads, on its wall and on its board's edge, in the ${name} theme`, () => {
    for (const fg of ['--text', '--muted', '--accent'])
      expect(ratio(theme[fg], theme['--shelf-wall']), `${fg} on the wall`).toBeGreaterThanOrEqual(4.5)
    // A plan's words, its warnings too, are in the shelf's own colour: --warn does not read on the edge.
    expect(ratio(theme['--shelf-text'], theme['--shelf-edge']), 'on the edge').toBeGreaterThanOrEqual(4.5)
    expect(usage.match(/\n\.usage-jar-words \{[^}]*\}/)?.[0]).toMatch(
      /background: var\(--shelf-edge\)[^;]*;\s*color: var\(--shelf-text\);/,
    )
    expect(usage.match(/\n\.usage-hot \{[^}]*\}/)?.[0]).not.toMatch(/color/)
  })

  test(`what is written on the comb of the sources reads, on wax, on honey and on its wall, in the ${name} theme`, () => {
    for (const bg of ['--wax', '--wax-honey'])
      for (const fg of ['--honey-ink', '--wax-ink'])
        expect(ratio(theme[fg], theme[bg]), `${fg} on ${bg}`).toBeGreaterThanOrEqual(4.5)
    // (One never learned has no wax: its name and its line are on the wall, its dashed edge seen.)
    for (const fg of ['--text', '--muted'])
      expect(ratio(theme[fg], theme['--shelf-wall']), `${fg} on the wall`).toBeGreaterThanOrEqual(4.5)
    expect(ratio(theme['--wax-chosen'], theme['--shelf-wall']), 'the chosen one on the wall').toBeGreaterThanOrEqual(3)
  })

  test(`the glass of the jar in Settings is seen, in the ${name} theme`, () => {
    expect(ratio(theme['--glass'], theme['--shelf'])).toBeGreaterThanOrEqual(3)
  })

  test(`what is written on the memory's hive reads before its ground, and on the flat comb, in the ${name} theme`, () => {
    for (const [fg, bg] of [
      ['--hive-ink', '--hive-ground'],
      ['--hive-ink-none', '--hive-ground'],
      ['--text', '--comb-cell'],
      ['--muted', '--comb-cell'],
      ['--muted', '--comb-ground'],
    ])
      expect(ratio(theme[fg], theme[bg]), `${fg} on ${bg}`).toBeGreaterThanOrEqual(4.5)
  })
}

// Coloured code (slice 42a): each colour of it reads on a plain line, an added one and a removed one,
// with the line numbers and the signs beside it - the tints changes.css lays over the window's ground.
const changes = readFileSync(new URL('./changes.css', import.meta.url), 'utf8')
const tint = (kind: string) => {
  const found = changes.match(
    new RegExp(`\\.diff-${kind} \\{\\s*background: color-mix\\(in srgb, var\\((--[\\w-]+)\\) (\\d+)%, transparent\\);`),
  )
  return found && { token: found[1], alpha: Number(found[2]) / 100 }
}
for (const [name, theme, own] of [
  ['light', light, light],
  ['dark', dark, darkOwn],
] as const) {
  test(`coloured code reads on plain, added and removed lines in the ${name} theme`, () => {
    const code = Object.keys(own).filter(token => token.startsWith('--code-'))
    expect(code.length, 'the code colours, each set in this theme').toBeGreaterThanOrEqual(5)
    const [added, removed] = [tint('add'), tint('del')]
    expect(added && removed, '.diff-add and .diff-del grounds').toBeTruthy()
    const grounds = {
      plain: theme['--surface'],
      added: over(rgb(theme[added!.token]), added!.alpha, theme['--surface']),
      removed: over(rgb(theme[removed!.token]), removed!.alpha, theme['--surface']),
    }
    for (const fg of [...code, '--text', '--faint', '--ok', '--del'])
      for (const [ground, bg] of Object.entries(grounds))
        expect(ratio(theme[fg], bg), `${fg} on a ${ground} line`).toBeGreaterThanOrEqual(4.5)
  })
}

// The colour a base.css rule gives first, by its selector as written.
const rule = (selector: string) =>
  base.match(new RegExp(`${selector.replace(/\./g, '\\.')} \\{\\s*color: var\\((--[\\w-]+)\\);`))?.[1]

test('an answer colours its paths, commands and bold words with the tokens checked above (K-sohbet-renk)', () => {
  expect(rule('.markdown .md-path')).toBe('--code-title')
  expect(rule('.markdown .md-command')).toBe('--code-keyword')
  expect(rule('.markdown strong')).toBe('--accent')
})

test('the bold of a chat answer is the text colour, not the accent', () => {
  // (Outside the chat, in the Inspector and Workspace, the bold stays orange: the rule above.)
  expect(rule('.msg.msg-assistant strong')).toBe('--text')
})

const canvas = readFileSync(new URL('./canvas.css', import.meta.url), 'utf8')

test('the chat reads at VS Code’s sizes: words 13/1.5, headings 16/14/13, code 11.5', () => {
  expect(css).toMatch(/--text-section: 16px;/)
  expect(css).toMatch(/--text-subsection: 14px;/)
  // (Its words at the body's size, its code at the mono one: no sizes of the chat's own.)
  expect(css).not.toMatch(/--text-(read|code|lead):/)
  expect(base).toMatch(/\.msg\.msg-assistant :is\(p, li\) \{\s*line-height: 1\.5;/)
  expect(base).not.toMatch(/\.msg-answer > p:first-child/)
})

test('a turn has no frame; the latest turn’s Copy and Read aloud are always shown, older ones on hover or focus, by opacity only', () => {
  expect(base.match(/\n\.turn \{([^}]*)\}/)?.[1]).not.toMatch(/border|background|padding/)
  expect(base).toMatch(/\.turn\.turn-latest \.turn-actions[^{]*\{\s*opacity: 1;/)
  // (Hidden any other way they would leave the tab order and a screen reader: 32a.)
  expect(base.match(/\n\.turn-actions \{([^}]*)\}/)?.[1]).toContain('opacity: 0;')
  expect(base).not.toMatch(/\.turn-actions[^{]*\{[^}]*(visibility|display: none)/)
  expect(base + canvas).not.toMatch(/\.turn-card/)
})

test('an older turn’s hidden Copy and Read aloud take no room: a foot of only those stands over the end of its words, taking no click while hidden', () => {
  // (Hidden by opacity, they left a blank band under every older answer; the latest keeps its row, and so does a turn
  // that ends with a card: the foot would lie over its buttons.)
  expect(base).toMatch(/\.chat \.msg-list > \.turn:not\(\.turn-latest\)\.turn-words-end \{\s*position: relative;/)
  const foot =
    base.match(
      /\.chat \.msg-list > \.turn:not\(\.turn-latest\)\.turn-words-end > \.turn-foot:not\(:has\(\.turn-summary\)\) \{([^}]*)\}/,
    )?.[1] ?? ''
  expect(foot).toContain('position: absolute;')
  expect(foot).toContain('pointer-events: none;')
  expect(foot).not.toMatch(/visibility|display: none/)
  expect(base).toMatch(/\.turn-words-end:is\(:hover, :focus-within\) > \.turn-foot[^{]*\{[^}]*pointer-events: auto;/)
})

for (const [name, theme] of [
  ['light', light],
  ['dark', dark],
] as const)
  test(`what is written in the Chats page's comb reads on its ground and on honey, in the ${name} theme`, () => {
    for (const [fg, bg] of [
      ['--chats-ink', '--chats-honey'],
      ['--chats-ink', '--chats-honey-deep'],
      ['--accent', '--chats-ground'],
      ['--text', '--chats-ground'],
    ])
      expect(ratio(theme[fg], theme[bg]), `${fg} on ${bg}`).toBeGreaterThanOrEqual(4.5)
  })
