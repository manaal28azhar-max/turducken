import json, random, time
from anagrams import group_anagrams
random.seed(11)
words = [''.join(random.choice('abcdefg') for _ in range(random.randint(1, 7))) for _ in range(6000)]
t = time.perf_counter()
r = group_anagrams(words)
print(json.dumps({"seconds": round(time.perf_counter() - t, 5)}))
