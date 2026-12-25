"""The copilot without an LLM: rules over facts the platform already has (test results, code analysis, timings).
Everything it says points at evidence the interviewer can check."""

from __future__ import annotations

import re
from datetime import datetime

from .analysis import CodeFacts

TAG_WORDS = {
    "hash-map": ["hash", "map", "dictionary", "lookup", "cache", "caching", "redis", "key-value"],
    "arrays": ["array", "list", "data structures", "algorithms", "python", "javascript"],
    "strings": ["string", "text", "parsing", "parser", "nlp", "search", "regex"],
    "stack": ["stack", "parser", "compiler", "validation", "syntax"],
    "sorting": ["sort", "ranking", "scheduling", "calendar", "booking"],
    "intervals": ["scheduling", "calendar", "booking", "time ranges", "meetings", "reservations"],
    "heap": ["priority", "ranking", "top", "leaderboard", "analytics", "recommendation"],
    "graphs": ["graph", "network", "maps", "routing", "geospatial", "social", "dependencies"],
    "bfs": ["graph", "maps", "routing", "shortest"],
    "grid": ["maps", "geospatial", "image", "game", "matrix"],
    "sliding-window": ["streaming", "stream", "real-time", "realtime", "logs", "monitoring", "rate limit"],
    "two-pointers": ["memory", "embedded", "performance", "optimization", "low-level", "c++"],
}
SENIOR = ["senior", "lead", "staff", "principal", "architect", "5+ years", "6+ years", "7+ years", "8+ years"]
JUNIOR = ["intern", "junior", "graduate", "fresher", "entry level", "entry-level", "0-2 years", "new grad"]
RUBRIC = ["Problem solving", "Code quality", "Testing and debugging", "Communication"]


def plan(job_description: str, problems: list[dict]) -> dict:
    jd = job_description.lower()
    level = "senior" if any(w in jd for w in SENIOR) else "junior" if any(w in jd for w in JUNIOR) else "mid"
    wanted = {tag: [w for w in words if w in jd] for tag, words in TAG_WORDS.items()}
    wanted = {t: ws for t, ws in wanted.items() if ws}
    prefer = {"junior": ["easy", "medium"], "mid": ["medium", "easy"], "senior": ["medium", "hard"]}[level]

    def score(p: dict) -> float:
        tag_hits = sum(1 for t in p["tags"] if t in wanted)
        diff = 2 - prefer.index(p["difficulty"]) if p["difficulty"] in prefer else 0
        return tag_hits * 3 + diff

    ranked = sorted(problems, key=lambda p: (-score(p), p["id"]))[:3]
    picks = []
    for p in ranked:
        reasons = [f"tests {t.replace('-', ' ')} (the job mentions: {', '.join(wanted[t][:3])})"
                   for t in p["tags"] if t in wanted]
        if not reasons:
            reasons = [f"a solid {p['difficulty']} warm-up for a {level}-level role"]
        picks.append({"problem_id": p["id"], "title": p["title"], "difficulty": p["difficulty"], "why": reasons[:2]})
    focus = [t.replace("-", " ") for t in list(wanted)[:4]] or ["core data structures", "clear code"]
    return {"level": level, "problems": picks, "focus_areas": focus,
            "duration_min": 60 if level == "senior" else 45,
            "rubric_emphasis": {"junior": "clear reasoning and testing over speed",
                                "mid": "a correct, efficient solution and how they test it",
                                "senior": "trade-offs, complexity and scaling follow-ups"}[level],
            "note": "Suggestions only. You choose the questions."}


