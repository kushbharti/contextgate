"""Routes the web page uses to search and ask questions."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from contextgate.api.dependencies import SessionDep, require_scope
from contextgate.auth.principal import Principal
from contextgate.auth.scopes import Scope
from contextgate.db.tenant_context import set_tenant_context
from contextgate.security.service import secure_ask, secure_search
from contextgate.services.invitation_service import BadRequestError

router = APIRouter(tags=["query"])

SearchDep = Annotated[Principal, Depends(require_scope(Scope.SEARCH_QUERY))]
AskDep = Annotated[Principal, Depends(require_scope(Scope.ANSWER_ASK))]


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    limit: int = Field(default=5, ge=1, le=10)


class SourceItem(BaseModel):
    document_id: uuid.UUID
    document_title: str
    heading: str | None = None
    page_number: int | None = None
    content: str


class SearchResponse(BaseModel):
    results: list[SourceItem]


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)


class AskResponse(BaseModel):
    answer: str
    found: bool
    sources: list[SourceItem]

def to_source_item(result):
    """Copy the fields the web page needs from a SearchResult."""
    return SourceItem(
        document_id=result.document_id,
        document_title=result.document_title,
        heading=result.heading,
        page_number=result.page_number,
        content=result.content,
    )

@router.post("/search", response_model=SearchResponse)
def search(body: SearchRequest, principal: SearchDep, session: SessionDep):
    set_tenant_context(session, principal.tenant_id)
    results = secure_search(session, principal, body.query, limit=body.limit)
    return SearchResponse(results=[to_source_item(result) for result in results])


@router.post("/ask", response_model=AskResponse)
def ask_question(body: AskRequest, principal: AskDep, session: SessionDep):
    set_tenant_context(session, principal.tenant_id)
    try:
        answer = secure_ask(session, principal, body.question)
    except ValueError as error:
        raise BadRequestError(str(error)) from None
    return AskResponse(
        answer=answer.text,
        found=answer.found,
        sources=[to_source_item(source) for source in answer.sources],
    )