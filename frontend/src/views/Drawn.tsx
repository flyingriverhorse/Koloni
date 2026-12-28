import { useEffect, useRef, useState } from 'react'
import { Markdown } from '../chat/Markdown'

/**
 * The frame a page or a drawing is drawn in. No allow-same-origin, ever: it runs in an origin of
 * its own, away from the app's. Scripts only where `live`. A frame that loads a second time at
 * the same address went elsewhere by itself (nothing here moved it): it is taken off, and the
 * user told. That stops what it would do next, not the first step out (the design's known limit).
 */
export function Frame({ src, title, live }: { src: string; title: string; live: boolean }) {
  const loads = useRef(0)
  const [stopped, setStopped] = useState(false)
  if (stopped) return <p className="view-empty muted">The page tried to go elsewhere; it was stopped.</p>
  return (
    <iframe
      className="view-frame"
      title={title}
      sandbox={live ? 'allow-scripts' : ''}
      src={src}
      onLoad={() => {
        loads.current += 1
        if (loads.current > 1) setStopped(true)
      }}
    />
  )
}

/**
 * K-belge-ciktilari: a PDF in the browser's own viewer, which draws nothing in a sandbox - so in KOLONİ's own origin, under
 * `views.PDF_HEADERS` (application/pdf, nosniff, no script of the page's). Loaded only once the user says, never by itself:
 * a flaw in the viewer would run there (security review, 3 Nov).
 */
export function PdfView({ src, path }: { src: string; path: string }) {
  const [open, setOpen] = useState(false)
  const loads = useRef(0)
  const [stopped, setStopped] = useState(false)
  // (A link in it that the frame followed would leave a page of the web in KOLONİ's panel, unsandboxed: taken off.)
  if (stopped) return <p className="view-empty muted">The PDF tried to go elsewhere; it was stopped.</p>
  if (open)
    return (
      <iframe
        className="view-frame"
        title={path}
        src={src}
        referrerPolicy="no-referrer"
        onLoad={() => {
          loads.current += 1
          if (loads.current > 1) setStopped(true)
        }}
      />
    )
  return (
    <div className="view-empty muted">
      <p>A PDF is drawn by your browser’s own viewer, in KOLONİ’s page: it opens only when you say.</p>
      <button type="button" className="view-run" onClick={() => setOpen(true)}>
        Open the PDF preview
      </button>
    </div>
  )
}

/** A note, drawn from `src`; `onFailed`: it is not given there. */
export function Note({ src, onFailed }: { src: string; onFailed?: () => void }) {
  const [text, setText] = useState<string | null>(null)
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    let gone = false
    fetch(src)
      .then(answer => (answer.ok ? answer.text() : Promise.reject(answer.status)))
      .then(
        read => !gone && (setText(read), setFailed(false)),
        () => {
          if (gone) return
          setFailed(true)
          onFailed?.()
        },
      )
    return () => {
      gone = true
    }
  }, [src])
  if (failed) return <p className="view-empty muted">It could not be read.</p>
  return (
    <div className="view-md">
      <Markdown written>{text}</Markdown>
    </div>
  )
}
