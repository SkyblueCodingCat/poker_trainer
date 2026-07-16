"""Local operator CLI for personal Android cloud allowance.

The installation ID is a device-scoped identifier, not an APK secret or an
account. Run this command only against the server's persistent SQLite file.
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import db


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "data" / "poker.db"
INSTALLATION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{7,127}$")


def grant(installation_id: str, days: int) -> dict:
    _validate_installation(installation_id)
    if not 1 <= days <= 3650:
        raise ValueError("days must be between 1 and 3650")
    expires = (
        datetime.now(timezone.utc) + timedelta(days=days)
    ).isoformat(timespec="seconds")
    return db.set_entitlement(installation_id, "internal", expires)


def revoke(installation_id: str) -> dict:
    _validate_installation(installation_id)
    return db.set_entitlement(installation_id, "free", None)


def _validate_installation(installation_id: str) -> None:
    if not INSTALLATION_RE.fullmatch(installation_id):
        raise ValueError("invalid installation ID")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Grant or revoke one Android installation's internal allowance."
    )
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    commands = parser.add_subparsers(dest="command", required=True)
    grant_parser = commands.add_parser("grant")
    grant_parser.add_argument("installation_id")
    grant_parser.add_argument("--days", type=int, default=365)
    revoke_parser = commands.add_parser("revoke")
    revoke_parser.add_argument("installation_id")
    commands.add_parser("list")
    return parser


def main() -> int:
    args = _parser().parse_args()
    db.init(args.db)
    try:
        if args.command == "grant":
            result: object = grant(args.installation_id, args.days)
        elif args.command == "revoke":
            result = revoke(args.installation_id)
        else:
            result = db.list_internal_installations()
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0
    except ValueError as error:
        raise SystemExit(str(error)) from None
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
