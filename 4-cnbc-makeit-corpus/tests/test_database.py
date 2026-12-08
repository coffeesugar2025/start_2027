from cnbc_corpus.database import connect, initialize
from cnbc_corpus.quality import run_checks

def test_database_initializes_with_foreign_keys(tmp_path):
    conn=connect(tmp_path/"test.sqlite3")
    initialize(conn)
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0]==1
    assert run_checks(conn)["passed"]
    conn.close()
