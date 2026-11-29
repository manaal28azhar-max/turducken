from lis import longest_increasing

def test_basic():
    assert longest_increasing([10, 9, 2, 5, 3, 7, 101, 18]) == 4
    assert longest_increasing([0, 1, 0, 3, 2, 3]) == 4
