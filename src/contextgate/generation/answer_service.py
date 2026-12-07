"""Ask a question and get an answer with sources."""

import time
from dataclasses import dataclass, field

import anthropic
import httpx

from contextgate.generation.prompt import (
    NOT_FOUND,
    NOT_FOUND_MESSAGE,
    SYSTEM_PROMPT,
    build_user_message,
    find_cited_numbers,
    normalize_answer,
)
from contextgate.generation.settings import settings
from contextgate.retrieval.service import hybrid_search

TOP_K = 5  # how many chunks we give to the model
MAX_QUESTION_CHARS = 500
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


@dataclass
class Answer:
    text: str
    found: bool  # False when we could not answer
    sources: list = field(default_factory=list)  # the cited SearchResult objects


def ask_claude(question, results):
    if not settings.anthropic_api_key:
        raise RuntimeError("ANTHROPIC_API_KEY is empty. Add it to .env")

    client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
    try:
        response = client.messages.create(
            model=settings.answer_model,
            max_tokens=settings.answer_max_tokens,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": build_user_message(question, results)}],
        )
    except anthropic.APIError as error:
        raise RuntimeError("Claude request failed: " + str(error)) from error
    return response.content[0].text.strip()


def ask_groq(question, results):
    if not settings.groq_api_key:
        raise RuntimeError("GROQ_API_KEY is empty. Add it to .env")

    body = {
        "model": settings.groq_model,
        "max_tokens": settings.answer_max_tokens,
        "temperature": 0,  # same question, same answer
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": build_user_message(question, results)},
        ],
    }
    headers = {"Authorization": "Bearer " + settings.groq_api_key}

    response = None
    for attempt in range(4):
        response = httpx.post(GROQ_URL, json=body, headers=headers, timeout=60)
        if response.status_code in (429, 500, 503):  # too many requests, wait
            time.sleep(15 * (attempt + 1))
            continue
        break

    if response.status_code != 200:
        raise RuntimeError("Groq error " + str(response.status_code) + ": " + response.text[:300])
    return response.json()["choices"][0]["message"]["content"].strip()


def ask_model(question, results):
    """Pick the provider from ANSWER_PROVIDER in .env."""
    if settings.answer_provider == "groq":
        return ask_groq(question, results)
    if settings.answer_provider == "anthropic":
        return ask_claude(question, results)
    raise RuntimeError("Unknown ANSWER_PROVIDER: " + settings.answer_provider)


def ask(session, *, tenant_id, user_id, question):
    """The session must already have the tenant set (set_tenant_context)."""
    question = question.strip()
    if question == "":
        raise ValueError("The question is empty.")
    if len(question) > MAX_QUESTION_CHARS:
        raise ValueError("The question is too long (max " + str(MAX_QUESTION_CHARS) + " characters).")

    results = hybrid_search(
        session, tenant_id=tenant_id, user_id=user_id, query=question, limit=TOP_K
    )
    if not results:
        return Answer(NOT_FOUND_MESSAGE, False)

    text = normalize_answer(ask_model(question, results))
    if text.startswith(NOT_FOUND):
        return Answer(NOT_FOUND_MESSAGE, False)

    numbers = find_cited_numbers(text, len(results))
    sources = [results[number - 1] for number in numbers]
    return Answer(text, True, sources)