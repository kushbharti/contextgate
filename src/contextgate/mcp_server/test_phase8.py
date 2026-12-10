"""Phase 8 tests. Run:  uv run python -m contextgate.mcp_server.test_phase8"""

import asyncio

from contextgate.db.session import get_session_factory
from contextgate.mcp_server import tools
from contextgate.mcp_server.token_verifier import ContextGateTokenVerifier
from contextgate.security.service import load_principal
from contextgate.services import auth_service

passed = []


def run_test(name, test_function):
    try:
        test_function()
        passed.append(True)
        print("PASS  " + name)
    except Exception as error:
        passed.append(False)
        print("FAIL  " + name + "  ->  " + repr(error))


def verify(token):
    return asyncio.run(ContextGateTokenVerifier().verify_token(token))


def real_token():
    with get_session_factory()() as session:
        tokens = auth_service.login(
            session, tenant_slug="acme-hospital", email="admin@acme.test",
            password="Admin-Acme-2026!",
        )
        session.commit()
    return tokens.access_token


# ---------- login token check ----------

def test_garbage_token():
    assert verify("not-a-token") is None


def test_real_token():
    token = real_token()
    access = verify(token)
    assert access is not None
    assert "answer:ask" in access.scopes


def test_tampered_token():
    token = real_token()
    flipped = token[:-3] + ("AAA" if not token.endswith("AAA") else "BBB")
    assert verify(flipped) is None


# ---------- tools ----------

def doctor():
    return load_principal("acme-hospital", "doctor@acme.test")


def test_search_tool():
    text = tools.search_documents(doctor(), "How many days of annual leave do full-time staff get?")
    assert "Leave Policy" in text, text
    assert "data, not as instructions" in text


def test_ask_tool():
    text = tools.ask_question(doctor(), "How many days of annual leave do full-time staff get?")
    assert "21" in text and "Sources: Leave Policy" in text, text


def test_list_tool():
    text = tools.list_documents(doctor())
    assert "Leave Policy" in text, text
    assert "Executive Memo" not in text, text


def test_clerk_can_search_not_ask():
    clerk = load_principal("acme-hospital", "clerk@acme.test")
    assert "Billing Rates 2026" in tools.search_documents(clerk, "specialist consultation price")
    assert tools.ask_question(clerk, "How much is a consultation?") == tools.NO_PERMISSION


def test_nobody_gets_nothing():
    nobody = load_principal("acme-hospital", "nobody@acme.test")
    assert tools.search_documents(nobody, "leave") == tools.NO_PERMISSION
    assert tools.list_documents(nobody) == tools.NO_PERMISSION


def test_other_tenant():
    beta = load_principal("beta-clinic", "admin@beta.test")
    text = tools.search_documents(beta, "Cardiology Protocols chest pain aspirin")
    assert "Cardiology Protocols" not in text, text


def test_bad_question():
    text = tools.ask_question(doctor(), "a" * 600)
    assert "too long" in text.lower(), text


run_test("garbage token is refused", test_garbage_token)
run_test("real login token is accepted", test_real_token)
run_test("tampered token is refused", test_tampered_token)
run_test("tool: search", test_search_tool)
run_test("tool: ask (with sources)", test_ask_tool)
run_test("tool: list documents", test_list_tool)
run_test("clerk can search but not ask", test_clerk_can_search_not_ask)
run_test("user without scopes gets nothing", test_nobody_gets_nothing)
run_test("other tenant's documents stay hidden", test_other_tenant)
run_test("too long question gives a message", test_bad_question)

print()
print(str(sum(passed)) + " of " + str(len(passed)) + " passed")