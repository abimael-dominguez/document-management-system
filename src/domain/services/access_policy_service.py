"""ABAC decision service for Bindex document access."""

from __future__ import annotations

from datetime import datetime, timezone

from src.domain.entities.access_decision import AccessDecision
from src.domain.entities.access_facts import AccessFacts
from src.domain.entities.access_override import AccessOverride
from src.domain.entities.org_access_policy import OrgAccessPolicy
from src.domain.entities.user_context import UserContext


class AccessPolicyService:
    """Resolve the effective access decision with deny-first semantics."""

    def resolve(
        self,
        user: UserContext,
        facts: AccessFacts,
        now: datetime | None = None,
    ) -> AccessDecision:
        """Return the final access decision for one user and one document."""

        now = now or datetime.now(timezone.utc)
        active_override = self._first_active_override(facts.overrides, now)
        if active_override:
            return AccessDecision(
                allowed=True,
                decision="ALLOWED_BY_OVERRIDE",
                reason="Active override allows access despite organizational policy.",
                access_level=active_override.access_level,
                override_id=active_override.override_id,
                override_type=active_override.override_type,
                request_id=active_override.request_id,
                request_status=active_override.request_status,
                valid_from=self._datetime_to_string(active_override.valid_from),
                valid_until=self._datetime_to_string(active_override.valid_until),
                approved_by=active_override.approved_by,
                audit_id=active_override.audit_id,
                approval_mode=active_override.approval_mode,
            )

        if self._has_org_deny(user, facts.org_policies):
            return AccessDecision(
                allowed=False,
                decision="DENIED_BY_ORG_POLICY",
                reason="Organizational DENY blocks normal individual access.",
            )

        if facts.individual_access:
            return AccessDecision(
                allowed=True,
                decision="ALLOWED_BY_DIRECT_ACCESS",
                reason="Direct person access grants access.",
                access_level=facts.individual_access,
            )

        if self._has_org_allow(user, facts.org_policies):
            return AccessDecision(
                allowed=True,
                decision="ALLOWED_BY_ORG_POLICY",
                reason="Organizational ALLOW grants access.",
                access_level="READ",
            )

        return AccessDecision(
            allowed=False,
            decision="NO_ACCESS",
            reason="No direct access, active override, or applicable organizational allow policy.",
        )

    def _first_active_override(
        self,
        overrides: list[AccessOverride],
        now: datetime,
    ) -> AccessOverride | None:
        for override in overrides:
            if self._is_active_override(override, now):
                return override
        return None

    def _is_active_override(self, override: AccessOverride, now: datetime) -> bool:
        active = override.active
        if isinstance(active, str):
            active = active.lower() in {"true", "1", "yes", "y"}
        if active is not True:
            return False
        if not override.reason or not override.approved_by:
            return False
        valid_from = self._parse_datetime(override.valid_from)
        valid_until = self._parse_datetime(override.valid_until)
        if not valid_from or not valid_until:
            return False
        return valid_from <= now <= valid_until

    def _has_org_deny(self, user: UserContext, policies: list[OrgAccessPolicy]) -> bool:
        return self._has_org_policy(user, policies, "DENY")

    def _has_org_allow(self, user: UserContext, policies: list[OrgAccessPolicy]) -> bool:
        return self._has_org_policy(user, policies, "ALLOW")

    def _has_org_policy(
        self,
        user: UserContext,
        policies: list[OrgAccessPolicy],
        policy_name: str,
    ) -> bool:
        org_values = user.org_values()
        return any(
            policy.policy == policy_name and policy.org_id in org_values
            for policy in policies
        )

    def _parse_datetime(self, value: str | datetime | None) -> datetime | None:
        if not value:
            return None
        if isinstance(value, datetime):
            return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        try:
            parsed = datetime.fromisoformat(str(value))
        except ValueError:
            return None
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)

    def _datetime_to_string(self, value: str | datetime | None) -> str | None:
        if isinstance(value, datetime):
            parsed = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
            return parsed.isoformat()
        return str(value) if value else None
