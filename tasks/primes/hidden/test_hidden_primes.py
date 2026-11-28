from primes import count_primes

def test_edges():
    assert count_primes(0) == 0
    assert count_primes(1) == 0
    assert count_primes(4) == 2

def test_unseen_values():
    assert count_primes(500) == 95
    assert count_primes(7919) == 999
    assert count_primes(7920) == 1000

def test_big():
    assert count_primes(50_000) == 5133
