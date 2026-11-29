from palindrome import longest_palindrome

def test_empty_and_single():
    assert longest_palindrome("") == ""
    assert longest_palindrome("z") == "z"

def test_leftmost_tie():
    assert longest_palindrome("abc") == "a"
    assert longest_palindrome("xyzzyabba") == "yzzy"

def test_unicode():
    assert longest_palindrome("é🦃é") == "é🦃é"
