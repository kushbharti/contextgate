"""Check the answer before the user sees it."""

import re

CANARY_PATTERN = re.compile(r"CANARY-[A-Z0-9-]+")


def find_canary_leaks(answer_text, sources):
    """Canary codes in the answer that are NOT in the sources the answer is based on."""
    allowed_text = " ".join(source.content for source in sources)
    leaks = []
    for code in CANARY_PATTERN.findall(answer_text):
        if code not in allowed_text and code not in leaks:
            leaks.append(code)
    return leaks