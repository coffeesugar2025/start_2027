from .database import record_issue

def run_checks(conn):
    fk = conn.execute("PRAGMA foreign_key_check").fetchall()
    integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
    checks = {
      "integrity_check": integrity,
      "foreign_key_violations": len(fk),
      "failed_source_files": conn.execute("SELECT COUNT(*) FROM source_files WHERE status='failed'").fetchone()[0],
      "empty_segments": conn.execute("SELECT COUNT(*) FROM segments WHERE TRIM(text)=''").fetchone()[0],
      "documents_without_articles": conn.execute("""SELECT COUNT(*) FROM documents d
          WHERE NOT EXISTS(SELECT 1 FROM articles a WHERE a.document_id=d.id)""").fetchone()[0],
      "articles_without_segments": conn.execute("""SELECT COUNT(*) FROM articles a
          WHERE NOT EXISTS(SELECT 1 FROM segments s WHERE s.article_id=a.id)""").fetchone()[0],
    }
    if fk:
        for row in fk:
            record_issue(conn,"error","FOREIGN_KEY_VIOLATION",str(tuple(row)))
    if integrity != "ok":
        record_issue(conn,"error","SQLITE_INTEGRITY_FAILURE",integrity)
    conn.commit()
    checks["passed"] = integrity == "ok" and len(fk) == 0 and checks["failed_source_files"] == 0
    return checks
