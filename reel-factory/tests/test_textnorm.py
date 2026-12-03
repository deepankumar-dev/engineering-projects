from reelfactory.textnorm import evidence_in_source, normalize, numbers_in


def test_curly_quotes_dashes_and_whitespace_are_unified():
    assert normalize("It’s a “golden” – repair  method") == 'It\'s a "golden" - repair method'


def test_nfkc_folds_compatibility_characters():
    assert normalize("ﬁnish ①") == "finish 1"  # fi ligature, circled digit


def test_real_evidence_matches_despite_typography():
    source = normalize("The bowl’s seams were filled with gold — a lacquer technique.")
    assert evidence_in_source("The bowl's seams were filled with gold - a lacquer technique.", source, 20)


def test_invented_evidence_rejected():
    source = normalize("The bowl's seams were filled with gold.")
    assert not evidence_in_source("The bowl's seams were filled with silver.", source, 10)


def test_short_evidence_rejected_even_if_present():
    assert not evidence_in_source("gold", normalize("filled with gold"), 20)


def test_case_matters():
    assert not evidence_in_source("FILLED WITH GOLD HERE", normalize("filled with gold here"), 10)


def test_numbers_ignore_thousands_separators():
    assert numbers_in("about 1,000 pieces in 1603") == {"1000", "1603"}
    assert numbers_in("no digits") == set()
