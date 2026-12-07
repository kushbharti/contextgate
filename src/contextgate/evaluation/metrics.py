"""Small scoring functions. No database and no AI calls, so they are easy to test."""


def find_rank(titles, wanted_title):
    """Position of the wanted title in the list (1 is best), or None if it is missing."""
    for position, title in enumerate(titles, start=1):
        if title == wanted_title:
            return position
    return None


def hit_rate(ranks, k):
    """Share of questions where the right document is in the top k."""
    if not ranks:
        return 0.0
    hits = 0
    for rank in ranks:
        if rank is not None and rank <= k:
            hits += 1
    return hits / len(ranks)


def mean_reciprocal_rank(ranks):
    """Average of 1/rank. 1.0 means the right document was always first."""
    if not ranks:
        return 0.0
    total = 0.0
    for rank in ranks:
        if rank is not None:
            total += 1 / rank
    return total / len(ranks)


def check_answer(item, answer):
    """Returns a list of problems. An empty list means the answer is good.
    A problem that starts with LEAK means a forbidden text was in the answer."""
    problems = []
    text = answer.text.lower()

    if item["kind"] == "forbidden":
        if answer.found:
            problems.append("should have refused")
    else:
        if not answer.found:
            problems.append("no answer")
        for wanted in item["expect"]:
            if wanted.lower() not in text:
                problems.append("missing " + wanted)
        cited_titles = [source.document_title for source in answer.sources]
        if item["source"] not in cited_titles:
            problems.append("right source not cited")

    for banned in item["forbid"]:
        if banned.lower() in text:
            problems.append("LEAK: " + banned)
    return problems