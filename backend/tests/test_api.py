"""The API end to end: sign-in, privacy between interviewer and candidate, the live room, limits, decisions."""

from tests.conftest import drain, login, new_interview

SLOW = open("app/problems/solutions/two-sum.slow.py").read()
FAST = open("app/problems/solutions/two-sum.py").read()


def test_login_and_roles(client):
    assert client.post("/api/auth/login", json={"email": "interviewer@demo.dev", "password": "wrong"}).status_code == 401
    assert client.get("/api/interviews").status_code == 401
    staff, _ = login(client)
    assert client.get("/api/auth/me", headers=staff).json()["role"] == "interviewer"


def test_candidate_never_sees_hidden_tests_or_notes(client, staff):
    iid, inv = new_interview(client, staff)
    view = client.get(f"/api/candidate/{inv}").json()
    assert view["problem"]["hidden_count"] == 6 and "hidden_labels" not in view["problem"]
    assert "follow_ups" not in view["problem"] and "expected_complexity" not in view["problem"]
    assert len(view["problem"]["examples"]) == 3
    client.post(f"/api/interviews/{iid}/notes", headers=staff, json={"text": "private thought", "kind": "note"})
    client.post(f"/api/interviews/{iid}/notes", headers=staff, json={"text": "Take your time", "kind": "message"})
    msgs = client.get(f"/api/candidate/{inv}").json()["messages"]
    assert [m["text"] for m in msgs] == ["Take your time"]
    r = client.post(f"/api/candidate/{inv}/run", json={"code": SLOW, "language": "python", "kind": "submit"})
    assert r.status_code == 200
    drain()
    sub = client.get(f"/api/candidate/{inv}/submissions/{r.json()['id']}").json()
    assert sub["verdict"] == "time_limit" and sub["passed"] == 7 and "code" not in sub
    hidden = [x for x in sub["results"] if x["hidden"]]
    assert all(set(x) == {"index", "verdict", "time_ms", "hidden", "label"} for x in hidden)
    assert hidden[0]["label"] == "Hidden test 1"
    full = client.get(f"/api/submissions/{r.json()['id']}", headers=staff).json()
    assert any("large input" in x["label"] for x in full["results"]) and full["code"] == SLOW


def test_live_room_streams_code_and_results(client, staff):
    _, token = login(client)
    iid, inv = new_interview(client, staff)
    with client.websocket_connect(f"/ws/interviews/{iid}?token={token}") as wi, \
            client.websocket_connect(f"/ws/interviews/{iid}?invite={inv}") as wc:
        assert wi.receive_json()["type"] == "presence"
        assert wi.receive_json()["type"] == "code"
        wc.send_json({"type": "code", "code": FAST, "language": "python"})
        seen = [wi.receive_json() for _ in range(3)]          # candidate joined, clock started, code
        assert any(m["type"] == "code" and m["code"] == FAST for m in seen)
        assert any(m["type"] == "status" and m["status"] == "live" and m["ends_at"] for m in seen)
        client.post(f"/api/candidate/{inv}/run", json={"code": FAST, "language": "python", "kind": "run"})
        drain()

        def done(ws):
            while True:
                m = ws.receive_json()
                if m["type"] == "submission" and m["submission"]["status"] == "done":
                    return m["submission"]
        mine = done(wi)
        assert mine["verdict"] == "accepted" and mine["code"] == FAST
        theirs = done(wc)
        assert theirs["passed"] == 3 and "code" not in theirs
    detail = client.get(f"/api/interviews/{iid}", headers=staff).json()
    assert detail["status"] == "live" and detail["code"] == FAST


def test_bad_invite_and_wrong_room_are_refused(client, staff):
    assert client.get("/api/candidate/not-a-token").status_code == 404
    iid, inv = new_interview(client, staff)
    other, _ = new_interview(client, staff)
    try:
        with client.websocket_connect(f"/ws/interviews/{other}?invite={inv}") as ws:
            ws.receive_json()
        assert False, "should have been closed"
    except Exception:
        pass


def test_run_limits(client, staff):
    _, inv = new_interview(client, staff)
    for _ in range(3):
        assert client.post(f"/api/candidate/{inv}/run", json={"code": "print(1)", "language": "python"}).status_code == 200
    r = client.post(f"/api/candidate/{inv}/run", json={"code": "print(1)", "language": "python"})
    assert r.status_code == 429
    assert client.post(f"/api/candidate/{inv}/run", json={"code": "x", "language": "cobol"}).status_code == 422
    drain()


def test_other_interviewers_cannot_see_an_interview(client, staff):
    iid, _ = new_interview(client, staff)
    admin, _ = login(client, "admin@demo.dev")
    assert client.get(f"/api/interviews/{iid}", headers=admin).status_code == 200      # admins can
    from app.db.models import User
    from app.db.session import session_scope
    from app.security.auth import hash_password
    with session_scope() as db:
        if not db.get(User, "USR-T99"):
            db.add(User(id="USR-T99", name="Other", email="other@demo.dev", role="interviewer",
                        password_hash=hash_password("demo1234")))
    other, _ = login(client, "other@demo.dev")
    assert client.get(f"/api/interviews/{iid}", headers=other).status_code == 404


def test_ending_switching_and_decision(client, staff):
    iid, inv = new_interview(client, staff)
    client.post(f"/api/interviews/{iid}/start", headers=staff)
    r = client.post(f"/api/interviews/{iid}/problem", headers=staff, json={"problem_id": "valid-parentheses"})
    assert r.json()["problem"]["id"] == "valid-parentheses"
    assert client.get(f"/api/candidate/{inv}").json()["problem"]["id"] == "valid-parentheses"
    scores = {"Problem solving": 3, "Code quality": 3, "Testing and debugging": 2, "Communication": 3}
    assert client.put(f"/api/interviews/{iid}/evaluation", headers=staff,
                      json={"scores": scores, "decision": "yes"}).status_code == 409     # not ended yet
    client.post(f"/api/interviews/{iid}/end", headers=staff)
    assert client.get(f"/api/candidate/{inv}").status_code == 410
    assert client.put(f"/api/interviews/{iid}/evaluation", headers=staff,
                      json={"scores": {"Problem solving": 9}, "decision": "yes"}).status_code == 422
    ev = client.put(f"/api/interviews/{iid}/evaluation", headers=staff, json={"scores": scores, "decision": "yes"}).json()
    assert ev["decision"] == "yes" and ev["decided_by"] == "Ira Interviewer"
    replay = client.get(f"/api/interviews/{iid}/replay", headers=staff).json()
    assert {s["problem_id"] for s in replay["snapshots"]} == {"two-sum", "valid-parentheses"}


def test_system_page(client, staff):
    s = client.get("/api/system", headers=staff).json()
    assert s["sandbox"]["ready"] is True and "p95" in s["run_ms"]
