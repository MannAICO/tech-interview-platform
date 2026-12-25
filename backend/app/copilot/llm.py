"""The copilot with an LLM (OpenAI). It gets the same facts as the offline copilot and must stay within them.

Guard rails:
- it may only choose problems that exist in the bank (anything else is dropped)
- every sentence that reads like a hiring verdict is removed before the interviewer sees it
- on any error, the offline copilot answers instead
"""

from __future__ import annotations

import json

from ..config import settings

SYSTEM = (
    "You assist a human interviewer during a live technical interview. You suggest questions and organise evidence. "
    "You NEVER recommend hiring, rejecting, advancing or scoring the candidate, and never comment on personal "
    "traits. Use only the facts you are given; do not invent test results. Reply with JSON only.")


def _client():
    from openai import OpenAI
    return OpenAI(api_key=settings.openai_api_key, base_url=settings.openai_base_url, timeout=30, max_retries=1)


def ask(task: str, facts: dict, shape: str) -> dict:
    resp = _client().chat.completions.create(
        model=settings.openai_model, temperature=0.2, response_format={"type": "json_object"},
        messages=[{"role": "system", "content": SYSTEM},
                  {"role": "user", "content": f"{task}\n\nFacts (JSON):\n{json.dumps(facts, default=str)[:24000]}\n\n"
                                              f"Reply as JSON with this shape: {shape}"}])
    return json.loads(resp.choices[0].message.content)
