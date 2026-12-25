import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api, post, type Problem, type Submission } from '../api'
import { Card, CodeEditor, Empty, Results } from '../components/ui'

interface T { input: string; expected: string; label: string }
const blank = (): T => ({ input: '', expected: '', label: '' })

// Write your own problem. With a solution, the app runs it in the sandbox first and publishes only if every test passes.
export default function ProblemForm() {
  const { id } = useParams()
  const [pid, setPid] = useState(id ?? '')
  const [f, setF] = useState({ title: '', statement: '', difficulty: 'easy', expected_complexity: '', follow_ups: '' })
  const [examples, setExamples] = useState<T[]>([blank()])
  const [hidden, setHidden] = useState<T[]>([blank()])
  const [lang, setLang] = useState('python')
  const [code, setCode] = useState('')
  const [check, setCheck] = useState<Submission | null>(null)
  const [state, setState] = useState<'edit' | 'checking' | 'failed' | 'done'>('edit')
  const [err, setErr] = useState('')
  const [loading, setLoading] = useState(!!id)
  const set = (k: string, v: string) => setF(x => ({ ...x, [k]: v }))

  useEffect(() => {
    if (!id) return
    api<Problem>(`/api/problems/${id}`).then(async p => {
      setF({ title: p.title, statement: p.statement_md, difficulty: p.difficulty, expected_complexity: p.expected_complexity ?? '', follow_ups: (p.follow_ups ?? []).join('\n') })
      setExamples(p.examples); setHidden(p.hidden_tests?.length ? p.hidden_tests : [blank()])
      if (p.check_submission_id) { const s = await api<Submission>(`/api/submissions/${p.check_submission_id}`); setCode(s.code ?? ''); setLang(s.language) }
      setLoading(false)
    }).catch(e => { setErr(e.message); setLoading(false) })
  }, [id])

  async function save(e: React.FormEvent) {
    e.preventDefault(); setErr(''); setCheck(null); setState('checking')
    const body = JSON.stringify({
      ...f, follow_ups: f.follow_ups.split('\n').filter(x => x.trim()), examples,
      hidden: hidden.filter(t => t.input.trim() || t.expected.trim()),
      solution: code.trim() ? { language: lang, code } : null,
    })
    try {
      const p = await api<Problem>(pid ? `/api/problems/${pid}` : '/api/problems', { method: pid ? 'PUT' : 'POST', body })
      setPid(p.id)
      if (!p.check_submission_id) { setState('done'); return }
      let s = await api<Submission>(`/api/submissions/${p.check_submission_id}`)
      while (s.status === 'queued' || s.status === 'running') {
        await new Promise(r => setTimeout(r, 700))
        s = await api<Submission>(`/api/submissions/${p.check_submission_id}`)
      }
      setCheck(s)
      if (s.verdict !== 'accepted') { setState('failed'); return }
      await post(`/api/problems/${p.id}/publish`)
      setState('done')
    } catch (ex: any) { setErr(ex.message); setState('edit') }
  }

  if (loading) return <Empty>Loading…</Empty>
  if (state === 'done') return (
    <Card title="Your problem is ready" className="narrow">
      <p><b>{f.title}</b> is now in the problem bank. {check ? `Your solution passed all ${check.total} tests.` : 'You saved it without a solution, so its tests were not checked.'}</p>
      <div className="btns"><Link className="btn primary" to={`/new?problem=${pid}`}>Use it in a new interview</Link><Link className="btn ghost" to="/problems">Back to problems</Link></div>
    </Card>)

  return (
    <form onSubmit={save}>
      <div className="page-h"><div><h1>{id ? 'Edit your problem' : 'Add your own problem'}</h1>
        <p className="muted">The candidate's program reads the input and prints the answer. The app compares what it prints with your expected output.</p></div></div>
      <div className="grid2">
        <Card title="1. The question">
          <div className="form-col">
            <label>Title<input required minLength={3} maxLength={120} value={f.title} onChange={e => set('title', e.target.value)} placeholder="Reverse a string" /></label>
            <label>Question<textarea required minLength={10} rows={7} value={f.statement} onChange={e => set('statement', e.target.value)} placeholder={'Print the given word backwards.\n\n**Input:** one word\n\n**Output:** the word reversed'} /></label>
            <div className="row2">
              <label>Difficulty<select value={f.difficulty} onChange={e => set('difficulty', e.target.value)}><option value="easy">Easy</option><option value="medium">Medium</option><option value="hard">Hard</option></select></label>
              <label>Expected speed (optional)<input value={f.expected_complexity} onChange={e => set('expected_complexity', e.target.value)} placeholder="O(n) time" /></label>
            </div>
            <label>Follow-up questions (optional, one per line)<textarea rows={3} value={f.follow_ups} onChange={e => set('follow_ups', e.target.value)} placeholder="Can you do it without extra memory?" /></label>
          </div>
        </Card>
        <Card title="2. Tests">
          <Tests title="Examples" hint="The candidate sees these." items={examples} set={setExamples} max={5} required />
          <Tests title="Hidden tests" hint="Only you see these. Add tricky cases, like an empty or very long input." items={hidden} set={setHidden} max={25} named />
        </Card>
      </div>
      <Card title="3. Your solution (recommended)" right={<select value={lang} onChange={e => setLang(e.target.value)}><option value="python">Python 3</option><option value="javascript">JavaScript</option></select>}>
        <p className="small muted">The app runs your solution on every test first. If a test is wrong, you'll see it before a candidate does. Candidates never see your solution.</p>
        <CodeEditor value={code} language={lang} onChange={setCode} height="240px" />
        {state === 'failed' && <div className="err">Your solution didn't pass every test, so the problem isn't in the bank yet. Open a red test to see what your code printed, fix the test or the code, then save again.</div>}
        {check && <Results s={check} />}
        {err && <div className="err">{err}</div>}
        <div className="btns form-end"><button className="btn primary" disabled={state === 'checking'}>{state === 'checking' ? 'Checking…' : code.trim() ? 'Check and save' : 'Save without checking'}</button>
          <Link className="btn ghost" to="/problems">Cancel</Link></div>
      </Card>
    </form>
  )
}

function Tests({ title, hint, items, set, max, required, named }: { title: string; hint: string; items: T[]; set: (t: T[]) => void; max: number; required?: boolean; named?: boolean }) {
  const edit = (i: number, k: keyof T, v: string) => set(items.map((t, j) => j === i ? { ...t, [k]: v } : t))
  return (
    <div className="tests-edit">
      <h3>{title}</h3><p className="small muted">{hint}</p>
      {items.map((t, i) => (
        <div key={i} className="test-edit">
          {named && <input value={t.label} maxLength={80} onChange={e => edit(i, 'label', e.target.value)} placeholder={`Name, e.g. empty input`} aria-label={`${title} ${i + 1} name`} />}
          <div className="row2">
            <label>Input<textarea rows={2} value={t.input} onChange={e => edit(i, 'input', e.target.value)} placeholder="hello" /></label>
            <label>Expected output<textarea rows={2} required={required || !!t.input.trim()} value={t.expected} onChange={e => edit(i, 'expected', e.target.value)} placeholder="olleh" /></label>
          </div>
          {(items.length > 1 || !required) && <button type="button" className="link small" onClick={() => set(items.filter((_, j) => j !== i))}>Remove</button>}
        </div>))}
      {items.length < max && <button type="button" className="btn ghost small" onClick={() => set([...items, blank()])}>+ Add {title === 'Examples' ? 'an example' : 'a hidden test'}</button>}
    </div>
  )
}
