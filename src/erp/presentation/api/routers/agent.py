from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from erp.application.agent.prompt import GetAgentPrompt, UpdateAgentPrompt
from erp.application.agent.service import RunAssistantAgent
from erp.domain.identity.models import User
from erp.presentation.api.dependencies import (
    get_agent_prompt_reader,
    get_agent_prompt_updater,
    get_assistant_agent_use_case,
    get_current_user,
)
from erp.presentation.api.schemas import (
    AgentAskRequest,
    AgentAskResponse,
    AgentPromptRequest,
    AgentPromptResponse,
)

router = APIRouter(prefix="/api", tags=["assistant"])


@router.post("/assistant/agent", response_model=AgentAskResponse)
def ask_agent(
    payload: AgentAskRequest,
    user: User = Depends(get_current_user),
    use_case: RunAssistantAgent = Depends(get_assistant_agent_use_case),
) -> AgentAskResponse:
    try:
        answer = use_case.execute(
            user,
            payload.message,
            history=payload.history_dto(),
            system_prompt=payload.system_prompt,
        )
    except RuntimeError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"سرویس مدل زبانی در دسترس نیست: {exc}",
        ) from exc
    return AgentAskResponse.from_dto(answer)


@router.get("/assistant/prompt", response_model=AgentPromptResponse)
def get_agent_prompt(
    user: User = Depends(get_current_user),
    use_case: GetAgentPrompt = Depends(get_agent_prompt_reader),
) -> AgentPromptResponse:
    return AgentPromptResponse(prompt=use_case.execute(user))


@router.put("/assistant/prompt", response_model=AgentPromptResponse)
def update_agent_prompt(
    payload: AgentPromptRequest,
    user: User = Depends(get_current_user),
    use_case: UpdateAgentPrompt = Depends(get_agent_prompt_updater),
) -> AgentPromptResponse:
    return AgentPromptResponse(prompt=use_case.execute(user, payload.prompt))
