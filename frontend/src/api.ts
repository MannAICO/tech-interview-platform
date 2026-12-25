// Typed fetch helpers. Interviewer sessions live in sessionStorage; candidates use only their invite token.

export type Verdict = 'accepted' | 'wrong_answer' | 'time_limit' | 'memory_limit' | 'runtime_error' | 'output_limit' | 'skipped' | 'system_error'
export interface User { id: string; name: string; role: 'interviewer' | 'admin' }
export interface Session { token: string; user: User }
export interface TestResult { index: number; verdict: Verdict; time_ms: number; memory_kb?: number; hidden: boolean; label: string; stdout?: string; stderr?: string; exit_code?: number | null }
export interface Submission {
  id: number; kind: 'run' | 'submit' | 'custom' | 'check' | 'bench'; language: string; problem_id: string; status: 'queued' | 'running' | 'done' | 'failed'
  verdict: Verdict | null; passed: number | null; total: number | null; max_time_ms: number | null; max_memory_kb: number | null
  results: TestResult[]; message: string; queued_at: string; started_at: string | null; finished_at: string | null
  code?: string; backend?: string; worker?: string; custom_input?: string | null
}
export interface Example { label: string; input: string; expected: string }
export interface Problem {
  id: string; title: string; difficulty: 'easy' | 'medium' | 'hard'; tags: string[]; statement_md: string
  starter_code: Record<string, string>; time_limit_ms: number; memory_mb: number; examples: Example[]; hidden_count: number
  follow_ups?: string[]; expected_complexity?: string; hidden_labels?: string[]
  custom?: boolean; ready?: boolean; check_submission_id?: number | null; hidden_tests?: Example[]
}
export interface ProblemRow { id: string; title: string; difficulty: string; tags: string[]; tests: number; hidden: number; expected_complexity: string; custom: boolean; ready: boolean }
export interface InterviewRow {
  id: string; title: string; candidate_name: string; candidate_email: string; interviewer: string | null; problem_id: string
  problem_title: string; language: string; status: 'scheduled' | 'live' | 'completed' | 'cancelled'; duration_min: number
  created_at: string; started_at: string | null; ended_at: string | null; ends_at: string | null
}
export interface NoteItem { id: number; kind: 'note' | 'message'; text: string; at: string; author: string }
export interface Evidence { timeline: string[]; rubric: { area: string; evidence: string[] }[]; stats: Record<string, number>; disclaimer: string; mode: string; guard_removed?: number }
export interface Evaluation { scores: Record<string, number>; decision: string | null; comment: string; evidence: Evidence | null; decided_by: string | null; decided_at: string | null }
export interface FeedbackContent { message: string; went_well: string[]; improve: string[]; learn: string[] }
export interface FeedbackState { content: FeedbackContent; saved: boolean; shared_at: string | null; shared_by: string | null }
export interface InterviewDetail extends InterviewRow {
  job_description: string; plan: Plan | null; code: string; problem: Problem; submissions: Submission[]; notes: NoteItem[]
  evaluation: Evaluation | null; snapshots: number; presence: Presence
}
export interface Presence { candidate: boolean; interviewers: string[] }
export interface Plan { level: string; problems: { problem_id: string; title: string; difficulty: string; why: string[] }[]; focus_areas: string[]; duration_min: number; rubric_emphasis: string; note?: string; mode: string }
export interface Suggestion { question: string; why: string; next_problem_id?: string }
export interface FollowUps { analysis: { estimate: string; notes: string[]; max_loop_depth: number; parse_error: string | null }; suggestions: Suggestion[]; mode: string }
export interface CandidateView {
  id: string; title: string; candidate_name: string; status: string; language: string; code: string; duration_min: number
  started_at: string | null; ends_at: string | null; problem: Problem; messages: { id: number; text: string; at: string; from: 'you' | 'interviewer' }[]
  submissions: Submission[]
}
export interface AppConfig { demo_mode: boolean; llm_mode: string; sandbox: string; languages: { key: string; label: string }[]; demo_logins: { role: string; email: string }[]; demo_candidate_link: string | null }

const KEY = 'interview.session'
export const session = (): Session | null => { try { return JSON.parse(sessionStorage.getItem(KEY) || 'null') } catch { return null } }
export const saveSession = (s: Session | null) => s ? sessionStorage.setItem(KEY, JSON.stringify(s)) : sessionStorage.removeItem(KEY)

export class ApiError extends Error { status: number; constructor(status: number, msg: string) { super(msg); this.status = status } }

export async function api<T = any>(path: string, opts: RequestInit = {}, auth = true): Promise<T> {
  const s = session()
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  if (auth && s) headers.Authorization = `Bearer ${s.token}`
  const r = await fetch(path, { ...opts, headers: { ...headers, ...(opts.headers as any) } })
  if (r.status === 401 && auth && s && !path.startsWith('/api/auth/')) { saveSession(null); window.location.href = '/login' }
  if (!r.ok) {
    let msg = r.statusText
    try { const j = await r.json(); msg = typeof j.detail === 'string' ? j.detail : Array.isArray(j.detail) ? j.detail.map((d: any) => d.msg).join('; ') : JSON.stringify(j.detail) } catch { /* keep */ }
    throw new ApiError(r.status, msg)
  }
  return r.json()
}
export const post = <T = any>(path: string, body?: unknown, auth = true) => api<T>(path, { method: 'POST', body: body === undefined ? undefined : JSON.stringify(body) }, auth)

let cfg: Promise<AppConfig> | null = null
export const appConfig = () => (cfg ??= api<AppConfig>('/api/config', {}, false))

export const VERDICT_TEXT: Record<string, string> = {
  accepted: 'Accepted', wrong_answer: 'Wrong answer', time_limit: 'Time limit exceeded', memory_limit: 'Memory limit exceeded',
  runtime_error: 'Runtime error', output_limit: 'Output limit exceeded', skipped: 'Skipped', system_error: 'System error',
}
export const fmt = {
  time: (iso: string | null) => iso ? new Date(iso + (iso.endsWith('Z') ? '' : 'Z')).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : '—',
  date: (iso: string | null) => iso ? new Date(iso + (iso.endsWith('Z') ? '' : 'Z')).toLocaleString([], { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : '—',
  label: (s: string) => s.replace(/_/g, ' ').replace(/^./, c => c.toUpperCase()),
  ms: (n: number | null | undefined) => n == null ? '—' : n >= 1000 ? `${(n / 1000).toFixed(2)} s` : `${Math.round(n)} ms`,
  mb: (kb: number | null | undefined) => kb == null ? '—' : `${(kb / 1024).toFixed(0)} MB`,
}
export const parseUtc = (iso: string) => new Date(iso + (iso.endsWith('Z') ? '' : 'Z'))
