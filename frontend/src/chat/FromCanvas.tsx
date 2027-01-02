/** Under a message the user sent from the Canvas ("Do this"): that it was, and, opened, the drawing as the Orchestrator
 *  was given it - what stands in its boxes is no word of the user's (app/canvas_sent.py). */
export const FromCanvas = ({ drawing }: { drawing?: string | null }) =>
  drawing && (
    <details className="msg-meta from-canvas">
      <summary>
        <span className="tag" title="Sent from the Canvas with Do this. Open it to see what went with it.">
          From the Canvas
        </span>
      </summary>
      <pre className="mono">{drawing}</pre>
    </details>
  )
