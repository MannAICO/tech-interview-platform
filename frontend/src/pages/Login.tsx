import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { appConfig, post, saveSession, type AppConfig } from '../api'

export default function Login() {
  const nav = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const [cfg, setCfg] = useState<AppConfig | null>(null)
  useEffect(() => { appConfig().then(setCfg).catch(() => {}) }, [])

  async function signIn(e?: React.FormEvent, as?: string) {
    e?.preventDefault(); setBusy(true); setErr('')
    try {
      const r = await post('/api/auth/login', { email: as ?? email, password: as ? 'demo1234' : password }, false)
      saveSession(r); nav('/')
    } catch (ex: any) { setErr(ex.message) }
    setBusy(false)
  }

  return (
    <div className="login">
      <div className="login-card">
        <img src="/favicon.svg" alt="" width={44} />
        <h1>AI Technical Interview Platform</h1>
        <p className="muted">Live coding interviews with a secure code sandbox and an AI copilot for the interviewer.
          The AI suggests; people decide.</p>
        <form onSubmit={signIn} className="form-col">
          <label>Email<input type="email" required value={email} onChange={e => setEmail(e.target.value)} autoComplete="username" /></label>
          <label>Password<input type="password" required value={password} onChange={e => setPassword(e.target.value)} autoComplete="current-password" /></label>
          {err && <div className="err">{err}</div>}
          <button className="btn primary" disabled={busy}>Sign in</button>
        </form>
        {cfg?.demo_mode && (
          <div className="demo">
            <div className="small muted">Demo (all data is fictional)</div>
            <div className="btns">{cfg.demo_logins.map(d => (
              <button key={d.email} className="btn ghost" disabled={busy} onClick={() => signIn(undefined, d.email)}>Sign in as {d.role}</button>))}
            </div>
            {cfg.demo_candidate_link && <a className="small" href={cfg.demo_candidate_link} target="_blank" rel="noreferrer">Open the demo candidate link (new tab) →</a>}
          </div>)}
      </div>
    </div>
  )
}
