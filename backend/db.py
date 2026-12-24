import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "conversely.db"


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path or DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(db_path: Path | None = None) -> None:
    with get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                phone_number TEXT UNIQUE NOT NULL,
                display_name TEXT,
                bio TEXT,
                avatar_url TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS otp_challenges (
                id TEXT PRIMARY KEY,
                phone_number TEXT NOT NULL,
                code_hash TEXT NOT NULL,
                expires_at INTEGER NOT NULL,
                verified INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                created_at INTEGER NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users (id)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS user_settings (
                user_id TEXT PRIMARY KEY,
                incoming_calls INTEGER NOT NULL DEFAULT 1,
                missed_calls INTEGER NOT NULL DEFAULT 1,
                ai_summaries INTEGER NOT NULL DEFAULT 1,
                product_updates INTEGER NOT NULL DEFAULT 0,
                discoverable_by_phone INTEGER NOT NULL DEFAULT 1,
                allow_ai_calls INTEGER NOT NULL DEFAULT 1,
                save_call_transcripts INTEGER NOT NULL DEFAULT 1,
                FOREIGN KEY (user_id) REFERENCES users (id)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS calls (
                id TEXT PRIMARY KEY,
                room_name TEXT UNIQUE NOT NULL,
                caller_id TEXT NOT NULL,
                recipient_id TEXT NOT NULL,
                mode TEXT NOT NULL,
                status TEXT NOT NULL,
                language TEXT NOT NULL DEFAULT 'en-IN',
                purpose TEXT,
                goal_text TEXT NOT NULL DEFAULT '',
                constraints_json TEXT NOT NULL DEFAULT '{}',
                tone TEXT,
                opening_message TEXT,
                additional_context TEXT,
                agent_dispatched INTEGER NOT NULL DEFAULT 0,
                agent_dispatch_id TEXT,
                started_at TEXT NOT NULL,
                accepted_at TEXT,
                ended_at TEXT,
                duration_seconds INTEGER,
                created_epoch INTEGER NOT NULL,
                updated_epoch INTEGER NOT NULL,
                FOREIGN KEY (caller_id) REFERENCES users (id),
                FOREIGN KEY (recipient_id) REFERENCES users (id)
            )
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_calls_caller_created
            ON calls (caller_id, created_epoch DESC)
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_calls_recipient_status
            ON calls (recipient_id, status, created_epoch DESC)
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS call_summaries (
                call_id TEXT PRIMARY KEY,
                goal TEXT NOT NULL,
                goal_status TEXT NOT NULL,
                confirmed_details_json TEXT NOT NULL DEFAULT '{}',
                tentative_offers_json TEXT NOT NULL DEFAULT '[]',
                rejected_offers_json TEXT NOT NULL DEFAULT '[]',
                disputed_items_json TEXT NOT NULL DEFAULT '[]',
                unresolved_items_json TEXT NOT NULL DEFAULT '[]',
                next_steps_json TEXT NOT NULL DEFAULT '[]',
                raw_summary_json TEXT NOT NULL DEFAULT '{}',
                received_at TEXT NOT NULL,
                FOREIGN KEY (call_id) REFERENCES calls (id)
            )
            """
        )
        conn.commit()
