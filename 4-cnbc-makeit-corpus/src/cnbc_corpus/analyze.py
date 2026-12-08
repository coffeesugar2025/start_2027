import json
from collections import Counter
from .database import now_iso, record_issue
from .text import Lemmatizer, tokenize, make_context, is_content_ngram

CATEGORY_TERMS = {
 "business": {"business","company","revenue","profit","startup","founder","entrepreneur","employee","customer","market","strategy","investment","investor"},
 "finance": {"money","salary","budget","saving","debt","credit","loan","mortgage","stock","bond","portfolio","retirement","tax","wealth","income"},
 "workplace": {"work","job","career","boss","manager","colleague","coworker","office","employee","employer","promotion","resume","interview"},
 "technology": {"technology","tech","software","hardware","artificial","intelligence","ai","algorithm","data","app","platform","robot","automation","cybersecurity"},
 "education": {"school","college","university","student","teacher","degree","tuition","scholarship","classroom","education","learning"},
 "health": {"health","medical","doctor","hospital","therapy","mental","fitness","exercise","diet","sleep","wellness","insurance"},
 "family": {"family","parent","mother","father","child","children","baby","marriage","spouse","sibling","household"},
 "food_and_cooking": {"food","meal","cook","kitchen","recipe","restaurant","grocery","ingredient","breakfast","lunch","dinner","snack"},
 "travel": {"travel","trip","flight","hotel","vacation","airport","tourism","destination","旅"},
 "housing": {"house","home","rent","mortgage","apartment","housing","landlord","tenant","property","real_estate"},
 "marketing": {"marketing","advertising","brand","campaign","influencer","audience","social_media","promotion","content"},
 "personal_development": {"goal","habit","motivation","confidence","skill","practice","improve","growth","mindset","discipline"},
}
STOP_WORDS = {"a","an","the","and","or","but","if","to","of","in","on","at","for","with","from","by","as","is","am","are","was","were","be","been","being","i","me","my","we","us","our","you","your","he","him","his","she","her","it","they","them","their","this","that","these","those","what","which","who","how","when","where","why","not","do","does","did","have","has","had","will","would","can","could","just","very","also","so","than","then"}

def ensure_categories(conn):
    for slug in CATEGORY_TERMS:
        conn.execute("INSERT OR IGNORE INTO categories(slug,name) VALUES(?,?)",(slug,slug.replace("_"," ").title()))

def analyze(conn, min_ngram=2, max_ngram=4, context_window=90):
    ensure_categories(conn)
    lemmatizer = Lemmatizer()
    run_id = conn.execute(
        "INSERT INTO analysis_runs(engine_version,lemma_backend,config_json,started_at,status) VALUES(?,?,?,?,?)",
        ("2.0.0",lemmatizer.backend,json.dumps({"min_ngram":min_ngram,"max_ngram":max_ngram}),now_iso(),"running")
    ).lastrowid
    conn.execute("DELETE FROM word_occurrences")
    conn.execute("DELETE FROM phrase_occurrences")
    conn.execute("DELETE FROM word_forms")
    conn.execute("DELETE FROM vocabulary")
    conn.execute("DELETE FROM phrases")
    conn.execute("DELETE FROM vocabulary_categories")
    conn.execute("DELETE FROM category_evidence")
    conn.commit()

    segments = conn.execute("""SELECT s.*,d.source_type,d.id AS doc_id,d.title, a.id AS article_id
        FROM segments s JOIN documents d ON d.id=s.document_id
        LEFT JOIN articles a ON a.id=s.article_id ORDER BY s.document_id,s.segment_index""").fetchall()
    vocab_cache, form_cache, phrase_cache = {}, {}, {}
    word_counts, phrase_counts = Counter(), Counter()
    for seg in segments:
        text = seg["text"]
        toks = tokenize(text, lemmatizer)
        for i,t in enumerate(toks):
            lemma = t.lemma or t.normalized
            if lemma not in vocab_cache:
                vocab_cache[lemma] = conn.execute(
                    "INSERT INTO vocabulary(lemma,first_seen_at) VALUES(?,?)",(lemma,now_iso())
                ).lastrowid
            vid = vocab_cache[lemma]
            form_key=(vid,t.surface)
            if form_key not in form_cache:
                form_cache[form_key] = conn.execute(
                    "INSERT INTO word_forms(vocabulary_id,surface_form,normalized_form) VALUES(?,?,?)",
                    (vid,t.surface,t.normalized)
                ).lastrowid
            context = make_context(text,t.start,t.end,context_window)
            conn.execute("""INSERT INTO word_occurrences(vocabulary_id,word_form_id,document_id,article_id,
                segment_id,token_index,char_start,char_end,context) VALUES(?,?,?,?,?,?,?,?,?)""",
                (vid,form_cache[form_key],seg["document_id"],seg["article_id"],seg["id"],i,t.start,t.end,context))
            word_counts[(lemma,t.surface)] += 1
            for category, terms in CATEGORY_TERMS.items():
                if lemma in terms or t.normalized in terms:
                    cid = conn.execute("SELECT id FROM categories WHERE slug=?",(category,)).fetchone()["id"]
                    conn.execute("INSERT OR IGNORE INTO vocabulary_categories(vocabulary_id,category_id,confidence,method) VALUES(?,?,?,?)",
                                 (vid,cid,0.65,"lexicon_exact"))
                    conn.execute("INSERT INTO category_evidence(vocabulary_id,category_id,segment_id,evidence_text) VALUES(?,?,?,?)",
                                 (vid,cid,seg["id"],context[:300]))
        # Build n-grams from adjacent original tokens, before any stop-word filtering.
        for n in range(min_ngram,max_ngram+1):
            for i in range(0,len(toks)-n+1):
                group=toks[i:i+n]
                if not is_content_ngram(group):
                    continue
                phrase=" ".join(x.normalized for x in group)
                if phrase not in phrase_cache:
                    phrase_cache[phrase] = conn.execute(
                        "INSERT INTO phrases(phrase,n) VALUES(?,?)",(phrase,n)
                    ).lastrowid
                pid=phrase_cache[phrase]
                start,end=group[0].start,group[-1].end
                conn.execute("""INSERT INTO phrase_occurrences(phrase_id,document_id,article_id,segment_id,
                    token_start,char_start,char_end,context) VALUES(?,?,?,?,?,?,?,?)""",
                    (pid,seg["document_id"],seg["article_id"],seg["id"],i,start,end,make_context(text,start,end,context_window)))
                phrase_counts[phrase]+=1
    conn.execute("UPDATE analysis_runs SET completed_at=?,status='completed' WHERE id=?",(now_iso(),run_id))
    conn.commit()
    return {"run_id":run_id,"lemma_backend":lemmatizer.backend,"segments_analyzed":len(segments),
            "unique_lemmas":len(vocab_cache),"unique_phrases":len(phrase_cache),
            "word_occurrences":sum(word_counts.values()),"phrase_occurrences":sum(phrase_counts.values())}
