from __future__ import annotations

from fastapi import APIRouter, Depends

from erp.application.reporting.overview import GetBranchOverview
from erp.domain.identity.models import User
from erp.presentation.api.dependencies import (
    get_branch_overview_use_case,
    get_current_user,
)
from erp.presentation.api.schemas import BranchOverviewResponse

router = APIRouter(prefix="/api", tags=["overview"])


@router.get("/overview", response_model=BranchOverviewResponse)
def branch_overview(
    user: User = Depends(get_current_user),
    use_case: GetBranchOverview = Depends(get_branch_overview_use_case),
) -> BranchOverviewResponse:
    return BranchOverviewResponse.from_dto(use_case.execute(user))
