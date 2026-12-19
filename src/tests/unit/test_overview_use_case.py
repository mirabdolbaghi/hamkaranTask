from __future__ import annotations

import pytest

from erp.application.reporting.overview import GetBranchOverview
from erp.domain.identity.errors import PermissionDenied
from erp.domain.identity.models import Role
from tests.support import (
    DEFAULT_OVERVIEWS,
    ISFAHAN,
    TEHRAN,
    FakeBranchOverviewRepository,
    make_user,
)


def test_analyst_can_read_own_branch_overview() -> None:
    repo = FakeBranchOverviewRepository()
    user = make_user(2, "user2", role=Role.ANALYST, branch=TEHRAN)

    result = GetBranchOverview(repo).execute(user)

    assert result == DEFAULT_OVERVIEWS[TEHRAN]
    assert repo.requested_branches == [TEHRAN]


def test_sales_expert_uses_own_branch_for_query() -> None:
    repo = FakeBranchOverviewRepository()
    user = make_user(3, "user3", role=Role.SALES_EXPERT, branch=ISFAHAN)

    result = GetBranchOverview(repo).execute(user)

    assert result == DEFAULT_OVERVIEWS[ISFAHAN]
    assert repo.requested_branches == [ISFAHAN]


def test_inactive_user_is_denied_before_querying_data() -> None:
    repo = FakeBranchOverviewRepository()
    user = make_user(is_active=False)

    with pytest.raises(PermissionDenied):
        GetBranchOverview(repo).execute(user)

    assert repo.requested_branches == []
