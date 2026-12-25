"""The candidate's feedback report: drafted from results, private until shared, never leaks staff-only details."""

from pathlib import Path

from tests.conftest import drain, new_interview

SOLUTIONS = Path(__file__).resolve().parents[1] / "app" / "problems" / "solutions"
NAMES = ("message", "went_well", "improve", "learn")


def submit(client, inv, code, kind="submit"):
    r = client.post(f"/api/candidate/{inv}/run", json={"code": code, "language": "python", "kind": kind})
    assert r.status_code == 200, r.text
    drain()


def test_report_is_drafted_edited_shared_and_taken_back(client, staff):
    iid, inv = new_interview(client, staff)
    assert client.get(f"/api/interviews/{iid}/feedback", headers=staff).status_code == 409       # still running
    submit(client, inv, "print(1)")
    client.post(f"/api/interviews/{iid}/notes", headers=staff, json={"text": "PRIVATE-NOTE", "kind": "note"})
    detail = client.get(f"/api/interviews/{iid}", headers=staff).json()
    client.post(f"/api/interviews/{iid}/end", headers=staff)
    client.put(f"/api/interviews/{iid}/evaluation", headers=staff, json={
        "scores": {a: 1 for a in ("Problem solving", "Code quality", "Testing and debugging", "Communication")},
        "decision": "strong_no", "comment": "PRIVATE-COMMENT"})
    fb = client.get(f"/api/interviews/{iid}/feedback", headers=staff).json()
    assert not fb["saved"] and any("wrong answer" in x for x in fb["content"]["improve"]) and fb["content"]["learn"]
    text = str(fb["content"])
    assert "PRIVATE" not in text and "strong" not in text
    assert not any(label in text for label in detail["problem"]["hidden_labels"])

    url = f"/api/candidate/{inv}/feedback"
    assert client.get(url).json()["ready"] is False
    body = {k: fb["content"][k] for k in NAMES}
    client.put(f"/api/interviews/{iid}/feedback", headers=staff, json=body)                       # saved, not shared
    assert client.get(url).json() == {"ready": False, "title": "Technical interview", "content": None}
    body["went_well"] = ["You explained your idea clearly.", "  "]
    assert client.put(f"/api/interviews/{iid}/feedback", headers=staff, json={**body, "share": True}).json()["shared_at"]
    seen = client.get(url).json()
    assert seen["ready"] and seen["content"]["went_well"] == ["You explained your idea clearly."]
    client.put(f"/api/interviews/{iid}/feedback", headers=staff, json=body)
    assert client.get(url).json()["ready"] is False


def test_draft_matches_what_really_happened(client, staff):
    iid, inv = new_interview(client, staff)
    submit(client, inv, "print(1)")
    submit(client, inv, (SOLUTIONS / "two-sum.py").read_text())
    client.post(f"/api/interviews/{iid}/end", headers=staff)
    c = client.get(f"/api/interviews/{iid}/feedback", headers=staff).json()["content"]
    assert any("all 9 tests" in x for x in c["went_well"]) and any("improved" in x for x in c["went_well"])
    assert not any("wrong answer" in x for x in c["improve"])

    iid, inv = new_interview(client, staff)
    submit(client, inv, (SOLUTIONS / "two-sum.slow.py").read_text())
    client.post(f"/api/interviews/{iid}/end", headers=staff)
    c = client.get(f"/api/interviews/{iid}/feedback", headers=staff).json()["content"]
    assert any("too slow" in x for x in c["improve"]) and any("Big O" in x for x in c["learn"])

    iid, inv = new_interview(client, staff)                                                        # nothing was run
    client.post(f"/api/interviews/{iid}/end", headers=staff)
    c = client.get(f"/api/interviews/{iid}/feedback", headers=staff).json()["content"]
    assert c["went_well"] == [] and "No code was run" in c["improve"][0]


def test_feedback_needs_the_right_person_and_some_content(client, staff):
    iid, inv = new_interview(client, staff)
    assert client.get(f"/api/candidate/{inv}/feedback").status_code == 404                          # not finished
    assert client.get("/api/candidate/not-a-link/feedback").status_code == 404
    client.post(f"/api/interviews/{iid}/end", headers=staff)
    assert client.get(f"/api/interviews/{iid}/feedback").status_code == 401
    assert client.put(f"/api/interviews/{iid}/feedback", json={"share": True}).status_code == 401
    assert client.put(f"/api/interviews/{iid}/feedback", headers=staff, json={"share": True}).status_code == 422


def test_same_code_is_never_called_an_improvement(client, staff):
    from app.db.models import Submission
    from app.db.session import session_scope
    iid, inv = new_interview(client, staff)
    code = (SOLUTIONS / "two-sum.py").read_text()
    submit(client, inv, code)
    submit(client, inv, code)
    with session_scope() as db:                       # as if the first run had failed because of the platform
        first = db.query(Submission).filter_by(interview_id=iid).order_by(Submission.id).first()
        first.passed, first.verdict = 0, "runtime_error"
    client.post(f"/api/interviews/{iid}/end", headers=staff)
    c = client.get(f"/api/interviews/{iid}/feedback", headers=staff).json()["content"]
    assert not any("improved" in x for x in c["went_well"])
