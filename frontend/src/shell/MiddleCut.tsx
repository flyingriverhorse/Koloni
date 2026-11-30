/**
 * A path cut in its middle where it does not fit: its start, "…", and its last part (the folder or file's own name)
 * always in sight; the whole of it in `title`. Two spans: the first shrinks with an ellipsis, the last does not.
 */
export function MiddleCut({ text, className = '' }: { text: string; className?: string }) {
  // (A trailing separator is no last part: "C:\a\" keeps "a\" whole.)
  const cut = Math.max(text.lastIndexOf('/', text.length - 2), text.lastIndexOf('\\', text.length - 2)) + 1
  return (
    <span className={`middle-cut ${className}`.trim()} title={text}>
      <span className="middle-cut-head">{text.slice(0, cut)}</span>
      <span className="middle-cut-tail">{text.slice(cut)}</span>
    </span>
  )
}
