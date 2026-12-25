import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api, appConfig, post, type AppConfig, type Plan, type ProblemRow } from '../api'
import { Card, CopyButton, Difficulty } from '../components/ui'

export default function NewInterview() {
  const [query] = useSearchParams()
  const [problems, setProblems] = useState<ProblemRow[]>([])
  const [cfg, setCfg] = useState<AppConfig | null>(null)
  const [form, setForm] = useState({ candidate_name: '', candidate_email: '', title: 'Software Engineer, coding round', problem_id: query.get('problem') ?? 'two-sum', language: 'python', duration_min: 45 })
  const [jd, setJd] = useState('')
  const [plan, setPlan] = useState<Plan | null>(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [made, setMade] = useState<{ id: string; invite_link: string } | null>(null)
  useEffect(() => { api<ProblemRow[]>('/api/problems').then(setProblems); appConfig().then(setCfg) }, [])
  const set = (k: string, v: any) => setForm(f => ({ ...f, [k]: v }))

  async function suggest() {
    setBusy(true); setErr('')
    try {
      const p = await post<Plan>('/api/copilot/plan', { job_description: jd })
      setPlan(p)
      if (p.problems[0]) set('problem_id', p.problems[0].problem_id)
      set('duration_min', p.duration_min)
    } catch (e: any) { setErr(e.message) }
    setBusy(false)
  }
  async function create(e: React.FormEvent) {
    e.preventDefault(); setBusy(true); setErr('')
    try { setMade(await post('/api/interviews', { ...form, job_description: jd, plan })) } catch (ex: any) { setErr(ex.message) }
    setBusy(false)
  }

  if (made) return (
    <Card title="Interview created" className="narrow">
      <p>Send this link to <b>{form.candidate_name}</b>. It's shown only once; you can make a new one from the room.</p>
      <div className="linkbox"><code>{made.invite_link}</code><CopyButton text={made.invite_link} /></div>
      <p className="small muted">The clock starts when the candidate first types or runs code, or when you press Start.</p>
      <div className="btns"><Link className="btn primary" to={`/interviews/${made.id}`}>Open the interview room</Link><Link className="btn ghost" to="/">Back to interviews</Link></div>
    </Card>)

  return (
    <>
      <div className="page-h"><div><h1>New interview</h1><p className="muted">Paste the job description to let the copilot suggest problems, or pick one yourself.</p></div></div>
      <div className="grid2">
        <Card title="1. Job description (optional)" right={<span className="muted small">copilot: {cfg?.llm_mode}</span>}>
          <textarea rows={8} value={jd} onChange={e => setJd(e.target.value)} placeholder="Paste the job description: role, level, tech stack…" />
          <button className="btn" disabled={busy || jd.trim().length < 20} onClick={suggest}>Suggest an assessment plan</button>
          {plan && (
            <div className="plan">
              <div className="small"><b>Level:</b> {plan.level} · <b>Focus:</b> {plan.focus_areas.join(', ')} · <b>Rubric:</b> {plan.rubric_emphasis}</div>
              {plan.problems.map(p => (
                <button key={p.problem_id} className={`pick ${form.problem_id === p.problem_id ? 'on' : ''}`} onClick={() => set('problem_id', p.problem_id)}>
                  <span><b>{p.title}</b> <Difficulty value={p.difficulty} /></span><span className="small muted">{p.why.join('; ')}</span>
                </button>))}
              <div className="small muted">{plan.note ?? 'Suggestions only. You choose the questions.'} ({plan.mode})</div>
            </div>)}
        </Card>
        <Card title="2. Interview details">
          <form className="form-col" onSubmit={create}>
            <label>Candidate name<input required value={form.candidate_name} onChange={e => set('candidate_name', e.target.value)} /></label>
            <label>Candidate email (optional)<input type="email" value={form.candidate_email} onChange={e => set('candidate_email', e.target.value)} /></label>
            <label>Role / title<input value={form.title} onChange={e => set('title', e.target.value)} /></label>
            <label>Problem
              <select value={form.problem_id} onChange={e => set('problem_id', e.target.value)}>
                {problems.map(p => <option key={p.id} value={p.id}>{p.title} ({p.difficulty}, {p.tests} tests)</option>)}
              </select></label>
            <Link className="small" to="/problems/new">+ Add your own problem</Link>
            <div className="row2">
              <label>Starting language<select value={form.language} onChange={e => set('language', e.target.value)}>
                {cfg?.languages.map(l => <option key={l.key} value={l.key}>{l.label}</option>)}</select></label>
              <label>Duration (minutes)<input type="number" min={10} max={180} value={form.duration_min} onChange={e => set('duration_min', Number(e.target.value))} /></label>
            </div>
            {err && <div className="err">{err}</div>}
            <button className="btn primary" disabled={busy}>Create interview and get the link</button>
          </form>
        </Card>
      </div>
    </>
  )
}
