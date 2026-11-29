from editdist import distance

def test_classics():
    assert distance("kitten", "sitting") == 3
    assert distance("flaw", "lawn") == 2

def test_same_and_empty_one_side():
    assert distance("abc", "abc") == 0
    assert distance("", "abc") == 3

def test_symmetric():
    assert distance("gumbo", "gambol") == distance("gambol", "gumbo") == 2
