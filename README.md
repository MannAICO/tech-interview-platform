# Technical Interview Platform

Live coding interviews: the candidate codes in a VS Code–style editor, their code runs in a **secure sandbox**
against public and hidden tests, the interviewer **watches live**, and an **interviewer copilot** suggests follow-up
questions and organises the evidence. **The copilot never decides who gets hired: the interviewer does.**

**Live demo:** https://tech-interview-platform.onrender.com (free plan: the first visit after a quiet spell can take up
to a minute to wake up) · **API docs:** [/docs](https://tech-interview-platform.onrender.com/docs) · **Demo sign-in:**
click *Sign in as interviewer*, or use `interviewer@demo.dev` / `demo1234`

Built with FastAPI, PostgreSQL, WebSockets, React + TypeScript and Monaco. Python and JavaScript are supported for
candidates.

> All people, interviews and results in the demo are fictional.

![Interviewer's live room](docs/screenshots/interviewer-room.png)

## The problem

Companies hire developers with live coding interviews, which means **running strangers' code on your own servers**.
That code can loop forever, fork itself until the machine dies, fill the disk, read secrets, or call out to the
internet. A useful platform also has to keep the interviewer and the candidate in sync in real time, judge solutions
fairly (including speed on large inputs), and help interviewers ask better questions without letting an AI make the
hiring decision.

## What it does

1. **Interviews by link.** The interviewer creates an interview and sends a one-time link. The candidate needs no
   account; only a SHA-256 hash of the link token is stored, and the link stops working when the interview ends.
2. **Secure code sandbox** (details below). Infinite loops, fork bombs, shells, network access, memory bombs, output
   floods and attempts to read secrets are all contained and reported with a clear verdict.
3. **Fair judging.** 7 problems with example tests the candidate sees and hidden tests, including large inputs
   (up to 200,000 numbers or an 800 × 800 grid), so an O(n²) solution gets *Time limit exceeded*. Expected outputs are
   computed from reference solutions, never typed by hand.
   Interviewers can also **write their own problems**. If they add a solution, a worker runs it on every test in the
   sandbox, and the problem stays a private draft until all tests pass, so a wrong test never reaches a candidate.
4. **Job queue + separate workers.** Runs go into a PostgreSQL queue and separate worker processes take them, so
   candidate code never runs in the API process.
5. **Live room over WebSockets.** The interviewer sees the candidate's code as they type, results arrive the moment
   they're ready, there's chat, and a countdown. The candidate never sees hidden-test inputs, the interviewer's
   private notes, or the copilot.
6. **Interviewer copilot.** It works from rules by default; an OpenAI model can be switched on with a key:
   - **Plan:** paste a job description and it suggests problems from the bank and what to focus on.
   - **Follow-ups:** suggests the next question from the evidence ("Two large hidden tests timed out and your loops
     are nested 2 deep: where's the bottleneck?"), and a harder problem once the current one is solved.
   - **Evidence summary:** what happened, grouped by rubric area. Facts only: no scores, no recommendation.
7. **Replay and decision.** A slider replays the candidate's code over time with runs and submissions marked. The
   interviewer scores four rubric areas and records the decision under their own name.
8. **Feedback for the candidate.** Rules draft a short report from the candidate's own results: what went well, what to
   improve and what to learn next. The interviewer edits it and chooses whether to share it. The candidate reads it at
   the same invite link. Notes, scores, the decision and hidden-test names are never put in the draft.
9. **System page.** Queue depth, sandbox health, and p50/p95 queue wait and run time.

| Candidate view | Review, replay and the interviewer's decision |
|---|---|
| ![Candidate](docs/screenshots/candidate.png) | ![Review](docs/screenshots/review.png) |

| Slow solution: hidden large tests time out, copilot asks why | Job description → copilot plan |
|---|---|
| ![Slow](docs/screenshots/interviewer-room-slow.png) | ![Plan](docs/screenshots/new-interview.png) |

**Feedback for the candidate: edit on the left, preview on the right**

![Feedback](docs/screenshots/feedback.png)

## Architecture

```mermaid
flowchart LR
  C[Candidate browser<br/>Monaco editor] -- WebSocket: code --> API
  I[Interviewer browser<br/>live room, copilot] -- WebSocket --> API
  C -- REST: run / submit --> API[FastAPI API<br/>auth, rooms, copilot]
  API -- INSERT job + NOTIFY --> DB[(PostgreSQL<br/>queue, interviews, snapshots)]
  DB -- SKIP LOCKED claim --> W1[Worker 1]
  DB -- SKIP LOCKED claim --> W2[Worker N]
  W1 & W2 -- run tests --> SB[Sandbox<br/>seccomp + rlimits<br/>or Docker container]
  W1 & W2 -- result + NOTIFY job_done --> DB
  DB -- LISTEN job_done --> API
  API -- push result --> C & I
```

- **No extra queue service.** PostgreSQL is the queue: workers claim the oldest job with
  `SELECT … FOR UPDATE SKIP LOCKED` (two workers never take the same job, and neither waits for the other), and
  `LISTEN/NOTIFY` wakes idle workers instantly and tells the API a result is ready. A job whose worker died is retried
  after a 90-second lease, at most 3 times, then marked failed.
- **Workers never talk to browsers.** They write the result and send a notification; the API forwards it into the
  right room, with a filtered version for the candidate.

## The sandbox

Two layers you can choose between with `SANDBOX=process|docker`:

| Layer | `process` (default, works on a free host) | `docker` (recommended for production) |
|---|---|---|
| New processes | seccomp: `fork`/`vfork` refused, `clone` only for threads | same, plus `--pids-limit 64` |
| Network | seccomp: `socket()` refused except local Unix sockets | same, plus `--network none` |
| CPU time | `RLIMIT_CPU`, plus a wall-clock limit for sleeping code | same, plus `--cpus` |
| Memory | `RLIMIT_AS` (problem limit + interpreter overhead) | same, plus a cgroup `--memory` cap |
| Output / disk | 4 MB output cap, 1 MB file-size limit | same, plus read-only filesystem and a 32 MB `/tmp` |
| Secrets, files, other processes | empty environment; each run gets its own throw-away user id, so it can't read the server's environment, the app's files or reference solutions, or another run; signals to other processes are refused | runs as `nobody` in a fresh container with no capabilities |
| Kernel attack surface | seccomp blocks `ptrace`, `mount`, `unshare`, `bpf`, `io_uring`, `keyctl`, `perf_event_open`… | same, plus `no-new-privileges` |

The filter is **fail-closed**: if it can't be installed, the code isn't run. After two time-outs in a submission, the
remaining tests are skipped, so one bad submission can't hog a worker.

What the tests throw at it (`tests/test_sandbox.py`, and `tests/test_docker_sandbox.py` in CI):

| Attack | Result |
|---|---|
| `while True: pass` / `while(true){}` | Time limit exceeded |
| `time.sleep(30)` | Time limit exceeded (wall clock) |
| `os.fork()` in a loop (fork bomb) | Runtime error: *Operation not permitted* |
| `subprocess.run(['ls'])` / `child_process.execSync` | Runtime error: *Operation not permitted* |
| Connect to the internet (Python and Node) | Runtime error: *Permission denied* |
| Allocate memory forever (Python and Node) | Memory limit exceeded |
| Print forever | Output limit exceeded |
| Print `os.environ` | Only `PATH`, `LANG`, `HOME`, `PYTHONHASHSEED` |
| Read `/etc/shadow`, write files | Permission denied |

## The copilot and its guard rails

The copilot works **offline** (rules over facts the platform already has: test results, timings, and a static look at
the code with Python's `ast`) and, if `OPENAI_API_KEY` is set, with an LLM given the same facts.

- **It never decides.** Its prompt forbids hiring recommendations, and every sentence that reads like a verdict
  ("hire them", "strong no", "not a good fit", "should be advanced") is **removed** before the interviewer sees it;
  the number removed is recorded. A test uses a fake OpenAI server that tries to sneak a verdict in.
- **It can't invent problems.** Plans may only pick problems that exist in the bank; anything else is dropped.
- **It falls back.** On any LLM error or unusable answer, the offline copilot answers.
- **The candidate never sees it**, and the decision is stored separately from the AI's evidence, under the
  interviewer's name.

## Benchmark

`python -m scripts.stress --count 1000 --workers 2` queues **1,000 submissions in one burst** (73% correct solutions,
15% wrong answers, 10% crashes, 2% infinite loops, in Python and JavaScript across all 7 problems) and lets the
workers drain the queue. Measured on the 2-core development machine with the `process` sandbox
([docs/benchmark.json](docs/benchmark.json)):

| Measure | Result |
|---|---|
| Jobs run exactly once (none lost, none duplicated) | **1,000 / 1,000** |
| Verdicts as expected | **1,000 / 1,000** |
| Time to drain the burst | 264.6 s (**3.8 jobs/s** with 2 workers on 2 cores) |
| Run time per job, p50 / p95 | **388 ms / 787 ms** (max 8.1 s: an infinite loop hitting its limits) |
| Work split between workers | 486 / 514 |

Throughput grows with workers and cores; queue wait in a 1,000-job burst is mostly time spent waiting behind other
jobs, not overhead.

## Run it

**With Docker** (Postgres, the API and two workers):

```bash
docker compose up --build
# open http://localhost:8000 and use the demo sign-in buttons
```

**For development:**

```bash
cd backend && pip install -r requirements-dev.txt     # needs Python 3.12+, Node 22, PostgreSQL, libseccomp
export DATABASE_URL=postgresql+psycopg://postgres@localhost:5432/interview_dev
python -m scripts.bootstrap                            # migrations, demo users, problems, a demo interview
uvicorn app.main:app --reload                          # starts 2 embedded workers too
cd ../frontend && npm ci && npm run dev                # http://localhost:5173
```

Demo sign-ins: `interviewer@demo.dev` / `demo1234` and `admin@demo.dev` / `demo1234`.
Demo candidate link: `/join/demo-candidate-link`.

**Tests:**

```bash
cd backend && pytest -q        # 66 tests: sandbox attacks, queue, API, live room, copilot, every reference solution
docker build -f sandbox/Dockerfile -t interview-sandbox:latest .
DOCKER_SANDBOX_TEST=1 pytest tests/test_docker_sandbox.py      # the Docker sandbox (run in CI)
```

GitHub Actions runs the backend tests, the frontend build, both Docker builds and the Docker sandbox tests on every push.

## Deploy

`render.yaml` is a Render Blueprint: one Docker web service (API, website and one embedded worker). Set `DATABASE_URL`
to any PostgreSQL database (use a direct, not pooled, connection: the app needs `LISTEN/NOTIFY`) and `PUBLIC_URL` to the service's URL so invite links point to it. In production the workers would
run as their own service (`python -m app.jobs.worker`) with `SANDBOX=docker`.

## API

| Method | Path | Who | What |
|---|---|---|---|
| `POST` | `/api/auth/login` | anyone | Interviewer sign-in (JWT) |
| `GET` | `/api/problems`, `/api/problems/{id}` | staff | Problem bank (with hidden-test labels and follow-ups) |
| `POST`, `PUT`, `DELETE` | `/api/problems`, `/api/problems/{id}` | staff | Write, fix or delete your own problem |
| `POST` | `/api/problems/{id}/publish` | staff | Publish a draft (only if its solution passed every test) |
| `POST` | `/api/problems/{id}/try` | staff | Run your own solution against a problem |
| `GET`, `POST` | `/api/interviews` | staff | List / create interviews (returns the candidate link once) |
| `GET` | `/api/interviews/{id}` | staff | Everything about one interview |
| `POST` | `/api/interviews/{id}/start`, `/end`, `/problem`, `/link` | staff | Start the clock, end, switch problem, new link |
| `POST` | `/api/interviews/{id}/notes` | staff | Private note, or message to the candidate |
| `GET` | `/api/interviews/{id}/replay` | staff | Code snapshots and run events |
| `POST` | `/api/copilot/plan` | staff | Job description → assessment plan |
| `POST` | `/api/interviews/{id}/copilot/follow-ups`, `/summary` | staff | Follow-up questions; evidence summary |
| `GET`, `PUT` | `/api/interviews/{id}/feedback` | staff | The candidate's feedback report: draft, edit, share or take back |
| `GET` | `/api/candidate/{token}/feedback` | invite link | The report, once shared |
| `PUT` | `/api/interviews/{id}/evaluation` | staff | Rubric scores and decision (after the interview ends) |
| `GET` | `/api/candidate/{token}` | candidate | The candidate's view (no hidden tests, no notes) |
| `POST` | `/api/candidate/{token}/run` | candidate | Run examples, custom input, or submit (max 3 queued) |
| `WS` | `/ws/interviews/{id}?token=…` or `?invite=…` | both | The live room |
| `GET` | `/api/system`, `/health` | staff, anyone | Queue, sandbox and latency |

## Project structure

```
backend/app/
  sandbox/     limits.py (seccomp filter, rlimits), runner.py (run + judge), backends.py (process | docker),
               languages.py, entry.py (inside the Docker sandbox)
  jobs/        queue.py (SKIP LOCKED claim, leases, retries, NOTIFY), worker.py
  rooms/       hub.py (WebSocket rooms, LISTEN for results)
  copilot/     analysis.py (static code facts), offline.py (plan, follow-ups, summary, verdict filter),
               llm.py, service.py (LLM with guard rails and fallback)
  problems/    catalog.py (statements, reference solutions, generated tests), solutions/ (Python + JS, and slow ones)
  api/routers/ staff.py, candidate.py, live.py (WebSocket)
  services/    interviews.py, views.py (what each side may see), audit.py
backend/scripts/ bootstrap.py, stress.py
backend/tests/   66 tests + Docker sandbox tests
frontend/        React + TypeScript: dashboard, new interview, live room, candidate room, review, problems, system
sandbox/         Dockerfile for the throw-away run container
```

## Limitations and next steps

- **The `process` sandbox is weaker than Docker.** It relies on seccomp and resource limits inside the worker's own
  container; it needs the worker to run as root so it can switch users (the Docker image does; started as a normal
  user, it's for development only), and system files stay readable. Use
  `SANDBOX=docker`, or gVisor/Firecracker for stronger isolation, in production.
- **One writer in the editor.** The candidate types and the interviewer watches; true two-way editing would need
  CRDTs (for example Yjs).
- **The code estimate is a heuristic.** Static analysis can't know how many times a loop runs; it's a talking point,
  backed by the real test timings.
- **Single API instance.** Rooms live in one process; several API instances would share results through the same
  `LISTEN/NOTIFY` channel but need sticky WebSocket routing or a pub/sub between them.
- More languages (Java, C++) and plagiarism checks across submissions.

## Author

Mann Makwana. Portfolio project.
