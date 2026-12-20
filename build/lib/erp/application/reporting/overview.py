from __future__ import annotations

from erp.application.identity.authorization import ensure_permission
from erp.domain.identity.models import Permission, User

from .dto import BranchOverview
from .ports import BranchOverviewRepository


class GetBranchOverview:
    """Return the dashboard overview for the caller's own branch only."""

    def __init__(self, repository: BranchOverviewRepository) -> None:
        self._repository = repository

    def execute(self, user: User) -> BranchOverview:
        ensure_permission(user, Permission.VIEW_REPORTS)
        return self._repository.get_overview(user.branch)
