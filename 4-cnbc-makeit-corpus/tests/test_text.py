from cnbc_corpus.text import tokenize, parse_srt, parse_srt_timestamp, is_content_ngram

def test_tokenizer_preserves_contractions():
    toks=tokenize("I'm sure it’s not business.")
    assert [t.surface for t in toks] == ["I'm","sure","it's","not","business"]

def test_no_dangling_apostrophes():
    toks=tokenize("it's that's there's")
    assert [t.surface for t in toks] == ["it's","that's","there's"]

def test_srt_parser():
    s="1\n00:00:01,000 --> 00:00:02,500\nHello world!\n\n2\n00:00:03,000 --> 00:00:04,000\nMake a living."
    rows=parse_srt(s)
    assert len(rows)==2
    assert rows[0][0]==1000 and rows[0][1]==2500
    assert rows[1][2]=="Make a living."

def test_timestamp():
    assert parse_srt_timestamp("01:02:03,004")==3723004

def test_ngram_filter_does_not_require_stopword_deletion():
    toks=tokenize("make a living")
    assert is_content_ngram(toks)
