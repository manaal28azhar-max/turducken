from palindrome import longest_palindrome

def test_basic():
    assert longest_palindrome("babad") == "bab"
    assert longest_palindrome("cbbd") == "bb"
