from __future__ import annotations

from fastapi import APIRouter, Depends

from erp.application.knowledge.service import AskKnowledgeBase, GetKnowledgeStatus
from erp.domain.identity.models import User
from erp.presentation.api.dependencies import (
    get_ask_knowledge_use_case,
    get_current_user,
    get_knowledge_status_use_case,
)
from erp.presentation.api.schemas import (
    KnowledgeAskRequest,
    KnowledgeAskResponse,
    KnowledgeStatusResponse,
)

router = APIRouter(prefix="/api", tags=["knowledge"])


@router.post("/assistant/ask", response_model=KnowledgeAskResponse)
def ask_knowledge_base(
    payload: KnowledgeAskRequest,
    user: User = Depends(get_current_user),
    use_case: AskKnowledgeBase = Depends(get_ask_knowledge_use_case),
) -> KnowledgeAskResponse:
    result = use_case.execute(user, payload.question, top_k=payload.top_k)
    return KnowledgeAskResponse.from_dto(result)


@router.get("/knowledge/status", response_model=KnowledgeStatusResponse)
def knowledge_status(
    user: User = Depends(get_current_user),
    use_case: GetKnowledgeStatus = Depends(get_knowledge_status_use_case),
) -> KnowledgeStatusResponse:
    return KnowledgeStatusResponse.from_dto(use_case.execute(user))
