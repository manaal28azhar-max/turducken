from wordfreq import top_words

def test_apostrophes():
    assert top_words("don't don't stop", 1) == [("don't", 2)]

def test_k_larger_than_vocab():
    assert top_words("a b", 5) == [("a", 1), ("b", 1)]

def test_empty():
    assert top_words("", 3) == []

def test_many_ties():
    text = " ".join("zyx abc mno abc mno zyx def".split())
    assert top_words(text, 2) == [("abc", 2), ("mno", 2)]
