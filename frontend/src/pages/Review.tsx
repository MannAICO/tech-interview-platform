import { useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api, fmt, parseUtc, post, type Evidence, type InterviewDetail } from '../api'
import { FeedbackEditor } from '../components/Feedback'
import { Card, CodeEditor, Empty, Status, VerdictBadge } from '../components/ui'

interface Replay { snapshots: { at: string; problem_id: string; language: string; code: string }[]; events: { at: string; kind: string; verdict: string | null; passed: number | null; total: number | null; id: number }[] }
const AREAS = ['Problem solving', 'Code quality', 'Testing and debugging', 'Communication']
const DECISIONS = [['strong_yes', 'Strong yes'], ['yes', 'Yes'], ['no', 'No'], ['strong_no', 'Strong no']]

export default function Review() {
  const { id } = useParams()
  const [d, setD] = useState<InterviewDetail | null>(null)
  const [rp, setRp] = useState<Replay | null>(null)
  const [pos, setPos] = useState(0)
  const [ev, setEv] = useState<Evidence | null>(null)
  const [scores, setScores] = useState<Record<string, number>>({})
  const [decision, setDecision] = useState('')
  const [comment, setComment] = useState('')
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null)

  useEffect(() => {
    api<InterviewDetail>(`/api/interviews/${id}`).then(x => {
      setD(x); setEv(x.evaluation?.evidence ?? null)
      if (x.evaluation?.decision) { setScores(x.evaluation.scores); setDecision(x.evaluation.decision); setComment(x.evaluation.comment) }
    })
    api<Replay>(`/api/interviews/${id}/replay`).then(r => { setRp(r); setPos(Math.max(0, r.snapshots.length - 1)) })
  }, [id])

  const snap = rp?.snapshots[pos]
  const start = rp?.snapshots[0] ? parseUtc(rp.snapshots[0].at).getTime() : 0
  const elapsed = (iso: string) => { const m = Math.round((parseUtc(iso).getTime() - start) / 60000); return `${m} min` }
  const eventsBefore = useMemo(() => rp && snap ? rp.events.filter(e => parseUtc(e.at) <= parseUtc(snap.at)) : [], [rp, snap])

  async function summarize() {
    setBusy(true)
    try { setEv(await post<Evidence>(`/api/interviews/${id}/copilot/summary`)) } catch (e: any) { setMsg({ ok: false, text: e.message }) }
    setBusy(false)
  }
  async function save(e: React.FormEvent) {
    e.preventDefault(); setBusy(true); setMsg(null)
    try {
      await api(`/api/interviews/${id}/evaluation`, { method: 'PUT', body: JSON.stringify({ scores, decision, comment }) })
      setMsg({ ok: true, text: 'Decision saved under your name.' })
    } catch (ex: any) { setMsg({ ok: false, text: ex.message }) }
    setBusy(false)
  }

  if (!d) return <Empty>Loading…</Empty>
  const ended = d.status === 'completed'
  return (
    <>
      <div className="page-h">
        <div><div className="crumbs"><Link to="/">Interviews</Link> / {d.id}</div>
          <h1>{d.candidate_name} <Status value={d.status} /></h1>
          <p className="muted">{d.title} · {d.problem.title} · started {fmt.date(d.started_at)}{d.ended_at ? ` · ended ${fmt.time(d.ended_at)}` : ''}</p></div>
        {!ended && <Link className="btn" to={`/interviews/${id}`}>Back to the room</Link>}
      </div>

      <Card title="Replay" right={snap && <span className="muted small">{elapsed(snap.at)} in · {fmt.time(snap.at)} · {snap.problem_id} · {snap.language}</span>}>
        {!rp || rp.snapshots.length === 0 ? <Empty>No code was written yet.</Empty> : <>
          <input type="range" className="slider" min={0} max={rp.snapshots.length - 1} value={pos} onChange={e => setPos(Number(e.target.value))} />
          <div className="ticks">{rp.events.map(e => {
            const i = rp.snapshots.findIndex(s => parseUtc(s.at) >= parseUtc(e.at))
            const left = rp.snapshots.length > 1 ? ((i < 0 ? rp.snapshots.length - 1 : i) / (rp.snapshots.length - 1)) * 100 : 0
            return <span key={e.id} className={`tick k-${e.kind} v-${e.verdict}`} style={{ left: `${left}%` }} title={`${e.kind}: ${e.verdict ?? ''} ${e.passed ?? ''}/${e.total ?? ''}`} />
          })}</div>
          <CodeEditor value={snap?.code ?? ''} language={snap?.language ?? 'python'} readOnly height="38vh" />
          <div className="small muted">{rp.snapshots.length} snapshots · {eventsBefore.length} of {rp.events.length} runs happened by this point.
            Marks on the slider: runs (grey), submissions (blue), accepted (green).</div>
        </>}
      </Card>

      <div className="grid2">
        <Card title="Runs and submissions">
          {d.submissions.length === 0 ? <Empty>None.</Empty> : <table className="tbl"><thead><tr><th>#</th><th>Kind</th><th>Result</th><th>Tests</th><th>Time</th></tr></thead>
            <tbody>{d.submissions.map(s => <tr key={s.id}><td>{s.id}</td><td>{s.kind} · {s.language}</td><td><VerdictBadge s={s} /></td>
              <td>{s.kind === 'custom' ? '—' : `${s.passed ?? 0}/${s.total ?? 0}`}</td><td className="small">{fmt.time(s.queued_at)}</td></tr>)}</tbody></table>}
        </Card>
        <Card title="AI evidence summary" right={<button className="btn small" disabled={busy} onClick={summarize}>{ev ? 'Refresh' : 'Generate'}</button>}>
          {!ev ? <p className="muted small">Groups what happened by rubric area: facts only. It doesn't score the candidate or suggest a decision.</p> : <>
            <ul className="small timeline">{ev.timeline.map((t, i) => <li key={i}>{t}</li>)}</ul>
            {ev.rubric.map(a => <div key={a.area} className="area"><b>{a.area}</b><ul className="small">{a.evidence.map((x, i) => <li key={i}>{x}</li>)}</ul></div>)}
            <div className="banner info small">{ev.disclaimer} ({ev.mode})</div>
          </>}
        </Card>
      </div>

      <Card title="Your evaluation" right={d.evaluation?.decided_by && <span className="muted small">saved by {d.evaluation.decided_by} · {fmt.date(d.evaluation.decided_at)}</span>}>
        {!ended ? <p className="muted">End the interview before recording a decision.</p> : (
          <form onSubmit={save} className="form-col">
            <p className="small muted">Score each area from 1 (weak) to 4 (strong). The decision is yours and is saved under your name.</p>
            {AREAS.map(a => (
              <div key={a} className="score-row"><span>{a}</span>
                <div className="seg">{[1, 2, 3, 4].map(n => <button type="button" key={n} className={scores[a] === n ? 'on' : ''} onClick={() => setScores({ ...scores, [a]: n })}>{n}</button>)}</div>
              </div>))}
            <div className="score-row"><span>Decision</span>
              <div className="seg wide">{DECISIONS.map(([k, l]) => <button type="button" key={k} className={decision === k ? `on d-${k}` : ''} onClick={() => setDecision(k)}>{l}</button>)}</div></div>
            <textarea rows={3} value={comment} onChange={e => setComment(e.target.value)} placeholder="Comments for the hiring team" />
            {msg && <div className={msg.ok ? 'banner ok' : 'err'}>{msg.text}</div>}
            <button className="btn primary" disabled={busy || !decision || AREAS.some(a => !scores[a])}>Save evaluation</button>
          </form>)}
      </Card>

      {ended && <FeedbackEditor id={d.id} />}
    </>
  )
}
