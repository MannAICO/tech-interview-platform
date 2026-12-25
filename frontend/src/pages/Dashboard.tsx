import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, fmt, type InterviewRow } from '../api'
import { Card, Empty, Status } from '../components/ui'

export default function Dashboard() {
  const [rows, setRows] = useState<InterviewRow[] | null>(null)
  const [err, setErr] = useState('')
  useEffect(() => { api<InterviewRow[]>('/api/interviews').then(setRows).catch(e => setErr(e.message)) }, [])
  const count = (s: string) => rows?.filter(r => r.status === s).length ?? 0
  return (
    <>
      <div className="page-h">
        <div><h1>Interviews</h1><p className="muted">Schedule a coding interview, send the link, and watch the candidate code live.</p></div>
        <Link to="/new" className="btn primary">New interview</Link>
      </div>
      {err && <div className="err">{err}</div>}
      {rows && <div className="stats">
        <div><b>{count('live')}</b><span>live now</span></div>
        <div><b>{count('scheduled')}</b><span>scheduled</span></div>
        <div><b>{count('completed')}</b><span>completed</span></div>
      </div>}
      <Card title="All interviews">
        {!rows ? <Empty>Loading…</Empty> : rows.length === 0 ? <Empty>No interviews yet. Create one to get a candidate link.</Empty> : (
          <div className="scroll"><table className="tbl">
            <thead><tr><th>Candidate</th><th>Role</th><th>Problem</th><th>Status</th><th>Created</th><th></th></tr></thead>
            <tbody>{rows.map(r => (
              <tr key={r.id}>
                <td><b>{r.candidate_name}</b><div className="small muted">{r.id}</div></td>
                <td>{r.title}</td>
                <td>{r.problem_title}<div className="small muted">{r.language}</div></td>
                <td><Status value={r.status} /></td>
                <td className="small">{fmt.date(r.created_at)}</td>
                <td className="actions">
                  {r.status !== 'completed' && <Link className="btn small" to={`/interviews/${r.id}`}>{r.status === 'live' ? 'Join room' : 'Open room'}</Link>}
                  <Link className="btn ghost small" to={`/interviews/${r.id}/review`}>Review</Link>
                </td>
              </tr>))}
            </tbody>
          </table></div>)}
      </Card>
    </>
  )
}
