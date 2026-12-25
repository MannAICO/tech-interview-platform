import { useEffect, useState } from 'react'
import { api, fmt, VERDICT_TEXT } from '../api'
import { Card, Empty } from '../components/ui'

interface Sys { queue: Record<string, number>; sandbox: { backend: string; ready: boolean; detail: string }; window_minutes: number; finished: number; workers_seen: number
  wait_ms: { p50: number | null; p95: number | null }; run_ms: { p50: number | null; p95: number | null }; total_ms: { p50: number | null; p95: number | null }; verdicts: Record<string, number>; llm_mode: string }

export default function System() {
  const [s, setS] = useState<Sys | null>(null)
  useEffect(() => {
    const load = () => api<Sys>('/api/system').then(setS).catch(() => {})
    load()
    const t = setInterval(load, 4000)
    return () => clearInterval(t)
  }, [])
  if (!s) return <Empty>Loading…</Empty>
  return (
    <>
      <div className="page-h"><div><h1>System</h1><p className="muted">The sandbox, the job queue and how fast code is running (last {s.window_minutes} minutes, refreshes every 4 s).</p></div></div>
      <div className="stats">
        <div><b>{s.queue.queued}</b><span>waiting in queue</span></div>
        <div><b>{s.queue.running}</b><span>running now</span></div>
        <div><b>{s.finished}</b><span>finished (window)</span></div>
        <div><b>{s.workers_seen}</b><span>worker processes seen</span></div>
      </div>
      <div className="grid2">
        <Card title="Sandbox" right={<span className={`status ${s.sandbox.ready ? 's-live' : 's-cancelled'}`}>{s.sandbox.ready ? 'ready' : 'not ready'}</span>}>
          <div className="kv"><span>Backend</span><b>{s.sandbox.backend}</b></div>
          <div className="kv"><span>Check</span><b>{s.sandbox.detail}</b></div>
          <ul className="small">
            <li>No network, no new processes (fork bombs and shells are refused)</li>
            <li>CPU-time, memory, output and file-size limits per test</li>
            <li>Empty environment: the code can't see server secrets</li>
            <li>Docker backend adds a fresh container per run: read-only filesystem, no capabilities, cgroup limits</li>
          </ul>
          <div className="kv"><span>AI copilot</span><b>{s.llm_mode}</b></div>
        </Card>
        <Card title="Latency (percentiles)">
          <table className="tbl"><thead><tr><th></th><th>p50</th><th>p95</th></tr></thead><tbody>
            <tr><td>Waiting in the queue</td><td>{fmt.ms(s.wait_ms.p50)}</td><td>{fmt.ms(s.wait_ms.p95)}</td></tr>
            <tr><td>Running in the sandbox</td><td>{fmt.ms(s.run_ms.p50)}</td><td>{fmt.ms(s.run_ms.p95)}</td></tr>
            <tr><td>Total (click to result)</td><td>{fmt.ms(s.total_ms.p50)}</td><td>{fmt.ms(s.total_ms.p95)}</td></tr>
          </tbody></table>
          <h3>Results</h3>
          {Object.keys(s.verdicts).length === 0 ? <p className="muted small">No runs in this window.</p> :
            Object.entries(s.verdicts).sort((a, b) => b[1] - a[1]).map(([v, n]) => <div key={v} className="kv"><span>{VERDICT_TEXT[v] ?? v}</span><b>{n}</b></div>)}
        </Card>
      </div>
    </>
  )
}
