from cnbc_corpus.advanced import score_word, score_phrase, band


def test_basic_function_word_is_excluded():
    score, reason = score_word('going', 311, 86, 197)
    assert score == 0
    assert 'excluded' in reason


def test_advanced_word_beats_generic_word():
    advanced, _ = score_word('discretionary', 8, 5, 197)
    generic, _ = score_word('people', 8, 5, 197)
    assert advanced > generic


def test_advanced_expression_scoring():
    score, reason = score_phrase('psychological flexibility', 2, 2, 197)
    assert score > 0
    assert 'lexical anchors' in reason


def test_boilerplate_is_excluded():
    score, _ = score_phrase('according to documents reviewed', 22, 7, 197)
    assert score == 0


def test_priority_band():
    assert band(70) == 'high-priority candidate'
    assert band(50) == 'review candidate'


def test_phrase_cut_at_function_word_boundary_is_excluded():
    score, _ = score_phrase('uncertainty of entrepreneurship to', 2, 2, 197)
    assert score == 0


def test_generic_high_frequency_phrase_not_high_priority():
    score, _ = score_phrase('right now', 81, 53, 197)
    assert score < 40


def test_word_length_alone_does_not_create_advanced_score():
    long_common, _ = score_word('opportunities', 36, 23, 197)
    short_common, _ = score_word('people', 36, 23, 197)
    assert long_common == 0
    assert short_common == 0


def test_specialist_term_gets_signal_without_length_bonus():
    score, reason = score_word('equity', 19, 15, 197)
    assert score >= 30
    assert 'specialist/domain' in reason


def test_generic_long_phrase_is_not_promoted():
    score, _ = score_phrase('social media', 92, 26, 197)
    assert score == 0


def test_uncurated_fourgram_sentence_fragment_is_excluded():
    score, _ = score_phrase('artificial intelligence says marni', 2, 2, 111)
    assert score == 0


def test_curated_business_expression_is_retained():
    score, reason = score_phrase('additional revenue streams', 3, 3, 197)
    assert score >= 40
    assert 'business_finance' in reason


def test_sentence_fragment_with_anchor_is_excluded():
    for phrase in ('felt artificial intelligence', 'age of artificial', 'annual revenue across 40', 'revenue dipped 18 year'):
        score, _ = score_phrase(phrase, 3, 2, 197)
        assert score == 0, phrase


def test_possessive_name_fragment_is_excluded():
    score, _ = score_phrase("about mcmiller's revenue", 3, 2, 197)
    assert score == 0


def test_numeric_fragment_is_excluded():
    score, _ = score_phrase('2026 earnings already according', 4, 2, 197)
    assert score == 0


def test_unverified_threegram_is_excluded():
    score, _ = score_phrase('boost future revenue', 3, 3, 197)
    assert score == 0


def test_domain_expression_type_is_available():
    from cnbc_corpus.advanced import classify_phrase
    assert classify_phrase('private equity') == 'business_finance'
    assert classify_phrase('psychological flexibility') == 'psychology_society'


def test_phrase_priority_uses_phrase_scale():
    from cnbc_corpus.advanced import phrase_band
    assert phrase_band(58) == 'high-priority candidate'
    assert phrase_band(50) == 'review candidate'


def test_company_name_fragment_is_not_a_learning_expression():
    score, _ = score_phrase('grounded superintelligence', 4, 2, 111)
    assert score == 0
