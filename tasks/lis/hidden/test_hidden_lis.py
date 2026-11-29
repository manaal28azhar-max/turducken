from lis import longest_increasing

def test_empty():
    assert longest_increasing([]) == 0

def test_duplicates_are_not_increasing():
    assert longest_increasing([7, 7, 7, 7]) == 1
    assert longest_increasing([1, 2, 2, 3]) == 3

def test_negatives():
    assert longest_increasing([-5, -1, -3, 0]) == 3
