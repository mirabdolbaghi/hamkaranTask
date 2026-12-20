from __future__ import annotations

from typing import Protocol

from .dto import BranchOverview


class BranchOverviewRepository(Protocol):
    def get_overview(self, branch: str) -> BranchOverview: ...
