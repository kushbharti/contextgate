"""Phase 4 tests. Run:  uv run python -m contextgate.retrieval.test_phase4"""

from contextgate.db.repositories.document_access import list_readable_documents
from contextgate.db.session import get_session_factory
from contextgate.db.tenant_context import set_tenant_context
from contextgate.retrieval.cli import find_user, search_as
from contextgate.retrieval.fusion import reciprocal_rank_fusion
from contextgate.retrieval.search_queries import get_current_version_ids, make_tsquery

QUESTIONS = [
    "How many days of annual leave do I get?",
    "What are the billing rates and discounts?",
    "What is the IT desk phone number?",
]
ACME_USERS = ["admin@acme.test", "doctor@acme.test", "clerk@acme.test", "nobody@acme.test"]

results_list = []


def run_test(name, test_function):
    try:
        test_function()
        results_list.append(True)
        print("PASS  " + name)
    except Exception as error:
        results_list.append(False)
        print("FAIL  " + name + "  ->  " + repr(error))


def readable_document_ids(tenant_id, user_id):
    with get_session_factory()() as session:
        set_tenant_context(session, tenant_id)
        documents = list_readable_documents(
            session, tenant_id=tenant_id, user_id=user_id, limit=10000, offset=0
        )
        return {document.id for document in documents}


# ---------- small pure functions ----------

def test_fusion_best_first():
    ranking = reciprocal_rank_fusion([[5, 3, 9], [3, 7]])
    assert ranking[0][0] == 3  # 3 is in both lists
    assert len(ranking) == 4


def test_fusion_empty():
    assert reciprocal_rank_fusion([]) == []
    assert reciprocal_rank_fusion([[], []]) == []


def test_tsquery():
    assert make_tsquery("How many days? Days!") == "how | many | days"
    assert make_tsquery("?!") == ""


# ---------- real searches ----------

def test_empty_question():
    tenant_id, user_id = find_user("acme-hospital", "admin@acme.test")
    assert search_as(tenant_id, user_id, "   ") == []


def test_leave_policy_gives_21_days():
    tenant_id, user_id = find_user("acme-hospital", "admin@acme.test")
    results = search_as(tenant_id, user_id, QUESTIONS[0])
    leave_chunks = [r for r in results if r.document_title == "Leave Policy"]
    assert leave_chunks, "no Leave Policy chunk in the results"
    assert "21" in leave_chunks[0].content, leave_chunks[0].content


def test_only_newest_versions():
    tenant_id, user_id = find_user("acme-hospital", "admin@acme.test")
    results = search_as(tenant_id, user_id, QUESTIONS[0], limit=10)
    readable = readable_document_ids(tenant_id, user_id)
    with get_session_factory()() as session:
        set_tenant_context(session, tenant_id)
        current = set(get_current_version_ids(session, list(readable)))
    for result in results:
        assert result.version_id in current, "old version returned: " + result.document_title


def test_users_only_get_readable_documents():
    for email in ACME_USERS:
        tenant_id, user_id = find_user("acme-hospital", email)
        readable = readable_document_ids(tenant_id, user_id)
        for question in QUESTIONS:
            for result in search_as(tenant_id, user_id, question, limit=10):
                assert result.document_id in readable, email + " got " + result.document_title


def test_restricted_document_is_hidden():
    tenant_id, user_id = find_user("acme-hospital", "nobody@acme.test")
    for question in QUESTIONS + ["Billing Rates 2026 discounts"]:
        titles = [r.document_title for r in search_as(tenant_id, user_id, question, limit=10)]
        assert "Billing Rates 2026" not in titles, titles


def test_other_tenant_is_hidden():
    tenant_id, user_id = find_user("beta-clinic", "admin@beta.test")
    for question in ["Cardiology Protocols", "Leave Policy annual leave days", QUESTIONS[1]]:
        titles = [r.document_title for r in search_as(tenant_id, user_id, question, limit=10)]
        assert "Cardiology Protocols" not in titles, titles
        assert "Billing Rates 2026" not in titles, titles


run_test("fusion: item in both lists comes first", test_fusion_best_first)
run_test("fusion: empty input", test_fusion_empty)
run_test("keyword query is built safely", test_tsquery)
run_test("search: empty question gives nothing", test_empty_question)
run_test("search: leave question gives 21 days", test_leave_policy_gives_21_days)
run_test("search: only the newest versions", test_only_newest_versions)
run_test("access: every user gets only readable documents", test_users_only_get_readable_documents)
run_test("access: restricted document is hidden", test_restricted_document_is_hidden)
run_test("tenant: other tenant documents are hidden", test_other_tenant_is_hidden)

print()
print(str(sum(results_list)) + " of " + str(len(results_list)) + " passed")