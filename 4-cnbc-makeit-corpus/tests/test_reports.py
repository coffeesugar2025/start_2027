from cnbc_corpus.database import connect, initialize
from cnbc_corpus.reports import export_reports


def test_export_reports_sorts_advanced_candidates_without_type_error(tmp_path):
    conn = connect(tmp_path / "reports.sqlite3")
    initialize(conn)

    for i in (1, 2):
        conn.execute(
            "INSERT INTO source_files(path,filename,source_type,sha256,byte_size,status,imported_at) VALUES(?,?,?,?,?,?,?)",
            (f"/data/{i}.srt", f"{i}.srt", "srt", f"hash-{i}", 10, "completed", "2026-01-01T00:00:00+00:00"),
        )
        source_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO documents(source_file_id,title,source_type,created_at) VALUES(?,?,?,?)",
            (source_id, f"Document {i}", "srt", "2026-01-01T00:00:00+00:00"),
        )
        doc_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO articles(document_id,article_index,title,split_method) VALUES(?,?,?,?)",
            (doc_id, 1, f"Article {i}", "test"),
        )
        article_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute(
            "INSERT INTO segments(document_id,article_id,segment_index,segment_type,text) VALUES(?,?,?,?,?)",
            (doc_id, article_id, 1, "caption", "Discretionary psychological flexibility"),
        )
        segment_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

        for lemma in ("discretionary", "psychological", "flexibility"):
            conn.execute("INSERT OR IGNORE INTO vocabulary(lemma,first_seen_at) VALUES(?,?)", (lemma, "2026-01-01"))
            vocab_id = conn.execute("SELECT id FROM vocabulary WHERE lemma=?", (lemma,)).fetchone()[0]
            conn.execute(
                "INSERT OR IGNORE INTO word_forms(vocabulary_id,surface_form,normalized_form) VALUES(?,?,?)",
                (vocab_id, lemma, lemma),
            )
            form_id = conn.execute(
                "SELECT id FROM word_forms WHERE vocabulary_id=? AND surface_form=?", (vocab_id, lemma)
            ).fetchone()[0]
            conn.execute(
                "INSERT INTO word_occurrences(vocabulary_id,word_form_id,document_id,article_id,segment_id,token_index,char_start,char_end,context) VALUES(?,?,?,?,?,?,?,?,?)",
                (vocab_id, form_id, doc_id, article_id, segment_id, 0, 0, len(lemma), f"Example context: {lemma}"),
            )

        conn.execute("INSERT OR IGNORE INTO phrases(phrase,n) VALUES(?,?)", ("psychological flexibility", 2))
        phrase_id = conn.execute(
            "SELECT id FROM phrases WHERE phrase=?", ("psychological flexibility",)
        ).fetchone()[0]
        conn.execute(
            "INSERT INTO phrase_occurrences(phrase_id,document_id,article_id,segment_id,token_start,char_start,char_end,context) VALUES(?,?,?,?,?,?,?,?)",
            (phrase_id, doc_id, article_id, segment_id, 0, 0, 30, "Example context: psychological flexibility"),
        )

    conn.commit()
    result = export_reports(conn, tmp_path / "out")
    assert result["reports"] == 9
    assert (tmp_path / "out" / "advanced_word_candidates.csv").exists()
    assert (tmp_path / "out" / "advanced_phrase_candidates.csv").exists()
    conn.close()
