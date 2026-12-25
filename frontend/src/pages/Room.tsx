import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api, fmt, post, session, type FollowUps, type InterviewDetail, type NoteItem, type Presence, type ProblemRow, type Submission } from '../api'
import { CodeEditor, CopyButton, Difficulty, Empty, Markdown, Results, Status, Timer, VerdictBadge } from '../components/ui'
import { useRoom } from '../useRoom'

export default function Room() {
  const { id } = useParams()
  const s = session()!
  const [d, setD] = useState<InterviewDetail | null>(null)
  const [code, setCode] = useState('')
  const [language, setLanguage] = useState('python')
  const [presence, setPresence] = useState<Presence>({ candidate: false, interviewers: [] })
  const [subs, setSubs] = useState<Submission[]>([])
  const [selected, setSelected] = useState<number | null>(null)
  const [notes, setNotes] = useState<NoteItem[]>([])
  const [tab, setTab] = useState<'copilot' | 'notes' | 'chat' | 'history'>('copilot')
  const [fu, setFu] = useState<FollowUps | null>(null)
  const [problems, setProblems] = useState<ProblemRow[]>([])
  const [link, setLink] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)

  const load = useCallback(() => api<InterviewDetail>(`/api/interviews/${id}`).then(x => {
    setD(x); setCode(x.code); setLanguage(x.language); setSubs(x.submissions); setNotes(x.notes); setPresence(x.presence)
  }).catch(e => setErr(e.message)), [id])
  useEffect(() => { load(); api<ProblemRow[]>('/api/problems').then(setProblems) }, [load])

  const { connected } = useRoom(id, `token=${s.token}`, m => {
    if (m.type === 'code') { setCode(m.code); setLanguage(m.language) }
    if (m.type === 'presence') setPresence(m)
    if (m.type === 'submission') setSubs(list => {
      const i = list.findIndex(x => x.id === m.submission.id)
      return i < 0 ? [...list, m.submission] : list.map(x => x.id === m.submission.id ? m.submission : x)
    })
    if (m.type === 'note' || m.type === 'message') setNotes(n => n.some(x => x.id === (m.note ?? m.message).id) ? n : [...n, m.note ?? m.message])
    if (m.type === 'status' || m.type === 'problem') load()
  })

  async function act(path: string, body?: unknown) {
    setBusy(true); setErr('')
    try { const x = await post<InterviewDetail>(path, body); setD(x); setSubs(x.submissions); setCode(x.code) } catch (e: any) { setErr(e.message) }
    setBusy(false)
  }
  async function suggest() {
    setBusy(true); setErr('')
    try { setFu(await post<FollowUps>(`/api/interviews/${id}/copilot/follow-ups`)) } catch (e: any) { setErr(e.message) }
    setBusy(false)
  }

  if (err && !d) return <div className="page"><div className="err">{err}</div></div>
  if (!d) return <div className="page"><Empty>Loading…</Empty></div>
  const shown = subs.find(x => x.id === selected) ?? subs[subs.length - 1] ?? null
  const ended = d.status === 'completed' || d.status === 'cancelled'

  return (
    <div className="room">
      <header className="room-h">
        <Link to="/" className="back">← Interviews</Link>
        <div className="room-title"><b>{d.candidate_name}</b> <span className="muted">· {d.title}</span> <Status value={d.status} /></div>
        <span className={`pres ${presence.candidate ? 'on' : ''}`}>{presence.candidate ? 'Candidate online' : 'Candidate offline'}</span>
        <span className={`pres ${connected ? 'on' : ''}`}>{connected ? 'Connected' : 'Reconnecting…'}</span>
        <Timer endsAt={d.ends_at} status={d.status} />
        <div className="btns">
          {d.status === 'scheduled' && <button className="btn" disabled={busy} onClick={() => act(`/api/interviews/${id}/start`)}>Start clock</button>}
          {!ended && <button className="btn ghost" onClick={async () => setLink((await post(`/api/interviews/${id}/link`)).invite_link)}>New candidate link</button>}
          {!ended && <button className="btn danger" disabled={busy} onClick={() => confirm('End the interview? The candidate link will stop working.') && act(`/api/interviews/${id}/end`)}>End interview</button>}
          {ended && <Link className="btn primary" to={`/interviews/${id}/review`}>Review and decide →</Link>}
        </div>
      </header>
      {link && <div className="banner info linkbox">Candidate link: <code>{link}</code><CopyButton text={link} /></div>}
      {err && <div className="err">{err}</div>}

      <div className="room-grid">
        <aside className="panel problem">
          <div className="panel-h">
            <h2>{d.problem.title}</h2> <Difficulty value={d.problem.difficulty} />
          </div>
          {!ended && <select className="switch" value={d.problem.id} onChange={e => confirm('Switch the candidate to this problem? Their editor resets to the new starter code (the old code stays in the replay).') && act(`/api/interviews/${id}/problem`, { problem_id: e.target.value })}>
            {problems.map(p => <option key={p.id} value={p.id}>{p.title} ({p.difficulty})</option>)}
          </select>}
          <Markdown text={d.problem.statement_md} />
          <div className="only-you">
            <div className="small"><b>Only you see this</b></div>
            {d.problem.expected_complexity && <div className="small">Expected: {d.problem.expected_complexity}</div>}
            <div className="small">Hidden tests: {d.problem.hidden_labels?.join(' · ') || 'none'}</div>
          </div>
        </aside>

        <section className="panel center">
          <div className="panel-h"><h2>Candidate's code</h2><span className="muted small">{language} · read-only, updates live</span></div>
          <CodeEditor value={code} language={language} readOnly height="50vh" />
          <div className="panel-h"><h2>Results</h2>
            {subs.length > 1 && <select value={shown?.id} onChange={e => setSelected(Number(e.target.value))}>
              {[...subs].reverse().map(x => <option key={x.id} value={x.id}>#{x.id} {x.kind} · {fmt.time(x.queued_at)} · {x.verdict ?? x.status}</option>)}
            </select>}
          </div>
          <Results s={shown} />
        </section>

        <aside className="panel side">
          <div className="tabs">
            {(['copilot', 'notes', 'chat', 'history'] as const).map(t => <button key={t} className={tab === t ? 'on' : ''} onClick={() => setTab(t)}>{fmt.label(t)}</button>)}
          </div>
          {tab === 'copilot' && (
            <div className="copilot">
              <p className="small muted">Suggests questions from the code and test results. It never scores the candidate or decides.</p>
              <button className="btn primary" disabled={busy} onClick={suggest}>Suggest follow-up questions</button>
              {fu && <>
                <div className="analysis small"><b>Code estimate:</b> {fu.analysis.estimate}{fu.analysis.notes.length > 0 && <ul>{fu.analysis.notes.map((n, i) => <li key={i}>{n}</li>)}</ul>}</div>
                {fu.suggestions.map((q, i) => (
                  <div key={i} className="sugg">
                    <div>{q.question}</div>
                    <div className="small muted">Why: {q.why}</div>
                    {q.next_problem_id && !ended && <button className="link small" onClick={() => confirm('Switch the candidate to the suggested problem?') && act(`/api/interviews/${id}/problem`, { problem_id: q.next_problem_id })}>Switch to this problem</button>}
                  </div>))}
                <div className="small muted">Mode: {fu.mode}</div>
              </>}
            </div>)}
          {tab === 'notes' && <NotesPanel id={id!} kind="note" items={notes.filter(n => n.kind === 'note')} hint="Private. Never shown to the candidate." />}
          {tab === 'chat' && <NotesPanel id={id!} kind="message" items={notes.filter(n => n.kind === 'message')} hint="Messages the candidate sees in their room." />}
          {tab === 'history' && (
            <div className="history">
              {subs.length === 0 ? <Empty>No runs yet.</Empty> : [...subs].reverse().map(x => (
                <button key={x.id} className="hist" onClick={() => setSelected(x.id)}>
                  <span>#{x.id} {x.kind}</span><VerdictBadge s={x} />
                  <span className="small muted">{x.passed != null && x.kind !== 'custom' ? `${x.passed}/${x.total}` : ''} · {fmt.time(x.queued_at)}</span>
                </button>))}
            </div>)}
        </aside>
      </div>
    </div>
  )
}

function NotesPanel({ id, kind, items, hint }: { id: string; kind: 'note' | 'message'; items: NoteItem[]; hint: string }) {
  const [text, setText] = useState('')
  async function send(e: React.FormEvent) {
    e.preventDefault()
    if (!text.trim()) return
    await post(`/api/interviews/${id}/notes`, { text, kind })
    setText('')
  }
  return (
    <div className="notes">
      <p className="small muted">{hint}</p>
      <div className="note-list">{items.length === 0 ? <Empty>Nothing yet.</Empty> : items.map(n => (
        <div key={n.id} className={`note ${n.author === 'Candidate' ? 'them' : ''}`}><div>{n.text}</div><div className="small muted">{n.author} · {fmt.time(n.at)}</div></div>))}
      </div>
      <form onSubmit={send} className="note-form">
        <textarea rows={2} value={text} onChange={e => setText(e.target.value)} placeholder={kind === 'note' ? 'e.g. Explained the hash-map idea clearly' : 'Message to the candidate'} />
        <button className="btn small">{kind === 'note' ? 'Save note' : 'Send'}</button>
      </form>
    </div>
  )
}
