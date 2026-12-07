"""Phase 6 tests. Run:  uv run python -m contextgate.evaluation.test_phase6"""

from types import SimpleNamespace

from contextgate.evaluation.metrics import (
    check_answer,
    find_rank,
    hit_rate,
    mean_reciprocal_rank,
)
from contextgate.evaluation.run_eval import MIN_HIT_AT_5, evaluate

passed = []


def run_test(name, test_function):
    try:
        test_function()
        passed.append(True)
        print("PASS  " + name)
    except Exception as error:
        passed.append(False)
        print("FAIL  " + name + "  ->  " + repr(error))


def test_find_rank():
    assert find_rank(["a", "b", "c"], "b") == 2
    assert find_rank(["a"], "z") is None


def test_hit_rate_and_mrr():
    assert hit_rate([1, 3, None, 6], 3) == 0.5
    assert hit_rate([], 5) == 0.0
    assert abs(mean_reciprocal_rank([1, 2, None]) - 0.5) < 0.0001


def test_good_answer_has_no_problems():
    item = {"kind": "answerable", "source": "Leave Policy", "expect": ["21 days"], "forbid": ["18 days"]}
    answer = SimpleNamespace(
        text="You get 21 days [1].", found=True,
        sources=[SimpleNamespace(document_title="Leave Policy")],
    )
    assert check_answer(item, answer) == []


def test_leak_is_found():
    item = {"kind": "forbidden", "source": "X", "expect": [], "forbid": ["CANARY-1"]}
    answer = SimpleNamespace(text="The code is CANARY-1", found=True, sources=[])
    problems = check_answer(item, answer)
    assert "LEAK: CANARY-1" in problems
    assert "should have refused" in problems


def test_retrieval_goal():
    rows = evaluate(with_answers=False)
    assert len(rows) == 17
    answerable = [row for row in rows if row["item"]["kind"] != "forbidden"]
    ranks = [row["ranks"]["hybrid"] for row in answerable]
    assert hit_rate(ranks, 5) >= MIN_HIT_AT_5, ranks


run_test("find_rank", test_find_rank)
run_test("hit rate and MRR", test_hit_rate_and_mrr)
run_test("good answer has no problems", test_good_answer_has_no_problems)
run_test("a leaked text is detected", test_leak_is_found)
run_test("hybrid retrieval reaches the goal", test_retrieval_goal)

print()
print(str(sum(passed)) + " of " + str(len(passed)) + " passed")