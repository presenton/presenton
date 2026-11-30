"""Data shapes shared by the presenter-layout phase."""

from __future__ import annotations

from pydantic import BaseModel


class ContractIssue(BaseModel):
    """One broken avatar-slot rule: `rule` is a stable slug, `detail` says what to fix."""

    rule: str
    detail: str
