from wordfreq import top_words

def test_basic():
    assert top_words("the cat the hat the end", 2) == [("the", 3), ("cat", 1)]

def test_case_and_ties():
    assert top_words("B a b A c", 3) == [("a", 2), ("b", 2), ("c", 1)]
