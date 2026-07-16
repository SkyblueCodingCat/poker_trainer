"""SQLite persistence layer.

Stores sessions / hands / actions / coach_notes. Pure-stdlib (sqlite3).
Single connection guarded by a lock; the app is single-process anyway.

Schema is created on first connect via init_schema(). Migrations are not
implemented — for now we'd just rev the schema during early development.
"""
from __future__ import annotations

import atexit
import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, List, Optional


SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at     TEXT NOT NULL,
    ended_at       TEXT,
    opponents      TEXT NOT NULL,
    small_blind    INTEGER NOT NULL DEFAULT 10,
    big_blind      INTEGER NOT NULL DEFAULT 20,
    starting_stack INTEGER NOT NULL DEFAULT 3000,
    player_count   INTEGER NOT NULL DEFAULT 4,
    train_mode     INTEGER NOT NULL DEFAULT 0,
    installation_id TEXT
);

CREATE TABLE IF NOT EXISTS hands (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id  INTEGER NOT NULL REFERENCES sessions(id),
    hand_number INTEGER NOT NULL,
    started_at  TEXT NOT NULL,
    button_seat INTEGER NOT NULL,
    board       TEXT NOT NULL,
    pot         INTEGER NOT NULL,
    winners     TEXT NOT NULL,
    seats       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS actions (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    hand_id      INTEGER NOT NULL REFERENCES hands(id) ON DELETE CASCADE,
    seq          INTEGER NOT NULL,
    street       TEXT NOT NULL,
    seat         INTEGER NOT NULL,
    name         TEXT NOT NULL,
    action       TEXT NOT NULL,
    amount       INTEGER NOT NULL DEFAULT 0,
    to_amount    INTEGER NOT NULL DEFAULT 0,
    pot_after    INTEGER NOT NULL,
    ai_reasoning TEXT
);

CREATE TABLE IF NOT EXISTS coach_notes (
    hand_id    INTEGER PRIMARY KEY REFERENCES hands(id) ON DELETE CASCADE,
    note       TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS installations (
    installation_id TEXT PRIMARY KEY,
    created_at      TEXT NOT NULL,
    last_seen_at    TEXT NOT NULL,
    locale          TEXT NOT NULL DEFAULT 'en-US',
    tier            TEXT NOT NULL DEFAULT 'free',
    entitlement_expires_at TEXT
);

CREATE TABLE IF NOT EXISTS training_plans (
    plan_id          TEXT PRIMARY KEY,
    installation_id  TEXT NOT NULL REFERENCES installations(installation_id),
    payload           TEXT NOT NULL,
    created_at        TEXT NOT NULL,
    expires_at        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS review_cache (
    hand_hash         TEXT NOT NULL,
    installation_id  TEXT NOT NULL REFERENCES installations(installation_id),
    payload           TEXT NOT NULL,
    created_at        TEXT NOT NULL,
    PRIMARY KEY (installation_id, hand_hash)
);

CREATE TABLE IF NOT EXISTS quota_usage (
    installation_id TEXT NOT NULL REFERENCES installations(installation_id),
    month_key       TEXT NOT NULL,
    quota_key       TEXT NOT NULL,
    used            INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (installation_id, month_key, quota_key)
);

CREATE TABLE IF NOT EXISTS product_events (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    installation_id  TEXT NOT NULL REFERENCES installations(installation_id),
    event_name        TEXT NOT NULL,
    properties        TEXT NOT NULL DEFAULT '{}',
    occurred_at       TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_hands_session ON hands(session_id);
CREATE INDEX IF NOT EXISTS idx_actions_hand   ON actions(hand_id);
CREATE INDEX IF NOT EXISTS idx_events_installation ON product_events(installation_id, occurred_at);
"""


_lock = threading.Lock()
_conn: Optional[sqlite3.Connection] = None
_db_path: Optional[Path] = None


def init(db_path: Path) -> None:
    """Open the DB and initialize schema. Call once at startup."""
    global _conn, _db_path
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if _conn is not None:
        _conn.close()
    _db_path = db_path
    _conn = sqlite3.connect(str(db_path), check_same_thread=False)
    _conn.row_factory = sqlite3.Row
    _conn.execute("PRAGMA foreign_keys = ON")
    _conn.executescript(SCHEMA)
    _migrate_sessions_schema()
    _migrate_review_cache_schema()
    _conn.commit()


def close() -> None:
    """Close the process connection; safe to call repeatedly."""
    global _conn
    with _lock:
        if _conn is not None:
            _conn.close()
            _conn = None


atexit.register(close)


def _migrate_sessions_schema() -> None:
    """Add session metadata and ownership to databases created by older versions.

    Historical rows deliberately keep a NULL owner. There is no safe way to
    infer which browser installation created them, so named installations must
    never adopt those rows implicitly.
    """
    columns = {
        row["name"] for row in _conn.execute("PRAGMA table_info(sessions)").fetchall()
    }
    added_train_mode = False
    if "player_count" not in columns:
        _conn.execute(
            "ALTER TABLE sessions ADD COLUMN player_count INTEGER NOT NULL DEFAULT 4"
        )
    if "train_mode" not in columns:
        _conn.execute(
            "ALTER TABLE sessions ADD COLUMN train_mode INTEGER NOT NULL DEFAULT 0"
        )
        added_train_mode = True
    if "installation_id" not in columns:
        # Keep this nullable and without an ALTER-time FK. SQLite can then
        # migrate old databases reliably; create_session() establishes the
        # installation row before writing a named owner.
        _conn.execute("ALTER TABLE sessions ADD COLUMN installation_id TEXT")
    _conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_sessions_installation "
        "ON sessions(installation_id, id)"
    )

    # Player count is recoverable from the saved opponent lineup. Historical
    # six-player sessions came from the UI's director-training mode, so infer
    # that flag only when the column is first introduced.
    rows = _conn.execute("SELECT id, opponents FROM sessions").fetchall()
    for row in rows:
        try:
            player_count = len(json.loads(row["opponents"])) + 1
        except (TypeError, ValueError):
            continue
        if added_train_mode:
            _conn.execute(
                "UPDATE sessions SET player_count = ?, train_mode = ? WHERE id = ?",
                (player_count, int(player_count == 6), row["id"]),
            )
        else:
            _conn.execute(
                "UPDATE sessions SET player_count = ? WHERE id = ?",
                (player_count, row["id"]),
            )


def _migrate_review_cache_schema() -> None:
    """Scope early single-key review caches to an anonymous installation."""
    info = _conn.execute("PRAGMA table_info(review_cache)").fetchall()
    pk_columns = [row["name"] for row in sorted(info, key=lambda row: row["pk"]) if row["pk"]]
    if pk_columns != ["hand_hash"]:
        return
    _conn.executescript("""
        ALTER TABLE review_cache RENAME TO review_cache_legacy;
        CREATE TABLE review_cache (
            hand_hash TEXT NOT NULL,
            installation_id TEXT NOT NULL REFERENCES installations(installation_id),
            payload TEXT NOT NULL,
            created_at TEXT NOT NULL,
            PRIMARY KEY (installation_id, hand_hash)
        );
        INSERT INTO review_cache (hand_hash, installation_id, payload, created_at)
        SELECT hand_hash, installation_id, payload, created_at FROM review_cache_legacy;
        DROP TABLE review_cache_legacy;
    """)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------- sessions ----------

def create_session(opponents: list[str], small_blind: int, big_blind: int,
                   starting_stack: int, *, player_count: Optional[int] = None,
                   train_mode: bool = False,
                   installation_id: Optional[str] = None) -> int:
    player_count = player_count or (len(opponents) + 1)
    if installation_id is not None:
        touch_installation(installation_id)
    with _lock:
        cur = _conn.execute(
            "INSERT INTO sessions (started_at, opponents, small_blind, big_blind, "
            "starting_stack, player_count, train_mode, installation_id) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                _now(), json.dumps(opponents), small_blind, big_blind,
                starting_stack, player_count, int(train_mode), installation_id,
            ),
        )
        _conn.commit()
        return cur.lastrowid


def list_sessions(installation_id: Optional[str]) -> list[dict]:
    """Return sessions for exactly one named or legacy-NULL owner."""
    with _lock:
        rows = _conn.execute("""
            SELECT s.id, s.started_at, s.opponents, s.small_blind, s.big_blind,
                   s.starting_stack, s.player_count, s.train_mode,
                   COUNT(h.id) AS hand_count
            FROM sessions s
            LEFT JOIN hands h ON h.session_id = s.id
            WHERE s.installation_id IS ?
            GROUP BY s.id
            ORDER BY s.id DESC
        """, (installation_id,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["opponents"] = json.loads(d["opponents"])
        d["train_mode"] = bool(d["train_mode"])
        # add 'You' chips_won — needs a separate query because we'd otherwise
        # have to JSON-extract per row in SQLite which is awkward
        d["you_chips_won"] = _session_chips_won(d["id"], "You")
        out.append(d)
    return out


def _session_chips_won(session_id: int, player_name: str) -> int:
    """Sum chips_won for one player across all hands in a session."""
    with _lock:
        rows = _conn.execute(
            "SELECT seats FROM hands WHERE session_id = ?", (session_id,)
        ).fetchall()
    total = 0
    for r in rows:
        for seat in json.loads(r["seats"]):
            if seat["name"] == player_name:
                total += seat["chips_won"]
    return total


def get_session(session_id: int) -> Optional[dict]:
    with _lock:
        row = _conn.execute(
            "SELECT * FROM sessions WHERE id = ?", (session_id,)
        ).fetchone()
    if not row:
        return None
    d = dict(row)
    d["opponents"] = json.loads(d["opponents"])
    d["train_mode"] = bool(d["train_mode"])
    return d


def get_session_for_owner(session_id: int,
                          installation_id: Optional[str]) -> Optional[dict]:
    """Return a session only when its owner exactly matches the API identity."""
    with _lock:
        row = _conn.execute(
            "SELECT * FROM sessions WHERE id = ? AND installation_id IS ?",
            (session_id, installation_id),
        ).fetchone()
    if not row:
        return None
    d = dict(row)
    d["opponents"] = json.loads(d["opponents"])
    d["train_mode"] = bool(d["train_mode"])
    return d


def delete_session(session_id: int) -> bool:
    """Delete a session and all its hands/actions/coach_notes (cascades).
    Returns True if a row was deleted."""
    with _lock:
        # FK ON DELETE CASCADE handles hands → actions/coach_notes
        cur = _conn.execute("DELETE FROM hands WHERE session_id = ?", (session_id,))
        cur2 = _conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
        _conn.commit()
        return cur2.rowcount > 0


def delete_session_for_owner(
    session_id: int, installation_id: Optional[str],
) -> bool:
    """Atomically delete a session only when its owner exactly matches."""
    with _lock:
        try:
            row = _conn.execute(
                "SELECT 1 FROM sessions WHERE id = ? AND installation_id IS ?",
                (session_id, installation_id),
            ).fetchone()
            if row is None:
                return False
            _conn.execute("DELETE FROM hands WHERE session_id = ?", (session_id,))
            cur = _conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
            _conn.commit()
            return cur.rowcount > 0
        except Exception:
            _conn.rollback()
            raise


def has_sessions_for_owner(installation_id: Optional[str]) -> bool:
    """Whether this exact identity has persisted session history."""
    with _lock:
        row = _conn.execute(
            "SELECT 1 FROM sessions WHERE installation_id IS ? LIMIT 1",
            (installation_id,),
        ).fetchone()
    return row is not None


def last_hand_ending_stacks(session_id: int) -> Optional[dict]:
    """Return {name: ending_stack} from the latest completed hand of `session_id`,
    or None if the session has no hands. Also returns the latest hand_number and
    button seat to drive 'continue' logic."""
    with _lock:
        row = _conn.execute(
            "SELECT hand_number, button_seat, seats FROM hands "
            "WHERE session_id = ? ORDER BY id DESC LIMIT 1",
            (session_id,),
        ).fetchone()
    if not row:
        return None
    seats = json.loads(row["seats"])
    return {
        "hand_number": row["hand_number"],
        "button_seat": row["button_seat"],
        "seats": seats,  # list of dicts with seat, name, personality, ending_stack, ...
    }


# ---------- hands + actions ----------

def insert_hand_and_actions(
    session_id: int,
    hand_number: int,
    started_at: str,
    button_seat: int,
    board: list[str],
    pot: int,
    winners: list[dict],
    seats: list[dict],
    actions: list[dict],
) -> int:
    """Atomically insert the hand and all its actions. Returns hand_id."""
    with _lock:
        cur = _conn.execute(
            "INSERT INTO hands (session_id, hand_number, started_at, button_seat, "
            "board, pot, winners, seats) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                session_id, hand_number, started_at, button_seat,
                " ".join(board), pot, json.dumps(winners), json.dumps(seats),
            ),
        )
        hand_id = cur.lastrowid
        for i, a in enumerate(actions):
            _conn.execute(
                "INSERT INTO actions (hand_id, seq, street, seat, name, action, "
                "amount, to_amount, pot_after, ai_reasoning) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    hand_id, i, a["street"], a["seat"], a["name"], a["action"],
                    a.get("amount", 0), a.get("to_amount", 0), a["pot_after"],
                    a.get("ai_reasoning"),
                ),
            )
        _conn.commit()
        return hand_id


def insert_hand_and_actions_for_owner(
    session_id: int,
    installation_id: Optional[str],
    hand_number: int,
    started_at: str,
    button_seat: int,
    board: list[str],
    pot: int,
    winners: list[dict],
    seats: list[dict],
    actions: list[dict],
) -> Optional[int]:
    """Atomically validate owner and persist one completed hand.

    Returns ``None`` for an unknown/foreign session without disclosing which.
    The caller's runtime lock provides the current in-memory idempotency guard.
    """
    with _lock:
        try:
            owner = _conn.execute(
                "SELECT 1 FROM sessions WHERE id = ? AND installation_id IS ?",
                (session_id, installation_id),
            ).fetchone()
            if owner is None:
                return None
            cur = _conn.execute(
                "INSERT INTO hands (session_id, hand_number, started_at, button_seat, "
                "board, pot, winners, seats) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    session_id, hand_number, started_at, button_seat,
                    " ".join(board), pot, json.dumps(winners), json.dumps(seats),
                ),
            )
            hand_id = cur.lastrowid
            for i, action in enumerate(actions):
                _conn.execute(
                    "INSERT INTO actions (hand_id, seq, street, seat, name, action, "
                    "amount, to_amount, pot_after, ai_reasoning) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        hand_id, i, action["street"], action["seat"], action["name"],
                        action["action"], action.get("amount", 0),
                        action.get("to_amount", 0), action["pot_after"],
                        action.get("ai_reasoning"),
                    ),
                )
            _conn.commit()
            return hand_id
        except Exception:
            _conn.rollback()
            raise


def get_hands_for_session(session_id: int) -> list[dict]:
    """Hands in a session, in chronological order."""
    with _lock:
        rows = _conn.execute(
            "SELECT * FROM hands WHERE session_id = ? ORDER BY id ASC",
            (session_id,),
        ).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        d["winners"] = json.loads(d["winners"])
        d["seats"] = json.loads(d["seats"])
        d["board"] = d["board"].split() if d["board"] else []
        out.append(d)
    return out


def get_actions_for_hand(hand_id: int) -> list[dict]:
    with _lock:
        rows = _conn.execute(
            "SELECT * FROM actions WHERE hand_id = ? ORDER BY seq ASC",
            (hand_id,),
        ).fetchall()
    return [dict(r) for r in rows]


# ---------- coach notes ----------

def get_coach_note(hand_id: int) -> Optional[str]:
    with _lock:
        row = _conn.execute(
            "SELECT note FROM coach_notes WHERE hand_id = ?", (hand_id,)
        ).fetchone()
    return row["note"] if row else None


def save_coach_note(hand_id: int, note: str) -> None:
    with _lock:
        _conn.execute(
            "INSERT OR REPLACE INTO coach_notes (hand_id, note, created_at) "
            "VALUES (?, ?, ?)",
            (hand_id, note, _now()),
        )
        _conn.commit()


def get_coach_note_for_owner(
    hand_id: int, installation_id: Optional[str],
) -> Optional[str]:
    with _lock:
        row = _conn.execute(
            "SELECT n.note FROM coach_notes n "
            "JOIN hands h ON h.id = n.hand_id "
            "JOIN sessions s ON s.id = h.session_id "
            "WHERE n.hand_id = ? AND s.installation_id IS ?",
            (hand_id, installation_id),
        ).fetchone()
    return row["note"] if row else None


def save_coach_note_for_owner(
    hand_id: int, installation_id: Optional[str], note: str,
) -> bool:
    """Persist a note only if the captured hand still belongs to the owner."""
    with _lock:
        try:
            row = _conn.execute(
                "SELECT 1 FROM hands h JOIN sessions s ON s.id = h.session_id "
                "WHERE h.id = ? AND s.installation_id IS ?",
                (hand_id, installation_id),
            ).fetchone()
            if row is None:
                return False
            _conn.execute(
                "INSERT OR REPLACE INTO coach_notes (hand_id, note, created_at) "
                "VALUES (?, ?, ?)",
                (hand_id, note, _now()),
            )
            _conn.commit()
            return True
        except Exception:
            _conn.rollback()
            raise


# ---------- bulk reads (for stats reconstruction at startup) ----------

def _decode_hand(row: sqlite3.Row) -> dict:
    hand = dict(row)
    hand["winners"] = json.loads(hand["winners"])
    hand["seats"] = json.loads(hand["seats"])
    hand["board"] = hand["board"].split() if hand["board"] else []
    return hand


def _hands_with_actions_locked(
    where_sql: str = "", params: tuple = (),
) -> list[tuple[dict, list[dict]]]:
    rows = _conn.execute(
        f"SELECT h.* FROM hands h {where_sql} ORDER BY h.id ASC", params,
    ).fetchall()
    hands = [_decode_hand(row) for row in rows]
    if not hands:
        return []
    by_hand: dict[int, list[dict]] = {hand["id"]: [] for hand in hands}
    hand_ids = [hand["id"] for hand in hands]
    # Stay below SQLite's variable limit for unusually long legacy sessions,
    # while retaining one DB-lock-consistent read across every chunk.
    for offset in range(0, len(hand_ids), 500):
        chunk = hand_ids[offset:offset + 500]
        placeholders = ",".join("?" for _ in chunk)
        action_rows = _conn.execute(
            "SELECT * FROM actions WHERE hand_id IN (" + placeholders + ") "
            "ORDER BY hand_id ASC, seq ASC",
            tuple(chunk),
        ).fetchall()
        for row in action_rows:
            action = dict(row)
            by_hand[action["hand_id"]].append(action)
    return [(hand, by_hand[hand["id"]]) for hand in hands]


def all_hands_with_actions(session_id: Optional[int] = None) -> list[tuple[dict, list[dict]]]:
    """For each hand (optionally filtered by session), return (hand_dict, actions_list).
    Used to rebuild StatsTracker state on startup or session switch."""
    with _lock:
        if session_id is None:
            return _hands_with_actions_locked()
        return _hands_with_actions_locked(
            "WHERE h.session_id = ?", (session_id,),
        )


def all_hands_with_actions_for_session_owner(
    session_id: int, installation_id: Optional[str],
) -> Optional[list[tuple[dict, list[dict]]]]:
    """Consistently read one session after an atomic ownership check."""
    with _lock:
        row = _conn.execute(
            "SELECT 1 FROM sessions WHERE id = ? AND installation_id IS ?",
            (session_id, installation_id),
        ).fetchone()
        if row is None:
            return None
        return _hands_with_actions_locked(
            "WHERE h.session_id = ?", (session_id,),
        )


def all_hands_with_actions_for_owner(
    installation_id: Optional[str],
) -> list[tuple[dict, list[dict]]]:
    """Return hands whose parent session exactly matches one API identity."""
    with _lock:
        return _hands_with_actions_locked(
            "JOIN sessions s ON s.id = h.session_id "
            "WHERE s.installation_id IS ?",
            (installation_id,),
        )


def clear_empty_sessions(installation_id: Optional[str],
                         exclude_session_id: Optional[int] = None) -> int:
    """Delete one identity's zero-hand sessions, preserving its active one."""
    with _lock:
        if exclude_session_id is None:
            cur = _conn.execute(
                "DELETE FROM sessions WHERE installation_id IS ? AND id NOT IN "
                "(SELECT DISTINCT session_id FROM hands)",
                (installation_id,),
            )
        else:
            cur = _conn.execute(
                "DELETE FROM sessions WHERE installation_id IS ? AND id != ? AND id NOT IN "
                "(SELECT DISTINCT session_id FROM hands)",
                (installation_id, exclude_session_id),
            )
        _conn.commit()
        return cur.rowcount


# ---------- anonymous product identity + training cloud cache ----------

def touch_installation(installation_id: str, locale: str = "en-US") -> dict:
    now = _now()
    with _lock:
        _conn.execute(
            "INSERT INTO installations (installation_id, created_at, last_seen_at, locale) "
            "VALUES (?, ?, ?, ?) ON CONFLICT(installation_id) DO UPDATE SET "
            "last_seen_at = excluded.last_seen_at, locale = excluded.locale",
            (installation_id, now, now, locale),
        )
        _conn.commit()
        row = _conn.execute(
            "SELECT * FROM installations WHERE installation_id = ?", (installation_id,)
        ).fetchone()
    return dict(row)


def get_installation(installation_id: str) -> Optional[dict]:
    with _lock:
        row = _conn.execute(
            "SELECT * FROM installations WHERE installation_id = ?", (installation_id,)
        ).fetchone()
    return dict(row) if row else None


def list_internal_installations() -> list[dict]:
    """Return only explicitly granted self-use installations."""
    with _lock:
        rows = _conn.execute(
            "SELECT installation_id, created_at, last_seen_at, tier, "
            "entitlement_expires_at FROM installations "
            "WHERE tier = 'internal' ORDER BY installation_id"
        ).fetchall()
    return [dict(row) for row in rows]


def set_entitlement(installation_id: str, tier: str,
                    expires_at: Optional[str]) -> dict:
    touch_installation(installation_id)
    with _lock:
        _conn.execute(
            "UPDATE installations SET tier = ?, entitlement_expires_at = ?, "
            "last_seen_at = ? WHERE installation_id = ?",
            (tier, expires_at, _now(), installation_id),
        )
        _conn.commit()
    return get_installation(installation_id)


def save_training_plan(installation_id: str, plan: dict) -> None:
    touch_installation(installation_id)
    with _lock:
        _conn.execute(
            "INSERT OR REPLACE INTO training_plans "
            "(plan_id, installation_id, payload, created_at, expires_at) VALUES (?, ?, ?, ?, ?)",
            (plan["plan_id"], installation_id, json.dumps(plan), plan["created_at"], plan["expires_at"]),
        )
        _conn.commit()


def latest_training_plan(installation_id: str) -> Optional[dict]:
    with _lock:
        row = _conn.execute(
            "SELECT payload FROM training_plans WHERE installation_id = ? "
            "ORDER BY created_at DESC LIMIT 1", (installation_id,)
        ).fetchone()
    return json.loads(row["payload"]) if row else None


def get_review_cache(installation_id: str, hash_value: str) -> Optional[dict]:
    with _lock:
        row = _conn.execute(
            "SELECT payload FROM review_cache WHERE installation_id = ? AND hand_hash = ?",
            (installation_id, hash_value),
        ).fetchone()
    return json.loads(row["payload"]) if row else None


def save_review_cache(installation_id: str, hash_value: str, review: dict) -> None:
    touch_installation(installation_id)
    with _lock:
        _conn.execute(
            "INSERT OR REPLACE INTO review_cache "
            "(hand_hash, installation_id, payload, created_at) VALUES (?, ?, ?, ?)",
            (hash_value, installation_id, json.dumps(review), _now()),
        )
        _conn.commit()


def quota_used(installation_id: str, quota_key: str, month_key: str) -> int:
    with _lock:
        row = _conn.execute(
            "SELECT used FROM quota_usage WHERE installation_id = ? AND month_key = ? "
            "AND quota_key = ?", (installation_id, month_key, quota_key)
        ).fetchone()
    return int(row["used"]) if row else 0


def consume_quota(installation_id: str, quota_key: str, month_key: str) -> int:
    touch_installation(installation_id)
    with _lock:
        _conn.execute(
            "INSERT INTO quota_usage (installation_id, month_key, quota_key, used) "
            "VALUES (?, ?, ?, 1) ON CONFLICT(installation_id, month_key, quota_key) "
            "DO UPDATE SET used = used + 1", (installation_id, month_key, quota_key)
        )
        _conn.commit()
        row = _conn.execute(
            "SELECT used FROM quota_usage WHERE installation_id = ? AND month_key = ? "
            "AND quota_key = ?", (installation_id, month_key, quota_key)
        ).fetchone()
    return int(row["used"])


def record_events(installation_id: str, events: list[dict]) -> int:
    touch_installation(installation_id)
    with _lock:
        for event in events:
            _conn.execute(
                "INSERT INTO product_events "
                "(installation_id, event_name, properties, occurred_at) VALUES (?, ?, ?, ?)",
                (
                    installation_id,
                    event["name"],
                    json.dumps(event.get("properties", {})),
                    event.get("occurred_at") or _now(),
                ),
            )
        _conn.commit()
    return len(events)
