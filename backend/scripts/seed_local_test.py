"""Seed TWO isolated fictional test accounts in a SEPARATE local SQLite DB.

Safety guarantees:
- Refuses to modify the teammate's production/default `backend/conversely.db`.
- Creates/updates `backend/local_test.db` (strictly gitignored via `*.db`).
- Writes generated session tokens ONLY to gitignored `backend/local_test_sessions.json`.
- Does NOT weaken or bypass any production authentication endpoint.
"""

from __future__ import annotations

import json
import secrets
import sys
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from db import DB_PATH, get_connection, init_db  # noqa: E402

TEST_DB_PATH = BACKEND_DIR / "local_test.db"
SESSIONS_FILE = BACKEND_DIR / "local_test_sessions.json"


def seed() -> dict:
    if TEST_DB_PATH.resolve() == DB_PATH.resolve():
        raise RuntimeError("Refusing to write test accounts to default conversely.db!")

    init_db(TEST_DB_PATH)
    now_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    now_epoch = int(time.time())

    accounts = [
        {
            "key": "assisted",
            "id": "local_assisted_1",
            "phone_number": "+919000000001",
            "display_name": "Srishti Test",
            "bio": "Local test assisted user",
        },
        {
            "key": "regular",
            "id": "local_regular_2",
            "phone_number": "+919000000002",
            "display_name": "Dr Sharma Clinic",
            "bio": "Local test regular participant",
        },
    ]

    output: dict = {"db_path": str(TEST_DB_PATH), "accounts": {}}
    with get_connection(TEST_DB_PATH) as conn:
        for acct in accounts:
            conn.execute(
                """
                INSERT INTO users (id, phone_number, display_name, bio, avatar_url, created_at)
                VALUES (?, ?, ?, ?, NULL, ?)
                ON CONFLICT(id) DO UPDATE SET
                    phone_number = excluded.phone_number,
                    display_name = excluded.display_name,
                    bio = excluded.bio
                """,
                (acct["id"], acct["phone_number"], acct["display_name"], acct["bio"], now_iso),
            )
            conn.execute("INSERT OR IGNORE INTO user_settings (user_id) VALUES (?)", (acct["id"],))
            # Reuse existing token if present so open browser URLs stay valid across reruns
            existing = conn.execute(
                "SELECT token FROM sessions WHERE user_id = ? ORDER BY created_at DESC LIMIT 1",
                (acct["id"],),
            ).fetchone()
            token = existing["token"] if existing else secrets.token_urlsafe(24)
            if not existing:
                conn.execute(
                    "INSERT INTO sessions (token, user_id, created_at) VALUES (?, ?, ?)",
                    (token, acct["id"], now_epoch),
                )
            output["accounts"][acct["key"]] = {
                "id": acct["id"],
                "phoneNumber": acct["phone_number"],
                "displayName": acct["display_name"],
                "accessToken": token,
            }
        conn.commit()

    SESSIONS_FILE.write_text(json.dumps(output, indent=2), encoding="utf-8")
    return output


if __name__ == "__main__":
    data = seed()
    print(f"Seeded 2 isolated test accounts into {data['db_path']}")
    for k, v in data["accounts"].items():
        print(f"  {k}: id={v['id']} phone={v['phoneNumber']} name={v['displayName']} (token saved to {SESSIONS_FILE.name})")
