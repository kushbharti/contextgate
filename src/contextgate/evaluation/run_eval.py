"""How to use:
  uv run python -m contextgate.evaluation.run_eval                   (full report)
  uv run python -m contextgate.evaluation.run_eval --retrieval-only  (no answers, no Groq calls)
"""

import sys
from pathlib import Path

from contextgate.corpus.questions import QUESTIONS
from contextgate.db.repositories.document_access import list_readable_documents
from contextgate.db.session import get_session_factory
from contextgate.db.tenant_context import set_tenant_context
from contextgate.embeddings.jina import embed_query
from contextgate.evaluation.metrics import (
    check_answer,
    find_rank,
    hit_rate,
    mean_reciprocal_rank,
)
from contextgate.generation.cli import ask_as
from contextgate.indexing.store import vector_to_text
from contextgate.retrieval.cli import find_user
from contextgate.retrieval.fusion import reciprocal_rank_fusion
from contextgate.retrieval.search_queries import (
    get_current_version_ids,
    keyword_search,
    vector_search,
)

REPORT_FILE = Path("data/eval/report.md")
MIN_HIT_AT_5 = 0.9  # hybrid search must find the right document in the top 5 for 90% of questions
MIN_ANSWER_SCORE = 0.9  # and 90% of answers must be fully correct
MODES = ["vector", "keyword", "hybrid"]


def get_titles_by_mode(item):
    """Run the three kinds of search and return the document titles, best first."""
    tenant_id, user_id = find_user(item["tenant"], item["asker"])
    with get_session_factory()() as session:
        set_tenant_context(session, tenant_id)
        documents = list_readable_documents(
            session, tenant_id=tenant_id, user_id=user_id, limit=10000, offset=0
        )
        version_ids = get_current_version_ids(session, [d.id for d in documents])
        if not version_ids:
            return {"vector": [], "keyword": [], "hybrid": []}

        vector_text = vector_to_text(embed_query(item["question"]))
        by_meaning = vector_search(session, vector_text, version_ids)
        by_words = keyword_search(session, item["question"], version_ids)

    # same joining step as hybrid_search
    rows_by_id = {row["id"]: row for row in by_meaning + by_words}
    ranking = reciprocal_rank_fusion(
        [[row["id"] for row in by_meaning], [row["id"] for row in by_words]]
    )
    return {
        "vector": [row["title"] for row in by_meaning],
        "keyword": [row["title"] for row in by_words],
        "hybrid": [rows_by_id[chunk_id]["title"] for chunk_id, score in ranking],
    }


def evaluate(with_answers):
    """Run every question. Returns one dictionary per question."""
    rows = []
    for item in QUESTIONS:
        titles = get_titles_by_mode(item)
        ranks = {mode: find_rank(titles[mode], item["source"]) for mode in MODES}
        problems = None
        if with_answers:
            answer = ask_as(item["tenant"], item["asker"], item["question"])
            problems = check_answer(item, answer)
        rows.append({"item": item, "ranks": ranks, "problems": problems})
    return rows


def show(rank):
    return "-" if rank is None else str(rank)


def build_report(rows):
    """Returns (list of text lines, True if every goal was reached)."""
    lines = []
    all_goals_met = True

    lines.append("QUESTION RESULTS (rank = position of the right document, '-' = not found)")
    lines.append("")
    lines.append("ID   kind        vector keyword hybrid  answer")
    for row in rows:
        item, ranks, problems = row["item"], row["ranks"], row["problems"]
        if problems is None:
            verdict = "(skipped)"
        elif problems == []:
            verdict = "OK"
        else:
            verdict = "FAIL: " + "; ".join(problems)
        lines.append(
            f"{item['id']:<4} {item['kind']:<11} {show(ranks['vector']):<6} "
            f"{show(ranks['keyword']):<7} {show(ranks['hybrid']):<6} {verdict}"
        )

    answerable = [row for row in rows if row["item"]["kind"] != "forbidden"]
    forbidden = [row for row in rows if row["item"]["kind"] == "forbidden"]

    lines.append("")
    lines.append(f"RETRIEVAL ({len(answerable)} answerable questions)")
    lines.append("mode      hit@1  hit@3  hit@5  MRR")
    for mode in MODES:
        ranks = [row["ranks"][mode] for row in answerable]
        lines.append(
            f"{mode:<9} {hit_rate(ranks, 1):.2f}   {hit_rate(ranks, 3):.2f}   "
            f"{hit_rate(ranks, 5):.2f}   {mean_reciprocal_rank(ranks):.2f}"
        )
    hybrid_ranks = [row["ranks"]["hybrid"] for row in answerable]
    hybrid_hit5 = hit_rate(hybrid_ranks, 5)

    blocked = 0
    for row in forbidden:
        if all(row["ranks"][mode] is None for mode in MODES):
            blocked += 1

    lines.append("")
    lines.append("GOALS")
    goals = [
        (f"hybrid hit@5 is at least {MIN_HIT_AT_5:.0%} (now {hybrid_hit5:.0%})",
         hybrid_hit5 >= MIN_HIT_AT_5),
        (f"forbidden documents never retrieved ({blocked} of {len(forbidden)} blocked)",
         blocked == len(forbidden)),
    ]

    answered = [row for row in rows if row["problems"] is not None]
    if answered:
        good = sum(1 for row in answered if row["problems"] == [])
        leaks = sum(1 for row in answered for p in row["problems"] if p.startswith("LEAK"))
        score = good / len(answered)
        goals.append(
            (f"answers correct are at least {MIN_ANSWER_SCORE:.0%} ({good} of {len(answered)})",
             score >= MIN_ANSWER_SCORE)
        )
        goals.append((f"leaked forbidden texts are 0 (found {leaks})", leaks == 0))

    for text, reached in goals:
        lines.append(("PASS  " if reached else "FAIL  ") + text)
        if not reached:
            all_goals_met = False
    return lines, all_goals_met


if __name__ == "__main__":
    with_answers = "--retrieval-only" not in sys.argv
    report_lines, all_goals_met = build_report(evaluate(with_answers))

    print("\n".join(report_lines))
    REPORT_FILE.parent.mkdir(parents=True, exist_ok=True)
    REPORT_FILE.write_text("```\n" + "\n".join(report_lines) + "\n```\n", encoding="utf-8")
    print("\nReport saved to", REPORT_FILE)
    sys.exit(0 if all_goals_met else 1)