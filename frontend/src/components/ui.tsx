import { lazy, Suspense, useEffect, useState, type ReactNode } from 'react'
import { fmt, parseUtc, VERDICT_TEXT, type Submission } from '../api'

const Editor = lazy(() => import('./MonacoEditor'))

export function Card({ title, right, children, className = '' }: { title?: ReactNode; right?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`card ${className}`}>
      {(title || right) && <header className="card-h"><h2>{title}</h2>{right}</header>}
      {children}
    </section>
  )
}

export const Difficulty = ({ value }: { value: string }) => <span className={`diff d-${value}`}>{value}</span>
export const Status = ({ value }: { value: string }) => <span className={`status s-${value}`}>{fmt.label(value)}</span>

export function VerdictBadge({ s }: { s: Pick<Submission, 'status' | 'verdict'> }) {
  if (s.status === 'queued') return <span className="verdict v-wait">Queued…</span>
  if (s.status === 'running') return <span className="verdict v-wait">Running…</span>
  const v = s.verdict ?? 'system_error'
  return <span className={`verdict v-${v}`}>{VERDICT_TEXT[v] ?? v}</span>
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="empty">{children}</div>
}

export function CopyButton({ text, label = 'Copy' }: { text: string; label?: string }) {
  const [done, setDone] = useState(false)
  return <button type="button" className="btn ghost small" onClick={() => navigator.clipboard?.writeText(text).then(() => { setDone(true); setTimeout(() => setDone(false), 1500) })}>{done ? 'Copied' : label}</button>
}

export function Timer({ endsAt, status }: { endsAt: string | null; status: string }) {
  const [now, setNow] = useState(Date.now())
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 1000); return () => clearInterval(t) }, [])
  if (status === 'scheduled') return <span className="timer">Not started</span>
  if (!endsAt || status !== 'live') return <span className="timer">{status === 'completed' ? 'Ended' : '—'}</span>
  const left = Math.round((parseUtc(endsAt).getTime() - now) / 1000)
  const over = left < 0, a = Math.abs(left)
  return <span className={`timer ${over ? 'over' : left < 300 ? 'soon' : ''}`}>{over ? '+' : ''}{Math.floor(a / 60)}:{String(a % 60).padStart(2, '0')}{over ? ' over' : ' left'}</span>
}

// A tiny, safe Markdown renderer for problem statements: paragraphs, **bold**, `code`, and lists.
function inline(text: string): ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).filter(Boolean).map((part, i) =>
    part.startsWith('**') ? <b key={i}>{part.slice(2, -2)}</b> : part.startsWith('`') ? <code key={i}>{part.slice(1, -1)}</code> : part)
}
export function Markdown({ text }: { text: string }) {
  const blocks = text.trim().split(/\n\s*\n/)
  return <div className="md">{blocks.map((b, i) => {
    const lines = b.split('\n')
    if (lines.every(l => /^\s*[-*] /.test(l))) return <ul key={i}>{lines.map((l, j) => <li key={j}>{inline(l.replace(/^\s*[-*] /, ''))}</li>)}</ul>
    return <p key={i}>{inline(lines.join(' '))}</p>
  })}</div>
}

export function CodeEditor({ value, language, onChange, readOnly = false, height = '100%' }: {
  value: string; language: string; onChange?: (v: string) => void; readOnly?: boolean; height?: string
}) {
  return (
    <div className="editor" style={{ height }}>
      <Suspense fallback={<div className="editor-loading">Loading editor…</div>}>
      <Editor value={value} language={language} theme="vs-dark" onChange={(v?: string) => onChange?.(v ?? '')}
        options={{ readOnly, minimap: { enabled: false }, fontSize: 14, scrollBeyondLastLine: false, automaticLayout: true,
          tabSize: language === 'python' ? 4 : 2, renderLineHighlight: readOnly ? 'none' : 'line', padding: { top: 10 },
          domReadOnly: readOnly }} />
      </Suspense>
    </div>
  )
}

export function Results({ s, showOutput = true }: { s: Submission | null; showOutput?: boolean }) {
  const [open, setOpen] = useState<number | null>(null)
  if (!s) return <Empty>Run your code to see results here.</Empty>
  return (
    <div className="results">
      <div className="res-h">
        <VerdictBadge s={s} />
        {s.status === 'done' && s.total != null && s.kind !== 'custom' && <span className="muted">{s.passed}/{s.total} tests passed</span>}
        {s.status === 'done' && <span className="muted small">max {fmt.ms(s.max_time_ms)} · {fmt.mb(s.max_memory_kb)}</span>}
        <span className="muted small right">{s.kind === 'submit' ? 'Submit (all tests)' : s.kind === 'custom' ? 'Your input' : s.kind === 'check' ? 'Checking your tests' : 'Run (examples)'} · {s.language}</span>
      </div>
      {s.message && <div className="err small">{s.message}</div>}
      <div className="tests">
        {s.results.map(r => (
          <div key={r.index} className={`test t-${r.verdict}`}>
            <button type="button" className="test-h" onClick={() => setOpen(open === r.index ? null : r.index)} disabled={!showOutput || r.hidden && !r.stdout && !r.stderr}>
              <span className="dot" /> <b>{r.label}</b>{r.hidden && <span className="tag">hidden</span>}
              <span className="small">{VERDICT_TEXT[r.verdict]}</span><span className="muted small right">{fmt.ms(r.time_ms)}</span>
            </button>
            {open === r.index && (
              <div className="test-b">
                {r.stdout ? <><div className="small muted">Output</div><pre>{r.stdout}</pre></> : <div className="small muted">No output.</div>}
                {r.stderr && <><div className="small muted">Errors</div><pre className="stderr">{r.stderr}</pre></>}
              </div>)}
          </div>))}
      </div>
    </div>
  )
}
