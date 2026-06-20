"""Authorization facts collected from the graph."""

from __future__ import annotations

from dataclasses import dataclass, field

from src.domain.entities.access_override import AccessOverride
from src.domain.entities.org_access_policy import OrgAccessPolicy


@dataclass(frozen=True)
class AccessFacts:
    """Raw access relationships used to resolve the effective decision."""

    individual_access: str | None = None
    org_policies: list[OrgAccessPolicy] = field(default_factory=list)
    overrides: list[AccessOverride] = field(default_factory=list)

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "org_policies",
            [
                item
                if isinstance(item, OrgAccessPolicy)
                else OrgAccessPolicy(
                    policy=item["policy"],
                    org_id=item["org_id"],
                    org_level=item.get("org_level"),
                )
                for item in self.org_policies
            ],
        )
        object.__setattr__(
            self,
            "overrides",
            [
                item
                if isinstance(item, AccessOverride)
                else AccessOverride(
                    override_id=item["override_id"],
                    override_type=item.get("override_type"),
                    access_level=item.get("access_level"),
                    reason=item.get("reason"),
                    approved_by=item.get("approved_by"),
                    valid_from=item.get("valid_from"),
                    valid_until=item.get("valid_until"),
                    active=item.get("active"),
                    request_id=item.get("request_id"),
                    request_status=item.get("request_status"),
                    audit_id=item.get("audit_id"),
                    approval_mode=item.get("approval_mode"),
                )
                for item in self.overrides
            ],
        )
