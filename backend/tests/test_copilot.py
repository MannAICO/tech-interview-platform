"""The copilot: grounded suggestions, evidence-only summaries, and no hiring verdicts, even from the LLM."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from app.copilot import offline, service
from app.copilot.analysis import analyze
from tests.conftest import drain, new_interview

SLOW = open("app/problems/solutions/two-sum.slow.py").read()
FAST = open("app/problems/solutions/two-sum.py").read()


def test_analysis_estimates():
    assert analyze(FAST, "python").estimate == "likely O(n)"
    assert "O(n^2)" in analyze(SLOW, "python").estimate
    assert analyze("for x in data[1:]:\n    pass", "python").slicing_in_loop is False     # slice in the header
    assert analyze("for d in ((0,1),(1,0)):\n    pass", "python").max_loop_depth == 0     # constant-size loop
    assert analyze("def f(:", "python").parse_error


def test_plan_picks_from_the_bank_by_job(client, staff):
    p = client.post("/api/copilot/plan", headers=staff, json={
        "job_description": "Junior developer, maps and routing team, graph algorithms, geospatial data."}).json()
    assert p["level"] == "junior" and p["problems"][0]["problem_id"] == "number-of-islands"


def test_follow_ups_follow_the_evidence(client, staff):
    iid, inv = new_interview(client, staff)
    fu = client.post(f"/api/interviews/{iid}/copilot/follow-ups", headers=staff).json()
    assert "approach" in fu["suggestions"][0]["question"]                    # nothing run yet
    client.post(f"/api/candidate/{inv}/run", json={"code": SLOW, "language": "python", "kind": "submit"})
    drain()
    client.put  # noqa
    fu = client.post(f"/api/interviews/{iid}/copilot/follow-ups", headers=staff).json()
    assert "bottleneck" in fu["suggestions"][0]["question"] and "large input" in fu["suggestions"][0]["why"]
    client.post(f"/api/candidate/{inv}/run", json={"code": FAST, "language": "python", "kind": "submit"})
    drain()
    fu = client.post(f"/api/interviews/{iid}/copilot/follow-ups", headers=staff).json()
    assert any(s.get("next_problem_id") for s in fu["suggestions"])


def test_summary_is_evidence_only(client, staff):
    iid, inv = new_interview(client, staff)
    client.post(f"/api/candidate/{inv}/run", json={"code": FAST, "language": "python", "kind": "submit"})
    drain()
    client.post(f"/api/interviews/{iid}/end", headers=staff)
    s = client.post(f"/api/interviews/{iid}/copilot/summary", headers=staff).json()
    assert [a["area"] for a in s["rubric"]] == offline.RUBRIC
    text = json.dumps(s).lower()
    assert "9/9" in text and "score" not in json.dumps(s["rubric"]).lower()
    assert all(not offline.VERDICT.search(e) for a in s["rubric"] for e in a["evidence"])


def test_verdict_filter():
    assert offline.strip_verdicts("Solved quickly. I recommend we hire them.")[1] == 1
    assert offline.strip_verdicts("Not a good fit for us.")[1] == 1
    assert offline.strip_verdicts("Rejected the brute force idea early.")[1] == 0


class FakeOpenAI(BaseHTTPRequestHandler):
    reply: dict = {}

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        body = json.dumps({"id": "x", "object": "chat.completion", "created": 0, "model": "fake",
                           "choices": [{"index": 0, "finish_reason": "stop",
                                        "message": {"role": "assistant", "content": json.dumps(FakeOpenAI.reply)}}],
                           "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def test_llm_answers_are_guarded(monkeypatch):
    srv = HTTPServer(("127.0.0.1", 0), FakeOpenAI)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(service.settings, "openai_api_key", "sk-test")
    monkeypatch.setattr(service.settings, "openai_base_url", f"http://127.0.0.1:{srv.server_port}/v1")
    problems = [{"id": "two-sum", "title": "Two Sum", "difficulty": "easy", "tags": ["hash-map"]}]
    # an invented problem is dropped; a verdict sentence is removed
    FakeOpenAI.reply = {"level": "mid", "problems": [{"problem_id": "made-up", "why": ["x"]},
                                                     {"problem_id": "two-sum", "why": ["Good warm-up. Hire if solved."]}],
                        "focus_areas": ["hash maps"], "rubric_emphasis": "clarity"}
    out = service.plan("Backend role using caches and lookups heavily", problems)
    assert out["mode"] == "openai" and [p["problem_id"] for p in out["problems"]] == ["two-sum"]
    assert out["problems"][0]["why"] == ["Good warm-up."] and out["guard_removed"] == 1
    # an unusable answer falls back to the offline copilot
    FakeOpenAI.reply = {"problems": [{"problem_id": "nope"}]}
    assert service.plan("Backend role using caches and lookups heavily", problems)["mode"].startswith("offline")
    srv.shutdown()
