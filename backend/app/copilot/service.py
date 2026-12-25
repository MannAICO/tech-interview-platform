"""The copilot's three jobs, each with an offline version and an optional LLM version:

1. plan       a job description -> which problems to ask and what to focus on
2. follow_ups the candidate's code and results so far -> questions to ask next
3. summary    the finished interview -> evidence grouped by rubric area (no scores, no verdict)
"""

from __future__ import annotations

import logging

from ..config import settings
from . import llm, offline
from .analysis import analyze

log = logging.getLogger("copilot")


def _clean(obj, removed: list[int]):
    """Apply the verdict filter to every string in an LLM answer."""
    if isinstance(obj, str):
        text, n = offline.strip_verdicts(obj)
        removed[0] += n
        return text
    if isinstance(obj, list):
        return [c for c in (_clean(x, removed) for x in obj) if c not in ("", None)]
    if isinstance(obj, dict):
        return {k: _clean(v, removed) for k, v in obj.items()}
    return obj


def plan(job_description: str, problems: list[dict]) -> dict:
    base = offline.plan(job_description, problems)
    if settings.llm_mode != "openai":
        return {**base, "mode": "offline"}
    try:
        ids = {p["id"] for p in problems}
        out = llm.ask("Pick 2-3 problems from the bank for this job and say what to focus on.",
                      {"job_description": job_description[:6000],
                       "bank": [{k: p[k] for k in ("id", "title", "difficulty", "tags")} for p in problems]},
                      '{"level": "junior|mid|senior", "problems": [{"problem_id": str, "why": [str]}], '
                      '"focus_areas": [str], "duration_min": int, "rubric_emphasis": str}')
        removed = [0]
        out = _clean(out, removed)
        picks = [p for p in out.get("problems", []) if p.get("problem_id") in ids][:3]
        if not picks:
            raise ValueError("no valid problems chosen")
        titles = {p["id"]: p for p in problems}
        for p in picks:
            p.update(title=titles[p["problem_id"]]["title"], difficulty=titles[p["problem_id"]]["difficulty"])
        return {**base, **{k: out[k] for k in ("level", "focus_areas", "rubric_emphasis") if out.get(k)},
                "problems": picks, "mode": "openai", "guard_removed": removed[0]}
    except Exception as e:
        log.warning("LLM plan failed, using offline: %s", e)
        return {**base, "mode": "offline (OpenAI unavailable)"}


def follow_ups(problem: dict, code: str, language: str, submissions: list[dict], harder: list[dict]) -> dict:
    facts = analyze(code, language)
    base = offline.follow_ups(problem, facts, submissions, harder)
    result = {"analysis": facts.to_dict(), "suggestions": base, "mode": "offline"}
    if settings.llm_mode != "openai":
        return result
    try:
        brief = [{k: s.get(k) for k in ("kind", "verdict", "passed", "total")} |
                 {"failed": [r["label"] for r in s.get("results", []) if r["verdict"] != "accepted"][:5]}
                 for s in submissions[-5:]]
        out = llm.ask("Suggest up to 5 follow-up questions for the interviewer to ask next, each with the evidence.",
                      {"problem": {k: problem.get(k) for k in ("title", "statement_md", "expected_complexity",
                                                               "follow_ups")},
                       "code": code[:8000], "language": language, "code_analysis": facts.to_dict(),
                       "recent_results": brief, "rule_based_suggestions": base},
                      '{"suggestions": [{"question": str, "why": str}]}')
        removed = [0]
        sugg = [s for s in _clean(out, removed).get("suggestions", []) if s.get("question")][:5]
        if not sugg:
            raise ValueError("empty answer")
        # keep the offline "next problem" suggestion: it links to a real problem in the bank
        sugg += [s for s in base if s.get("next_problem_id")]
        return {**result, "suggestions": sugg, "mode": "openai", "guard_removed": removed[0]}
    except Exception as e:
        log.warning("LLM follow-ups failed, using offline: %s", e)
        return {**result, "mode": "offline (OpenAI unavailable)"}


def summary(interview: dict, problems: dict[str, dict], submissions: list[dict], notes: list[dict], code: str,
            language: str, snapshots: int) -> dict:
    facts = analyze(code, language)
    base = offline.summary(interview, problems, submissions, notes, facts, snapshots)
    if settings.llm_mode != "openai":
        return {**base, "mode": "offline"}
    try:
        out = llm.ask("Write a short evidence summary for each rubric area, using only these facts. "
                      "Do not score and do not recommend any decision.",
                      {"evidence": base["rubric"], "timeline": base["timeline"], "final_code": code[:8000]},
                      '{"rubric": [{"area": str, "evidence": [str]}]}')
        removed = [0]
        areas = {a["area"] for a in base["rubric"]}
        rubric = [a for a in _clean(out, removed).get("rubric", []) if a.get("area") in areas and a.get("evidence")]
        if len(rubric) != len(areas):
            raise ValueError("incomplete rubric")
        return {**base, "rubric": rubric, "mode": "openai", "guard_removed": removed[0]}
    except Exception as e:
        log.warning("LLM summary failed, using offline: %s", e)
        return {**base, "mode": "offline (OpenAI unavailable)"}
