from pairs import count_pairs

def test_duplicates_count_index_pairs():
    assert count_pairs([2, 2, 2], 4) == 3

def test_no_self_pairs():
    assert count_pairs([3], 6) == 0

def test_empty_and_negative():
    assert count_pairs([], 1) == 0
    assert count_pairs([-2, 2, 0, 0], 0) == 2