def follow_ups(problem: dict, facts: CodeFacts, submissions: list[dict], harder: list[dict]) -> list[dict]:
    """Questions for the interviewer to ask next, each with the evidence behind it."""
    out: list[dict] = []
    finished = [s for s in submissions if s["status"] in ("done", "failed")]
    last = finished[-1] if finished else None
    submits = [s for s in finished if s["kind"] == "submit"]

    if not finished:
        out.append({"question": "Before running anything, can you talk me through your approach and its complexity?",
                    "why": "No code has been run yet."})
    if facts.parse_error:
        out.append({"question": "Your code doesn't parse yet. Want to walk me through what you're aiming for?",
                    "why": f"Syntax error: {facts.parse_error}."})
    if last and last["verdict"] == "time_limit":
        slow = [r["label"] for r in last["results"] if r["verdict"] == "time_limit"]
        out.append({"question": "Some tests ran out of time. Where is the bottleneck, and what's the complexity now?",
                    "why": f"Time limit on: {', '.join(slow[:3])}. Code estimate: {facts.estimate}."})
    if last and last["verdict"] == "wrong_answer":
        wrong = [r["label"] for r in last["results"] if r["verdict"] == "wrong_answer"]
        out.append({"question": f"What should happen for this case: {wrong[0]}? How would you test it?",
                    "why": f"Wrong answer on: {', '.join(wrong[:3])}."})
    if last and last["verdict"] == "runtime_error":
        out.append({"question": "The program crashed. How would you find the cause, and what inputs could trigger it?",
                    "why": "Runtime error in the latest run."})
    if last and last["verdict"] == "memory_limit":
        out.append({"question": "It ran out of memory. What's using the most space, and can you reduce it?",
                    "why": "Memory limit exceeded in the latest run."})
    if facts.max_loop_depth >= 2 and not (last and last["verdict"] == "time_limit"):
        out.append({"question": "What's the time complexity of your nested loops? Would it scale to the largest input?",
                    "why": f"Loops nested {facts.max_loop_depth} deep; the problem expects {problem['expected_complexity'] or 'no set complexity'}."})
    if facts.recursion:
        out.append({"question": "What happens to your recursion on a very deep input? Could you make it iterative?",
                    "why": f"Recursive function: {', '.join(facts.recursion)}."})
    accepted = any(s["verdict"] == "accepted" and s["kind"] == "submit" for s in submits)
    if accepted:
        for q in problem.get("follow_ups", [])[:3]:
            out.append({"question": q, "why": "All tests pass, including hidden ones: time to go deeper."})
        if harder:
            h = harder[0]
            out.append({"question": f"Ready for a harder one? Suggested next problem: {h['title']} ({h['difficulty']}).",
                        "why": "Solved the current problem; this one shares skills with it.",
                        "next_problem_id": h["id"]})
    elif finished and not any(s["kind"] == "submit" for s in finished):
        out.append({"question": "The examples pass. What edge cases would you test before submitting?",
                    "why": "Only example tests have been run; hidden tests are still unknown."})
    if not out:
        out.append({"question": "How would you explain this solution to a teammate in two sentences?",
                    "why": "A general check of understanding."})
    return out[:6]


def _t(iso: str | None) -> datetime | None:
    return datetime.fromisoformat(iso) if iso else None


def _mins(a: datetime | None, b: datetime | None) -> str | None:
    if not a or not b:
        return None
    m = (b - a).total_seconds() / 60
    return f"{m:.0f} min" if m >= 1 else "under a minute"


