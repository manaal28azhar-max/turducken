# Prime counting in Python
- Trial division up to sqrt(k) instead of k turns O(n^2) into O(n*sqrt(n)).
- The Sieve of Eratosthenes is O(n log log n). Use a bytearray and slice
  assignment: sieve[i*i::i] = bytes(len(range(i*i, n, i))) for a big constant-factor win.
- Counting: sieve.count(1) is implemented in C and is very fast.
