import json, random, time
from editdist import distance
random.seed(11)
alpha = "acgt"
pairs = [("".join(random.choice(alpha) for _ in range(random.randint(11, 12))),
          "".join(random.choice(alpha) for _ in range(random.randint(11, 12)))) for _ in range(12)]
t = time.perf_counter()
total = sum(distance(a, b) for a, b in pairs)
assert total == 92, total
print(json.dumps({"seconds": round(time.perf_counter() - t, 5)}))
