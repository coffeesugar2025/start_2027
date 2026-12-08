from cnbc_corpus.ingest import split_docx_articles

def test_heading_based_article_split():
    paras=[("Article One","Heading 1"),("First paragraph","Normal"),
           ("Article Two","Heading 1"),("Second paragraph","Normal")]
    result=split_docx_articles(paras)
    assert len(result)==2
    assert result[0][0]=="Article One"
    assert result[1][0]=="Article Two"

def test_fallback_keeps_document_as_one_article():
    paras=[("paragraph one","Normal"),("paragraph two","Normal")]
    result=split_docx_articles(paras)
    assert len(result)==1
    assert result[0][2]=="single_document_fallback"
