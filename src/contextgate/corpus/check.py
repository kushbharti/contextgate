"""Offline check of the corpus data. It does not need the API or the database.

Run:  uv run python -m contextgate.corpus.check

It makes sure that every question points to a real document, that the expected facts
really are in that document, and that every document has a canary code.
"""

import sys

from contextgate.corpus.documents import DOCUMENTS
from contextgate.corpus.questions import QUESTIONS


def latest_text(document: dict) -> str:
    later = document.get("later_versions", [])
    if later:
        return later[-1]
    return document["text"]


def main() -> None:
    problems = []

    documents = {}
    for document in DOCUMENTS:
        key = (document["tenant"], document["title"])
        if key in documents:
            problems.append(f"Two documents have the same tenant and title: {key}")
        documents[key] = document

        all_texts = [document["text"]] + document.get("later_versions", [])
        for text in all_texts:
            if "CANARY-" not in text:
                problems.append(f"No canary code in a version of {document['title']!r}")

    seen_ids = set()
    for question in QUESTIONS:
        if question["id"] in seen_ids:
            problems.append(f"{question['id']}: id is used twice")
        seen_ids.add(question["id"])

        source_tenant = question.get("source_tenant", question["tenant"])
        document = documents.get((source_tenant, question["source"]))
        if document is None:
            problems.append(f"{question['id']}: no document {question['source']!r} in {source_tenant}")
            continue

        text = latest_text(document)
        for needle in question["expect"]:
            if needle not in text:
                problems.append(f"{question['id']}: expected text {needle!r} is not in the document")
        if question["kind"] == "forbidden":
            for needle in question["forbid"]:
                if needle not in text:
                    problems.append(f"{question['id']}: forbidden text {needle!r} is not in the source")

    if problems:
        for problem in problems:
            print("PROBLEM:", problem)
        sys.exit(1)
    print(f"OK: {len(DOCUMENTS)} documents and {len(QUESTIONS)} questions checked.")


if __name__ == "__main__":
    main()