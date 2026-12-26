/** How near one can come to the hive. */
export const MOST_ZOOM = 3

type At = [number, number]

/** Where a cell is seen on the page: its middle with half its width and height, and where its name and number go. */
export interface CellSpot {
  middle: At
  name: At
  count: At
  wide: number
  high: number
  /** How big its name is written. */
  size: number
  /** How much it is turned to the eye: 1 straight at it, 0 and less out of sight. */
  facing: number
}

export interface Spots {
  cells: Map<string, CellSpot>
  lights: Map<string, { at: At; facing: number }>
}
