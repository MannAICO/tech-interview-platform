"""Interviewer-written problems: checked in the sandbox, private until they pass, usable in an interview."""

from tests.conftest import drain, new_interview

GOOD = "print(input()[::-1])"


def body(**kw):
    return {"title": "Reverse a string", "statement": "Print the input line reversed.", "difficulty": "easy",
            "examples": [{"input": "hello", "expected": "olleh"}],
            "hidden": [{"input": "racecar", "expected": "racecar", "label": "palindrome"}], **kw}


def test_good_solution_publishes_and_the_problem_works_in_an_interview(client, staff):
    p = client.post("/api/problems", headers=staff, json=body(solution={"language": "python", "code": GOOD})).json()
    assert p["ready"] is False
    assert p["id"] not in [x["id"] for x in client.get("/api/problems", headers=staff).json()]
    assert client.post("/api/interviews", headers=staff, json={"candidate_name": "X", "problem_id": p["id"]}).status_code == 404
    assert client.post(f"/api/problems/{p['id']}/publish", headers=staff).status_code == 409      # not checked yet
    drain()
    assert client.post(f"/api/problems/{p['id']}/publish", headers=staff).json()["ready"] is True
    iid, inv = new_interview(client, staff, p["id"])
    view = client.get(f"/api/candidate/{inv}").json()["problem"]
    assert view["hidden_count"] == 1 and "hidden_tests" not in view and "racecar" not in str(view)
    sub = client.post(f"/api/candidate/{inv}/run", json={"code": GOOD, "language": "python", "kind": "submit"}).json()
    drain()
    done = client.get(f"/api/candidate/{inv}/submissions/{sub['id']}").json()
    assert done["verdict"] == "accepted" and done["total"] == 2
    assert client.post(f"/api/interviews/{iid}/copilot/follow-ups", headers=staff).status_code == 200
    assert client.delete(f"/api/problems/{p['id']}", headers=staff).status_code == 409            # used: kept
    assert client.put(f"/api/problems/{p['id']}", headers=staff, json=body()).status_code == 409  # published: fixed


def test_wrong_test_is_caught_shown_and_can_be_fixed(client, staff):
    bad = body(hidden=[{"input": "abc", "expected": "abc", "label": "typo"}], solution={"language": "python", "code": GOOD})
    p = client.post("/api/problems", headers=staff, json=bad).json()
    drain()
    check = client.get(f"/api/submissions/{p['check_submission_id']}", headers=staff).json()
    assert check["verdict"] == "wrong_answer" and check["results"][1]["stdout"].strip() == "cba"
    assert client.post(f"/api/problems/{p['id']}/publish", headers=staff).status_code == 409
    bad["hidden"][0]["expected"] = "cba"
    client.put(f"/api/problems/{p['id']}", headers=staff, json=bad)
    drain()
    assert client.post(f"/api/problems/{p['id']}/publish", headers=staff).status_code == 200
    assert client.delete(f"/api/problems/{p['id']}", headers=staff).status_code == 200


def test_validation_and_built_in_problems_are_protected(client, staff):
    assert client.post("/api/problems", json=body()).status_code == 401
    assert client.post("/api/problems", headers=staff, json=body(examples=[])).status_code == 422
    assert client.post("/api/problems", headers=staff, json=body(title="x")).status_code == 422
    assert client.delete("/api/problems/two-sum", headers=staff).status_code == 404
    assert client.put("/api/problems/two-sum", headers=staff, json=body()).status_code == 404
    p = client.post("/api/problems", headers=staff, json=body()).json()                            # no solution: ready
    assert p["ready"] is True
    assert client.delete(f"/api/problems/{p['id']}", headers=staff).status_code == 200
