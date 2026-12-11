import { createContext } from 'react'
import type { ChipBoard } from './chipPlaces'

/** Opens or closes a group by the id of its node; the canvas provides it. */
export const ToggleGroup = createContext<(nodeId: string) => void>(() => {})

/** What a node asks of the canvas it is drawn on. */
export interface Actions {
  /** Open Ready for you's panel, where what waits for you is answered (tek-ev §1). */
  openList?: () => void
  /** Stop one of the chat's teams, by its team's id. */
  stopTeam?: (teamId: string) => Promise<void>
  /** Finish now on a team's looped recipe: its work to Ready for you with what was found so far (batch-17). */
  finishTeam?: (teamId: string) => Promise<void>
  /** Show who said what on a talk line, by its id, and only that line (K-canvas-dili). */
  showTalk?: (edgeId: string) => void
  /** A talk line hovered or focused - its 💬 or the line - marks it and its two cards; null: none. `byPointer`: a hover,
   *  none started by a pan of the canvas's own (`HoverGate`). */
  hoverTalk?: (edgeId: string | null, byPointer?: boolean) => void
  /** Where each 💬 count sits, none over another (`chipPlaces`). */
  chips?: ChipBoard
  /** K-shared-bagli: light a card and its team's line - or a team's frame and its card - by its node's id. */
  light?: (nodeId: string) => void
  /** Open the Memory page, from a block's memory row. */
  openMemory?: () => void
  /** Open the To-do page, from the Scout's node. */
  openTodo?: () => void
}

export const NodeActions = createContext<Actions>({})
