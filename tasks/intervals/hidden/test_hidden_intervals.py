from intervals import merge_intervals

def test_empty():
    assert merge_intervals([]) == []

def test_touching_merge():
    assert merge_intervals([[1, 2], [2, 3]]) == [[1, 3]]

def test_nested_and_unsorted():
    assert merge_intervals([[5, 6], [1, 9], [0, 0]]) == [[0, 0], [1, 9]]

def test_does_not_mutate_input():
    x = [[1, 4], [2, 3]]
    merge_intervals(x)
    assert x == [[1, 4], [2, 3]]