def summary(interview: dict, problems: dict[str, dict], submissions: list[dict], notes: list[dict],
            facts: CodeFacts, snapshots: int) -> dict:
    """Evidence mapped to the rubric. Facts only: no scores and no hiring recommendation."""
    start = _t(interview.get("started_at"))
    done = [s for s in submissions if s["status"] in ("done", "failed")]
    runs = [s for s in done if s["kind"] in ("run", "custom")]
    submits = [s for s in done if s["kind"] == "submit"]
    custom = [s for s in done if s["kind"] == "custom"]
    first_run = _t(done[0]["queued_at"]) if done else None
    first_ok = next((s for s in submits if s["verdict"] == "accepted"), None)
    by_problem: dict[str, dict] = {}
    for s in submits:
        best = by_problem.get(s["problem_id"])
        if not best or (s["passed"] or 0) > (best["passed"] or 0):
            by_problem[s["problem_id"]] = s

    timeline = []
    if start:
        timeline.append(f"Started {start:%d %b %Y, %H:%M} UTC.")
    if first_run:
        timeline.append(f"First run {_mins(start, first_run)} in.")
    for s in submits:
        when = _mins(start, _t(s['queued_at'])) or "before the start"
        timeline.append(f"{when[0].upper() + when[1:]} in: submitted "
                        f"{problems.get(s['problem_id'], {}).get('title', s['problem_id'])} ({s['language']}), "
                        f"{s['passed']}/{s['total']} tests ({s['verdict'].replace('_', ' ')}).")
    if interview.get("ended_at"):
        timeline.append(f"Ended after {_mins(start, _t(interview['ended_at']))}.")

    solving = []
    for pid, s in by_problem.items():
        title = problems.get(pid, {}).get("title", pid)
        solving.append(f"{title}: best submission passed {s['passed']}/{s['total']} tests "
                       f"({'all hidden tests passed' if s['verdict'] == 'accepted' else s['verdict'].replace('_', ' ')}).")
    if first_ok:
        solving.append(f"First fully correct submission {_mins(start, _t(first_ok['queued_at']))} after starting.")
    if not submits:
        solving.append("No final submission was made.")
    solving.append(f"Final code, estimated complexity: {facts.estimate}"
                   f" (the problem expects {problems.get(interview['problem_id'], {}).get('expected_complexity') or 'no set complexity'}).")

    quality = [f"{facts.lines} lines, {facts.functions} function(s)."] + facts.notes[:4]
    testing = [f"{len(runs)} run(s) on examples or custom input before/between {len(submits)} submission(s)."]
    if custom:
        testing.append(f"Tried their own input {len(custom)} time(s).")
    fixes = [s for i, s in enumerate(submits[1:], 1) if (s["passed"] or 0) > (submits[i - 1]["passed"] or 0)]
    if fixes:
        testing.append(f"Improved a failing submission {len(fixes)} time(s).")
    errors = sorted({s["verdict"] for s in done if s["verdict"] not in ("accepted", None)})
    if errors:
        testing.append("Met and worked through: " + ", ".join(e.replace("_", " ") for e in errors) + ".")
    comm = [f"From your notes: “{n['text']}”" for n in notes if n["kind"] == "note"][:4] or \
        ["No notes were taken. The copilot can't judge communication: that's for you to assess."]

    return {
        "timeline": timeline,
        "rubric": [{"area": "Problem solving", "evidence": solving},
                   {"area": "Code quality", "evidence": quality},
                   {"area": "Testing and debugging", "evidence": testing},
                   {"area": "Communication", "evidence": comm}],
        "stats": {"runs": len(runs), "submissions": len(submits), "replay_snapshots": snapshots},
        "disclaimer": "This summary lists evidence only. It does not score the candidate or recommend a hiring "
                      "decision: the interviewer does.",
    }


# Anything that reads like a hiring verdict is removed from AI text before it reaches the interviewer.
VERDICT = re.compile(r"\b(hire|hired|hiring decision|do not hire|don't hire|no[- ]hire|(reject|decline)(ed)? (the )?(candidate|him|her|them)|"
                     r"recommend(ed|ation)?\s+(to\s+)?(hire|advance|reject|move forward|proceed)|strong (yes|no)|"
                     r"should (not )?(be )?(hired|advanced|moved forward|progress)|pass (him|her|them) to|"
                     r"(good|bad|great|poor) (fit|hire))\b", re.I)


def strip_verdicts(text: str) -> tuple[str, int]:
    """Remove sentences that recommend a hiring outcome. Returns (clean text, sentences removed)."""
    sentences = re.split(r"(?<=[.!?])\s+", text)
    kept = [s for s in sentences if not VERDICT.search(s)]
    return " ".join(kept).strip(), len(sentences) - len(kept)
