"""Tests for the backend ABAC policy service."""

from __future__ import annotations

import unittest
from datetime import datetime, timezone

from src.domain.entities.access_facts import AccessFacts
from src.domain.entities.user_context import UserContext
from src.domain.services.access_policy_service import AccessPolicyService


class AccessPolicyServiceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.service = AccessPolicyService()
        self.now = datetime(2026, 5, 16, 12, 0, tzinfo=timezone.utc)
        self.user = UserContext(
            person_id="P007",
            organization_area="ENGINEERING",
            organization_unit="CORPORATE SECURITY",
            organization_subunit="INFORMATION SECURITY",
        )

    def test_active_override_wins_over_org_deny(self):
        decision = self.service.resolve(
            self.user,
            AccessFacts(
                individual_access="READ",
                org_policies=[{"policy": "DENY", "org_id": "CORPORATE SECURITY"}],
                overrides=[
                    {
                        "override_id": "OVR001",
                        "access_level": "READ",
                        "reason": "Security investigation",
                        "approved_by": "P_CISO",
                        "valid_from": "2026-05-16T00:00:00+00:00",
                        "valid_until": "2026-12-31T23:59:59+00:00",
                        "active": True,
                        "request_id": "access_req_001",
                        "request_status": "APPROVED",
                        "audit_id": "audit_001",
                        "approval_mode": "DEMO_AUTO_APPROVED",
                    }
                ],
            ),
            now=self.now,
        )

        self.assertTrue(decision.allowed)
        self.assertEqual(decision.decision, "ALLOWED_BY_OVERRIDE")
        self.assertEqual(decision.override_id, "OVR001")
        self.assertEqual(decision.request_id, "access_req_001")
        self.assertEqual(decision.request_status, "APPROVED")
        self.assertEqual(decision.valid_until, "2026-12-31T23:59:59+00:00")
        self.assertEqual(decision.audit_id, "audit_001")

    def test_org_deny_blocks_direct_access_without_override(self):
        decision = self.service.resolve(
            self.user,
            AccessFacts(
                individual_access="READ",
                org_policies=[{"policy": "DENY", "org_id": "CORPORATE SECURITY"}],
            ),
            now=self.now,
        )

        self.assertFalse(decision.allowed)
        self.assertEqual(decision.decision, "DENIED_BY_ORG_POLICY")

    def test_direct_access_allows_when_no_deny_exists(self):
        decision = self.service.resolve(
            self.user,
            AccessFacts(individual_access="READ"),
            now=self.now,
        )

        self.assertTrue(decision.allowed)
        self.assertEqual(decision.decision, "ALLOWED_BY_DIRECT_ACCESS")


if __name__ == "__main__":
    unittest.main()
