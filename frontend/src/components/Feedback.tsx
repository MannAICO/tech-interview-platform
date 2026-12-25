import { useEffect, useState } from 'react'
import { api, fmt, type FeedbackContent, type FeedbackState } from '../api'
import { Card, Empty } from './ui'

const SECTIONS: [keyof Omit<FeedbackContent, 'message'>, string, string][] = [
  ['went_well', 'What went well', 'good'], ['improve', 'What to improve', 'improve'], ['learn', 'What to learn next', 'learn']]

// What the candidate reads. The interviewer sees the same thing as a preview.
export function FeedbackReport({ content }: { content: FeedbackContent }) {
  return (
    <div className="report">
      {content.message && <p className="report-msg">{content.message}</p>}
      {SECTIONS.map(([k, title, cls]) => content[k].length > 0 && (
        <section key={k} className={`report-s ${cls}`}><h3>{title}</h3><ul>{content[k].map((x, i) => <li key={i}>{x}</li>)}</ul></section>))}
    </div>
  )
}

const lines = (t: string) => t.split('\n').map(x => x.trim()).filter(Boolean)
type Text = Record<keyof FeedbackContent, string>
const toText = (c: FeedbackContent): Text => ({ message: c.message, went_well: c.went_well.join('\n'), improve: c.improve.join('\n'), learn: c.learn.join('\n') })

export function FeedbackEditor({ id }: { id: string }) {
  const [t, setT] = useState<Text | null>(null)
  const [st, setSt] = useState<FeedbackState | null>(null)
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null)
  const url = `/api/interviews/${id}/feedback`
  useEffect(() => { api<FeedbackState>(url).then(x => { setSt(x); setT(toText(x.content)) }).catch(e => setMsg({ ok: false, text: e.message })) }, [url])

  if (!t || !st) return <Card title="Feedback for the candidate">{msg ? <div className="err">{msg.text}</div> : <Empty>Loading…</Empty>}</Card>
  const content: FeedbackContent = { message: t.message, went_well: lines(t.went_well), improve: lines(t.improve), learn: lines(t.learn) }

  async function save(share: boolean, done: string) {
    setBusy(true); setMsg(null)
    try {
      const x = await api<FeedbackState>(url, { method: 'PUT', body: JSON.stringify({ ...content, share }) })
      setSt(x); setT(toText(x.content)); setMsg({ ok: true, text: done })
    } catch (e: any) { setMsg({ ok: false, text: e.message }) }
    setBusy(false)
  }
  async function redraft() {
    if (!confirm('Replace your text with a new draft from the test results?')) return
    try { setT(toText((await api<FeedbackState>(`${url}?fresh=true`)).content)); setMsg(null) } catch (e: any) { setMsg({ ok: false, text: e.message }) }
  }
  const field = (k: keyof FeedbackContent, label: string, rows: number) =>
    <label>{label}<textarea rows={rows} value={t[k]} onChange={e => setT({ ...t, [k]: e.target.value })} /></label>

  return (
    <Card title="Feedback for the candidate" right={<span className="muted small">{st.shared_at ? `Shared by ${st.shared_by} · ${fmt.date(st.shared_at)}` : 'Not shared yet'}</span>}>
      <p className="small muted">Drafted from the test results. Read it, change anything you want, then share it. Your notes, scores and decision are never included.</p>
      <div className="grid2 fb">
        <div className="form-col">
          {field('message', 'Message', 2)}
          {field('went_well', 'What went well (one point per line)', 4)}
          {field('improve', 'What to improve (one point per line)', 4)}
          {field('learn', 'What to learn next (one point per line)', 4)}
        </div>
        <div><div className="small muted">The candidate will see:</div><FeedbackReport content={content} /></div>
      </div>
      {msg && <div className={msg.ok ? 'banner ok' : 'err'}>{msg.text}</div>}
      <div className="btns form-end">
        <button className="btn primary" disabled={busy} onClick={() => save(true, 'Shared. The candidate can read it at the same interview link you gave them.')}>{st.shared_at ? 'Update what they see' : 'Share with candidate'}</button>
        {st.shared_at ? <button className="btn danger" disabled={busy} onClick={() => save(false, 'Taken back. The candidate can no longer see it.')}>Stop sharing</button>
          : <button className="btn" disabled={busy} onClick={() => save(false, 'Draft saved. Only staff can see it.')}>Save draft</button>}
        <button className="btn ghost" disabled={busy} onClick={redraft}>Start again from the results</button>
      </div>
    </Card>
  )
}
