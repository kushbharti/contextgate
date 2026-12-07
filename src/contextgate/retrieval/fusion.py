"""Join several ranked lists into one list (Reciprocal Rank Fusion)."""

RRF_K = 60  # common default; a bigger number makes lower ranks matter more


def reciprocal_rank_fusion(rankings):
    """rankings is a list of lists of ids, best first, for example
    [[5, 3, 9], [3, 7]]. Returns [(id, score), ...] with the best id first."""
    scores = {}
    for ranking in rankings:
        for position, item_id in enumerate(ranking):
            # rank 1 gives 1/61, rank 2 gives 1/62, and so on
            scores[item_id] = scores.get(item_id, 0) + 1 / (RRF_K + position + 1)
    return sorted(scores.items(), key=lambda pair: pair[1], reverse=True)