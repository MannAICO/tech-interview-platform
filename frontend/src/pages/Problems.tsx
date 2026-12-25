import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, post, type Problem, type ProblemRow, type Submission } from '../api'
import { Card, CodeEditor, Difficulty, Empty, Markdown, Results } from '../components/ui'

export default function Problems() {
  const [rows, setRows] = useState<ProblemRow[]>([])
  const [p, setP] = useState<Problem | null>(null)
  const [lang, setLang] = useState('python')
  const [code, setCode] = useState('')
  const [sub, setSub] = useState<Submission | null>(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const load = useCallback(() => api<ProblemRow[]>('/api/problems?drafts=true').then(setRows), [])
  useEffect(() => { load() }, [load])

  async function remove() {
    if (!p || !confirm(`Delete "${p.title}"?`)) return
    try { await api(`/api/problems/${p.id}`, { method: 'DELETE' }); setP(null); setErr(''); load() } catch (e: any) { setErr(e.message) }
  }

  async function open(id: string) {
    const x = await api<Problem>(`/api/problems/${id}`)
    setP(x); setCode(x.starter_code[lang]); setSub(null); setErr('')
  }
  async function run(kind: 'run' | 'submit') {
    if (!p) return
    setBusy(true)
    let s = await post<Submission>(`/api/problems/${p.id}/try`, { code, language: lang, kind })
    setSub(s)
    while (s.status === 'queued' || s.status === 'running') {
      await new Promise(r => setTimeout(r, 600))
      s = await api<Submission>(`/api/submissions/${s.id}`)
      setSub(s)
    }
    setBusy(false)
  }

  return (
    <>
      <div className="page-h"><div><h1>Problem bank</h1><p className="muted">Each problem has example tests the candidate sees and hidden tests, including large inputs that slow solutions can't finish in time.</p></div><Link className="btn primary" to="/problems/new">Add your own problem</Link></div>
      <div className="grid-side">
        <Card title="Problems">
          <table className="tbl"><thead><tr><th>Problem</th><th>Tests</th></tr></thead>
            <tbody>{rows.map(r => <tr key={r.id} className={p?.id === r.id ? 'sel' : ''} onClick={() => open(r.id)}>
              <td><b>{r.title}</b> <Difficulty value={r.difficulty} />{r.custom && <span className="tag">custom</span>}{!r.ready && <span className="tag">draft</span>}<div className="small muted">{r.tags.join(', ')}</div></td>
              <td className="small">{r.tests} ({r.hidden} hidden)</td></tr>)}</tbody></table>
        </Card>
        {!p ? <Card><Empty>Pick a problem to read it and try your own solution.</Empty></Card> : (
          <Card title={<>{p.title} <Difficulty value={p.difficulty} /></>} right={p.expected_complexity && <span className="small muted">expected {p.expected_complexity}</span>}>
            {p.custom && <div className="btns custom-bar">
              {p.ready ? <Link className="btn small" to={`/new?problem=${p.id}`}>Use in an interview</Link> : <Link className="btn small" to={`/problems/${p.id}/edit`}>Finish this draft</Link>}
              <button className="btn danger small" onClick={remove}>Delete</button></div>}
            {err && <div className="err">{err}</div>}
            <Markdown text={p.statement_md} />
            <div className="small"><b>Hidden tests:</b> {p.hidden_labels?.join(' · ')}</div>
            {!!p.follow_ups?.length && <div className="small"><b>Follow-up questions:</b><ul>{p.follow_ups?.map((f, i) => <li key={i}>{f}</li>)}</ul></div>}
            <div className="panel-h"><select value={lang} onChange={e => { setLang(e.target.value); setCode(p.starter_code[e.target.value]) }}>
              <option value="python">Python 3</option><option value="javascript">JavaScript</option></select>
              <div className="btns right"><button className="btn" disabled={busy} onClick={() => run('run')}>Run examples</button>
                <button className="btn primary" disabled={busy} onClick={() => run('submit')}>Run all tests</button></div></div>
            <CodeEditor value={code} language={lang} onChange={setCode} height="40vh" />
            <Results s={sub} />
          </Card>)}
      </div>
    </>
  )
}
