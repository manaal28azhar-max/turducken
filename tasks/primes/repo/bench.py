import json, time
from primes import count_primes
t = time.perf_counter()
for _ in range(3):
    assert count_primes(6000) == 783
print(json.dumps({"seconds": round(time.perf_counter() - t, 5)}))
