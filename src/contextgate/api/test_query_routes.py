"""Tests for /search, /ask and the web page.
Run:  uv run python -m contextgate.api.test_query_routes
"""

from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import text

from contextgate.api.main import create_app
from contextgate.db.session import get_admin_session_factory

client = TestClient(create_app())

ADMIN = {"tenant_slug": "acme-hospital", "email": "admin@acme.test", "password": "Admin-Acme-2026!"}
CLERK_EMAIL = "invite-test-" + uuid4().hex[:8] + "@acme.test"
CLERK_PASSWORD = "Clerk-Pass-2026!"

passed = []


def run_test(name, test_function):
    try:
        test_function()
        passed.append(True)
        print("PASS  " + name)
    except Exception as error:
        passed.append(False)
        print("FAIL  " + name + "  ->  " + repr(error))


def login(body):
    response = client.post("/auth/login", json=body)
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def cleanup():
    with get_admin_session_factory()() as admin:
        admin.execute(text("DELETE FROM users WHERE email LIKE 'invite-test-%'"))
        admin.execute(text("DELETE FROM user_invitations WHERE email LIKE 'invite-test-%'"))
        admin.commit()


def make_clerk_headers():
    admin_headers = login(ADMIN)
    invitation = client.post(
        "/users/invitations", headers=admin_headers,
        json={"email": CLERK_EMAIL, "role": "billing_clerk", "full_name": "Test Clerk"},
    )
    assert invitation.status_code == 201, invitation.text
    accepted = client.post(
        "/auth/accept-invite",
        json={"token": invitation.json()["invitation_token"], "password": CLERK_PASSWORD},
    )
    assert accepted.status_code == 200, accepted.text
    return login({"tenant_slug": "acme-hospital", "email": CLERK_EMAIL, "password": CLERK_PASSWORD})


def test_page_is_served():
    response = client.get("/app/")
    assert response.status_code == 200
    assert "ContextGate" in response.text


def test_no_token_is_refused():
    assert client.post("/search", json={"query": "leave"}).status_code in (401, 403)
    assert client.post("/ask", json={"question": "leave"}).status_code in (401, 403)


def test_search_works():
    response = client.post("/search", headers=login(ADMIN), json={"query": "annual leave policy"})
    assert response.status_code == 200, response.text
    results = response.json()["results"]
    assert len(results) > 0
    assert "document_title" in results[0] and "content" in results[0]


def test_empty_question_is_refused():
    response = client.post("/ask", headers=login(ADMIN), json={"question": ""})
    assert response.status_code == 422


def test_ask_gives_answer_and_sources():
    response = client.post(
        "/ask", headers=login(ADMIN),
        json={"question": "How many days of annual leave do employees get?"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["found"] is True, body
    assert len(body["sources"]) > 0
    print("      answer:", body["answer"][:120].replace("\n", " "))


def test_clerk_can_search_but_not_ask():
    clerk = make_clerk_headers()
    assert client.post("/search", headers=clerk, json={"query": "billing"}).status_code == 200
    assert client.post("/ask", headers=clerk, json={"question": "billing"}).status_code == 403


cleanup()
run_test("web page is served at /app/", test_page_is_served)
run_test("no token is refused", test_no_token_is_refused)
run_test("search returns results", test_search_works)
run_test("empty question is refused", test_empty_question_is_refused)
run_test("ask returns an answer with sources", test_ask_gives_answer_and_sources)
run_test("billing clerk can search but not ask", test_clerk_can_search_but_not_ask)
cleanup()

print()
print(str(sum(passed)) + " of " + str(len(passed)) + " passed")