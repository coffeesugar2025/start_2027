import sqlite3
from pathlib import Path
from datetime import datetime, timezone

SCHEMA_VERSION = 1

def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def connect(db_path):
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn

def initialize(conn):
    schema_path = Path(__file__).resolve().parents[2] / "schema.sql"
    if not schema_path.exists():
        # Installed-package fallback: schema is embedded next to this module's project root.
        schema_path = Path.cwd() / "schema.sql"
    if not schema_path.exists():
        raise FileNotFoundError("schema.sql not found; run from project root or use source checkout")
    conn.executescript(schema_path.read_text(encoding="utf-8"))
    exists = conn.execute("SELECT 1 FROM schema_migrations WHERE version=?", (SCHEMA_VERSION,)).fetchone()
    if not exists:
        conn.execute("INSERT INTO schema_migrations(version, applied_at) VALUES (?,?)",
                     (SCHEMA_VERSION, now_iso()))
    conn.commit()

def record_issue(conn, severity, code, message, source_file_id=None, document_id=None):
    conn.execute(
        """INSERT INTO quality_issues(source_file_id,document_id,severity,issue_code,message,created_at)
           VALUES(?,?,?,?,?,?)""",
        (source_file_id, document_id, severity, code, message, now_iso())
    )
