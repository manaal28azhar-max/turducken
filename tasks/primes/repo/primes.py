def is_prime(k):
    if k < 2:
        return False
    for d in range(2, k):
        if k % d == 0:
            return False
    return True


def count_primes(n):
    """Number of primes strictly less than n."""
    return sum(1 for k in range(n) if is_prime(k))
