import { createContext } from 'react'
import type { ChipBoard } from './chipPlaces'

/** Opens or closes a group by the id of its node; the canvas provides it. */
export const ToggleGroup = createContext<(nodeId: string) => void>(() => {})

/** What a node asks of the canvas it is drawn on. */
export interface Actions {
  /** Show who said what on a talk line, by its id, and only that line (K-canvas-dili). */
  showTalk?: (edgeId: string) => void
  /** A talk line hovered or focused - its 💬 or the line - marks it and its two cards; null: none. `byPointer`: a hover,
   *  none started by a pan of the canvas's own (`HoverGate`). */
  hoverTalk?: (edgeId: string | null, byPointer?: boolean) => void
  /** Where each 💬 count sits, none over another (`chipPlaces`). */
  chips?: ChipBoard
  /** K-shared-bagli: light a card and its agent's line, by its node's id. */
  light?: (nodeId: string) => void
  /** Open the Memory page, from a block's memory row. */
  openMemory?: () => void
  /** Open an agent's window, from its box under a step. */
  openAgent?: (agentId: string) => void
}

export const NodeActions = createContext<Actions>({})
