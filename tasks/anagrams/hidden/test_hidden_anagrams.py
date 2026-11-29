from anagrams import group_anagrams

def test_empty_inputs():
    assert group_anagrams([]) == []
    assert group_anagrams(["", ""]) == [["", ""]]

def test_case_sensitive():
    assert group_anagrams(["Ab", "ba", "ab"]) == [["Ab"], ["ab", "ba"]]

def test_duplicates_kept():
    assert group_anagrams(["x", "x"]) == [["x", "x"]]
