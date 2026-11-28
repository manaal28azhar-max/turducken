from primes import count_primes

def test_small():
    assert count_primes(10) == 4
    assert count_primes(2) == 0
    assert count_primes(3) == 1

def test_hundred():
    assert count_primes(100) == 25

def test_thousand():
    assert count_primes(1000) == 168
