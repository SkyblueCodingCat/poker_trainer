from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import sys

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

import db  # noqa: E402
from cloud_api import _entitlement_payload  # noqa: E402
from manage_mobile_access import grant, revoke  # noqa: E402
from training import quota_for  # noqa: E402


class MobileAccessCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        db.init(Path(self.tmp.name) / "poker.db")

    def tearDown(self) -> None:
        db.close()
        self.tmp.cleanup()

    def test_grant_list_and_revoke_are_installation_scoped(self) -> None:
        installation = "mobile-self-use-0001"
        granted = grant(installation, 30)
        self.assertEqual(granted["tier"], "internal")
        self.assertIsNotNone(granted["entitlement_expires_at"])
        self.assertEqual(
            [row["installation_id"] for row in db.list_internal_installations()],
            [installation],
        )
        self.assertEqual(quota_for("internal")["deep_reviews_monthly"], 200)
        entitlement = _entitlement_payload(installation)
        self.assertEqual(entitlement["tier"], "internal")
        self.assertEqual(entitlement["deep_reviews_remaining"], 200)
        self.assertEqual(entitlement["director_plans_remaining"], 100)

        revoked = revoke(installation)
        self.assertEqual(revoked["tier"], "free")
        self.assertEqual(db.list_internal_installations(), [])

    def test_invalid_installation_is_rejected_without_creating_a_row(self) -> None:
        with self.assertRaisesRegex(ValueError, "invalid installation ID"):
            grant("bad id", 30)
        self.assertEqual(db.list_internal_installations(), [])


if __name__ == "__main__":
    unittest.main()
