import { useEffect, useRef, useState } from 'react'
import { useParams } from 'react-router-dom'
import { api, appConfig, fmt, post, type AppConfig, type CandidateView, type FeedbackContent, type Submission } from '../api'
import { FeedbackReport } from '../components/Feedback'
import { CodeEditor, Difficulty, Empty, Markdown, Results, Timer } from '../components/ui'
import { useRoom } from '../useRoom'

export default function Candidate() {
  const { token } = useParams()
  const [v, setV] = useState<CandidateView | null>(null)
  const [gone, setGone] = useState('')
  const [code, setCode] = useState('')
  const [language, setLanguage] = useState('python')
  const [subs, setSubs] = useState<Submission[]>([])
  const [custom, setCustom] = useState<string | null>(null)
  const [msgs, setMsgs] = useState<CandidateView['messages']>([])
  const [text, setText] = useState('')
  const [cfg, setCfg] = useState<AppConfig | null>(null)
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const pending = useRef<number | undefined>(undefined)

  useEffect(() => {
    appConfig().then(setCfg)
    api<CandidateView>(`/api/candidate/${token}`, {}, false).then(x => {
      setV(x); setCode(x.code); setLanguage(x.language); setSubs(x.submissions); setMsgs(x.messages)
    }).catch(e => setGone(e.message))
  }, [token])

  const { connected, send } = useRoom(v?.id, gone ? null : `invite=${token}`, m => {
    if (m.type === 'submission') setSubs(list => {
      const i = list.findIndex(x => x.id === m.submission.id)
      return i < 0 ? [...list, m.submission] : list.map(x => x.id === m.submission.id ? m.submission : x)
    })
    if (m.type === 'message' && m.message.author !== 'Candidate') setMsgs(l => [...l, { id: m.message.id, text: m.message.text, at: m.message.at, from: 'interviewer' }])
    if (m.type === 'problem') { setV(x => x && { ...x, problem: m.problem }); setCode(m.code); setLanguage(m.language) }
    if (m.type === 'status') {
      if (m.status === 'completed') setGone('The interview has ended. Thank you!')
      else setV(x => x && { ...x, status: m.status, ends_at: m.ends_at })
    }
  })

  // stream code to the interviewer, at most a few times a second
  function edit(next: string, lang = language) {
    setCode(next)
    clearTimeout(pending.current)
    pending.current = window.setTimeout(() => send({ type: 'code', code: next, language: lang }), 250)
  }
  function switchLanguage(lang: string) {
    if (!v) return
    const starter = v.problem.starter_code[lang] ?? ''
    if (code.trim() && code !== v.problem.starter_code[language] && !confirm('Switch language? Your current code will be replaced with the starter code.')) return
    setLanguage(lang); edit(starter, lang)
  }
  async function run(kind: 'run' | 'submit' | 'custom') {
    setBusy(true); setErr('')
    try {
      const s = await post<Submission>(`/api/candidate/${token}/run`, { code, language, kind, custom_input: kind === 'custom' ? custom ?? '' : null }, false)
      setSubs(l => l.some(x => x.id === s.id) ? l : [...l, s])
      if (v?.status === 'scheduled') setV({ ...v, status: 'live' })
    } catch (e: any) { setErr(e.message); if (e.status === 410) setGone(e.message) }
    setBusy(false)
  }
  async function message(e: React.FormEvent) {
    e.preventDefault()
    if (!text.trim()) return
    const m = await post(`/api/candidate/${token}/messages`, { text }, false)
    setMsgs(l => [...l, m]); setText('')
  }

  if (gone) return <Finished token={token!} text={gone} />
  if (!v) return <div className="page"><Empty>Loading your interview…</Empty></div>
  const last = subs[subs.length - 1] ?? null
  const running = last && (last.status === 'queued' || last.status === 'running')

  return (
    <div className="room candidate">
      <header className="room-h">
        <div className="brand"><img src="/favicon.svg" alt="" width={24} /></div>
        <div className="room-title"><b>{v.title}</b> <span className="muted">· {v.candidate_name}</span></div>
        <span className={`pres ${connected ? 'on' : ''}`}>{connected ? 'Connected' : 'Connecting…'}</span>
        <Timer endsAt={v.ends_at} status={v.status} />
      </header>
      {v.status === 'scheduled' && <div className="banner info">Welcome! The clock starts when you start typing or run your code. Talk through your thinking as you go.</div>}
      <div className="room-grid">
        <aside className="panel problem">
          <div className="panel-h"><h2>{v.problem.title}</h2><Difficulty value={v.problem.difficulty} /></div>
          <Markdown text={v.problem.statement_md} />
          <h3>Examples</h3>
          {v.problem.examples.map((e, i) => (
            <div key={i} className="example"><div className="small muted">{e.label}</div>
              <div className="io"><div><div className="small">Input</div><pre>{e.input}</pre></div><div><div className="small">Output</div><pre>{e.expected}</pre></div></div>
            </div>))}
          <p className="small muted">Plus {v.problem.hidden_count} hidden tests when you submit. Time limit {fmt.ms(v.problem.time_limit_ms)}, memory {v.problem.memory_mb} MB.</p>
        </aside>
        <section className="panel center">
          <div className="panel-h">
            <select value={language} onChange={e => switchLanguage(e.target.value)}>
              {cfg?.languages.map(l => <option key={l.key} value={l.key}>{l.label}</option>)}
            </select>
            <div className="btns right">
              <button className="btn ghost small" onClick={() => setCustom(custom === null ? (v.problem.examples[0]?.input ?? '') : null)}>{custom === null ? 'Custom input' : 'Hide custom input'}</button>
              <button className="btn" disabled={busy || !!running} onClick={() => run(custom === null ? 'run' : 'custom')}>Run</button>
              <button className="btn primary" disabled={busy || !!running} onClick={() => run('submit')}>Submit</button>
            </div>
          </div>
          <CodeEditor value={code} language={language} onChange={c => edit(c)} height={custom === null ? '56vh' : '44vh'} />
          {custom !== null && <textarea className="custom" rows={4} value={custom} onChange={e => setCustom(e.target.value)} placeholder="Your own input (stdin)" />}
          {err && <div className="err">{err}</div>}
          <Results s={last} />
        </section>
        <aside className="panel side">
          <div className="panel-h"><h2>Messages</h2></div>
          <div className="note-list">{msgs.length === 0 ? <Empty>Your interviewer can message you here.</Empty> : msgs.map(m => (
            <div key={m.id} className={`note ${m.from === 'you' ? '' : 'them'}`}><div>{m.text}</div><div className="small muted">{m.from === 'you' ? 'You' : 'Interviewer'} · {fmt.time(m.at)}</div></div>))}
          </div>
          <form onSubmit={message} className="note-form"><textarea rows={2} value={text} onChange={e => setText(e.target.value)} placeholder="Ask a question" /><button className="btn small">Send</button></form>
          <p className="small muted">Your code runs in an isolated sandbox: no internet, limited time and memory.</p>
        </aside>
      </div>
    </div>
  )
}

// After the interview, the same link shows the feedback once the interviewer has shared it.
function Finished({ token, text }: { token: string; text: string }) {
  const [fb, setFb] = useState<{ ready: boolean; title: string; content: FeedbackContent | null } | null>(null)
  const [checked, setChecked] = useState(false)
  const load = () => api(`/api/candidate/${token}/feedback`, {}, false).then(setFb).catch(() => setFb(null))
  useEffect(() => { load() }, [token])
  if (fb?.content) return (
    <div className="login"><div className="login-card wide"><div className="small muted">{fb.title}</div><h1>Your interview feedback</h1><FeedbackReport content={fb.content} /></div></div>)
  return (
    <div className="login"><div className="login-card"><h1>{fb ? 'Interview finished' : 'Interview link'}</h1><p>{text}</p>
      {fb && <><p className="muted">If your interviewer shares feedback, you can read it here. Keep this link.</p>
        <button className="btn" onClick={() => load().then(() => setChecked(true))}>Check for feedback</button>
        {checked && <p className="small muted">No feedback has been shared yet.</p>}</>}
    </div></div>)
}
