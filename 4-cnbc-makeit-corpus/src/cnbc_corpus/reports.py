import csv
from pathlib import Path
from .advanced import score_word, score_phrase, band, phrase_band, classify_word, classify_phrase

def _write(path, headers, rows):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("w",newline="",encoding="utf-8-sig") as f:
        w=csv.writer(f); w.writerow(headers); w.writerows(rows)

def export_reports(conn,out_dir):
    out=Path(out_dir); out.mkdir(parents=True,exist_ok=True)
    summary = [
      ("source_files",conn.execute("SELECT COUNT(*) FROM source_files").fetchone()[0]),
      ("documents",conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]),
      ("srt_documents",conn.execute("SELECT COUNT(*) FROM documents WHERE source_type='srt'").fetchone()[0]),
      ("docx_documents",conn.execute("SELECT COUNT(*) FROM documents WHERE source_type='docx'").fetchone()[0]),
      ("articles",conn.execute("SELECT COUNT(*) FROM articles").fetchone()[0]),
      ("segments",conn.execute("SELECT COUNT(*) FROM segments").fetchone()[0]),
      ("word_occurrences",conn.execute("SELECT COUNT(*) FROM word_occurrences").fetchone()[0]),
      ("unique_lemmas",conn.execute("SELECT COUNT(*) FROM vocabulary").fetchone()[0]),
      ("unique_phrases",conn.execute("SELECT COUNT(*) FROM phrases").fetchone()[0]),
      ("phrase_occurrences",conn.execute("SELECT COUNT(*) FROM phrase_occurrences").fetchone()[0]),
    ]
    _write(out/"corpus_summary.csv",["metric","value"],summary)
    docs=conn.execute("""SELECT d.id,d.title,d.source_type,s.filename,s.status,
       COUNT(DISTINCT a.id) article_count,COUNT(DISTINCT seg.id) segment_count,
       COUNT(DISTINCT wo.id) word_occurrences
       FROM documents d JOIN source_files s ON s.id=d.source_file_id
       LEFT JOIN articles a ON a.document_id=d.id
       LEFT JOIN segments seg ON seg.document_id=d.id
       LEFT JOIN word_occurrences wo ON wo.document_id=d.id
       GROUP BY d.id ORDER BY d.id""").fetchall()
    _write(out/"document_statistics.csv",["document_id","title","source_type","filename","status","article_count","segment_count","word_occurrences"],
       [[r[k] for k in r.keys()] for r in docs])
    words=conn.execute("""SELECT v.lemma,COUNT(*) frequency,COUNT(DISTINCT wo.document_id) document_count,
       COUNT(DISTINCT wo.article_id) article_count
       FROM vocabulary v JOIN word_occurrences wo ON wo.vocabulary_id=v.id
       GROUP BY v.id ORDER BY frequency DESC,v.lemma""").fetchall()
    _write(out/"word_frequency.csv",["lemma","frequency","document_count","article_count"],
       [[r["lemma"],r["frequency"],r["document_count"],r["article_count"]] for r in words])
    phrases=conn.execute("""SELECT p.phrase,p.n,COUNT(*) frequency,COUNT(DISTINCT po.document_id) document_count
       FROM phrases p JOIN phrase_occurrences po ON po.phrase_id=p.id
       GROUP BY p.id ORDER BY frequency DESC,p.phrase""").fetchall()
    _write(out/"phrase_frequency.csv",["phrase","n","frequency","document_count"],
       [[r["phrase"],r["n"],r["frequency"],r["document_count"]] for r in phrases])
    cats=conn.execute("""SELECT v.lemma,c.slug,c.name,vc.confidence,vc.method,COUNT(wo.id) frequency
       FROM vocabulary_categories vc JOIN vocabulary v ON v.id=vc.vocabulary_id
       JOIN categories c ON c.id=vc.category_id LEFT JOIN word_occurrences wo ON wo.vocabulary_id=v.id
       GROUP BY v.id,c.id ORDER BY c.slug,frequency DESC""").fetchall()
    _write(out/"vocabulary_by_category.csv",["lemma","category_slug","category_name","confidence","method","frequency"],
       [[r[k] for k in r.keys()] for r in cats])
    contexts=conn.execute("""SELECT v.lemma,wf.surface_form,d.title,d.source_type,a.title article_title,
       s.segment_index,wo.token_index,wo.context
       FROM word_occurrences wo JOIN vocabulary v ON v.id=wo.vocabulary_id
       JOIN word_forms wf ON wf.id=wo.word_form_id JOIN documents d ON d.id=wo.document_id
       LEFT JOIN articles a ON a.id=wo.article_id JOIN segments s ON s.id=wo.segment_id
       ORDER BY wo.id LIMIT 50000""").fetchall()
    _write(out/"word_contexts_sample.csv",["lemma","surface_form","document_title","source_type","article_title","segment_index","token_index","context"],
       [[r[k] for k in r.keys()] for r in contexts])
    # Evidence-led Advanced candidate reports with real corpus context.
    total_docs = conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
    words_all = conn.execute("""SELECT v.id,v.lemma,COUNT(*) frequency,
        COUNT(DISTINCT wo.document_id) document_count,COUNT(DISTINCT wo.article_id) article_count
        FROM vocabulary v JOIN word_occurrences wo ON wo.vocabulary_id=v.id
        GROUP BY v.id""").fetchall()
    advanced_words = []
    for r in words_all:
        score, reason = score_word(r["lemma"], r["frequency"], r["document_count"], total_docs)
        if score >= 35:
            ex = conn.execute("""SELECT wo.context,d.title,COALESCE(a.title,'') article_title
                FROM word_occurrences wo JOIN documents d ON d.id=wo.document_id
                LEFT JOIN articles a ON a.id=wo.article_id
                WHERE wo.vocabulary_id=? ORDER BY LENGTH(wo.context) DESC LIMIT 1""", (r["id"],)).fetchone()
            advanced_words.append((r["lemma"], score, band(score), classify_word(r["lemma"]), r["frequency"], r["document_count"], r["article_count"], reason,
                ex["context"] if ex else "", ex["title"] if ex else "", ex["article_title"] if ex else ""))
    advanced_words.sort(key=lambda x: (-float(x[1]), -int(x[4]), -int(x[5]), x[0]))
    _write(out/"advanced_word_candidates.csv", ["lemma","advanced_score","priority","vocabulary_type","frequency","document_count","article_count","score_reasons","example_context","document_title","article_title"], advanced_words)

    phrases_all = conn.execute("""SELECT p.id,p.phrase,p.n,COUNT(*) frequency,
        COUNT(DISTINCT po.document_id) document_count,COUNT(DISTINCT po.article_id) article_count
        FROM phrases p JOIN phrase_occurrences po ON po.phrase_id=p.id
        GROUP BY p.id""").fetchall()
    advanced_phrases = []
    for r in phrases_all:
        score, reason = score_phrase(r["phrase"], r["frequency"], r["document_count"], total_docs)
        if score >= 35:
            ex = conn.execute("""SELECT po.context,d.title,COALESCE(a.title,'') article_title
                FROM phrase_occurrences po JOIN documents d ON d.id=po.document_id
                LEFT JOIN articles a ON a.id=po.article_id
                WHERE po.phrase_id=? ORDER BY LENGTH(po.context) DESC LIMIT 1""", (r["id"],)).fetchone()
            advanced_phrases.append((r["phrase"], r["n"], score, phrase_band(score), classify_phrase(r["phrase"]), r["frequency"], r["document_count"], r["article_count"], reason,
                ex["context"] if ex else "", ex["title"] if ex else "", ex["article_title"] if ex else ""))
    advanced_phrases.sort(key=lambda x: (-float(x[2]), -int(x[5]), -int(x[6]), x[0]))
    _write(out/"advanced_phrase_candidates.csv", ["phrase","n","advanced_score","priority","expression_type","frequency","document_count","article_count","score_reasons","example_context","document_title","article_title"], advanced_phrases)

    q=conn.execute("""SELECT severity,issue_code,message,source_file_id,document_id,created_at
       FROM quality_issues ORDER BY id""").fetchall()
    _write(out/"quality_issues.csv",["severity","issue_code","message","source_file_id","document_id","created_at"],
       [[r[k] for k in r.keys()] for r in q])
    return {"output_dir":str(out.resolve()),"reports":9}
