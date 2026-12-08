import hashlib
import re
from pathlib import Path
from docx import Document as DocxDocument
from .database import now_iso, record_issue
from .text import parse_srt

def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def _docx_paragraphs(path):
    doc = DocxDocument(path)
    return [(p.text.strip(), p.style.name if p.style else "") for p in doc.paragraphs if p.text.strip()]

def split_docx_articles(paragraphs):
    """Split conservatively: Heading styles or explicit article separators begin new articles."""
    articles, current, title, method = [], [], None, "single_document_fallback"
    for text, style in paragraphs:
        is_heading = style.lower().startswith("heading") or style.lower() in {"title", "subtitle"}
        separator = bool(re.match(r"^(?:[-_=*]{3,}|article\s+\d+)\s*$", text, re.I))
        if is_heading and current:
            articles.append((title, current, "heading_style"))
            current, title, method = [], text, "heading_style"
            continue
        if is_heading and not current:
            title, method = text, "heading_style"
            continue
        if separator:
            if current:
                articles.append((title, current, "explicit_separator"))
            current, title, method = [], None, "explicit_separator"
            continue
        current.append(text)
    if current:
        articles.append((title, current, method))
    if not articles and paragraphs:
        articles = [(None, [p[0] for p in paragraphs], "single_document_fallback")]
    # A title-only document is still retained.
    if not articles and paragraphs:
        articles = [(paragraphs[0][0], [], "single_document_fallback")]
    return articles

def _insert_source(conn, path, source_type, force=False):
    digest = sha256_file(path)
    old = conn.execute("SELECT id FROM source_files WHERE sha256=?", (digest,)).fetchone()
    if old and not force:
        return None
    if old and force:
        conn.execute("DELETE FROM source_files WHERE id=?", (old["id"],))
    cur = conn.execute(
        """INSERT INTO source_files(path,filename,source_type,sha256,byte_size,status,imported_at)
           VALUES(?,?,?,?,?,'processing',?)""",
        (str(path.resolve()), path.name, source_type, digest, path.stat().st_size, now_iso())
    )
    return cur.lastrowid

def ingest_file(conn, path, source_type, force=False):
    source_id = _insert_source(conn, path, source_type, force)
    if source_id is None:
        return {"status":"skipped_duplicate","path":str(path)}
    try:
        if source_type == "srt":
            raw = path.read_text(encoding="utf-8-sig", errors="replace")
            cues = parse_srt(raw)
            title = path.stem
            cur = conn.execute(
                "INSERT INTO documents(source_file_id,title,source_type,created_at) VALUES(?,?,?,?)",
                (source_id,title,"srt",now_iso())
            )
            doc_id = cur.lastrowid
            art_id = conn.execute(
                "INSERT INTO articles(document_id,article_index,title,split_method) VALUES(?,?,?,?)",
                (doc_id,1,title,"srt_single_document")
            ).lastrowid
            for i,(start,end,body) in enumerate(cues,1):
                conn.execute(
                    """INSERT INTO segments(document_id,article_id,segment_index,segment_type,text,start_ms,end_ms)
                       VALUES(?,?,?,?,?,?,?)""",
                    (doc_id,art_id,i,"subtitle",body,start,end)
                )
            if not cues:
                record_issue(conn,"warning","EMPTY_OR_UNPARSEABLE_SRT","No valid subtitle cues parsed",source_id,doc_id)
            conn.execute("UPDATE source_files SET status='completed' WHERE id=?",(source_id,))
            return {"status":"imported","path":str(path),"documents":1,"articles":1,"segments":len(cues)}
        paragraphs = _docx_paragraphs(path)
        chunks = split_docx_articles(paragraphs)
        cur = conn.execute(
            "INSERT INTO documents(source_file_id,title,source_type,created_at) VALUES(?,?,?,?)",
            (source_id,path.stem,"docx",now_iso())
        )
        doc_id = cur.lastrowid
        segment_index = 0
        for article_index,(article_title,paras,method) in enumerate(chunks,1):
            art_id = conn.execute(
                "INSERT INTO articles(document_id,article_index,title,split_method) VALUES(?,?,?,?)",
                (doc_id,article_index,article_title,method)
            ).lastrowid
            for para in paras:
                segment_index += 1
                conn.execute(
                    """INSERT INTO segments(document_id,article_id,segment_index,segment_type,text)
                       VALUES(?,?,?,?,?)""",
                    (doc_id,art_id,segment_index,"paragraph",para)
                )
        if len(chunks) == 1 and chunks[0][2] == "single_document_fallback":
            record_issue(conn,"info","DOCX_NOT_SPLIT","No reliable article headings found; retained as one article",source_id,doc_id)
        conn.execute("UPDATE source_files SET status='completed' WHERE id=?",(source_id,))
        return {"status":"imported","path":str(path),"documents":1,"articles":len(chunks),"segments":segment_index}
    except Exception as exc:
        conn.execute("UPDATE source_files SET status='failed',error_message=? WHERE id=?",(str(exc),source_id))
        record_issue(conn,"error","IMPORT_FAILED",str(exc),source_id,None)
        raise

def ingest_directories(conn, srt_dir, docx_dir, force=False):
    results=[]
    for folder, ext, kind in [(Path(srt_dir),".srt","srt"),(Path(docx_dir),".docx","docx")]:
        if not folder.exists():
            continue
        for path in sorted(folder.rglob(f"*{ext}")):
            results.append(ingest_file(conn,path,kind,force))
    conn.commit()
    return results
