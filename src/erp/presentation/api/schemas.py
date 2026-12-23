from __future__ import annotations

from datetime import date
from typing import Any, Literal

from pydantic import AliasChoices, BaseModel, Field

from erp.application.agent.dto import AgentAnswer, AgentHistoryMessage
from erp.application.knowledge.dto import KnowledgeSearchHit
from erp.domain.identity.models import User


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=200)


class UserResponse(BaseModel):
    id: int
    username: str
    display_name: str
    role: str
    role_label: str
    branch: str
    permissions: list[str]

    @classmethod
    def from_domain(cls, user: User) -> UserResponse:
        return cls(
            id=user.id,
            username=user.username,
            display_name=user.display_name,
            role=user.role.value,
            role_label=user.role.label,
            branch=user.branch,
            permissions=sorted(permission.value for permission in user.permissions),
        )


class KnowledgeSourceResponse(BaseModel):
    document_id: str
    title: str
    body: str
    valid_from: date | None
    score: float

    @classmethod
    def from_hit(cls, hit: KnowledgeSearchHit) -> KnowledgeSourceResponse:
        return cls(
            document_id=hit.document_id,
            title=hit.title,
            body=hit.body,
            valid_from=hit.valid_from,
            score=round(hit.score, 6),
        )


class AgentHistoryMessageRequest(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class AgentAskRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    history: list[AgentHistoryMessageRequest] = Field(
        default_factory=list, max_length=20
    )
    system_prompt: str | None = Field(
        default=None,
        max_length=4000,
        validation_alias=AliasChoices(
            "system_prompt",
            "custom_prompt",
            "manager_prompt",
            "instructions",
            "custom_instructions",
            "manager_instructions",
            "prompt",
        ),
        description=(
            "Optional manager-only instructions injected into the agent "
            "system prompt for this request"
        ),
    )

    def history_dto(self) -> list[AgentHistoryMessage]:
        return [
            AgentHistoryMessage(role=item.role, content=item.content)
            for item in self.history
        ]


class AgentPromptRequest(BaseModel):
    prompt: str = Field(
        default="",
        max_length=4000,
        validation_alias=AliasChoices(
            "prompt",
            "system_prompt",
            "custom_prompt",
            "manager_prompt",
            "instructions",
        ),
    )


class AgentPromptResponse(BaseModel):
    prompt: str


class AgentToolCallResponse(BaseModel):
    name: str
    arguments: dict[str, Any]
    ok: bool
    result: Any


class AgentAskResponse(BaseModel):
    message: str
    reply: str
    sources: list[KnowledgeSourceResponse]
    tool_calls: list[AgentToolCallResponse]

    @classmethod
    def from_dto(cls, answer: AgentAnswer) -> AgentAskResponse:
        return cls(
            message=answer.message,
            reply=answer.reply,
            sources=[
                KnowledgeSourceResponse.from_hit(hit) for hit in answer.sources
            ],
            tool_calls=[
                AgentToolCallResponse(
                    name=trace.name,
                    arguments=trace.arguments,
                    ok=trace.ok,
                    result=trace.result,
                )
                for trace in answer.tool_calls
            ],
        )
