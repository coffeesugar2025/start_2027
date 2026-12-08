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
    assert 'advanced/domain' in reason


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
