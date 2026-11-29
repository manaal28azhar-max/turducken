import json, random, time
from palindrome import longest_palindrome
random.seed(11)
s = ''.join(random.choice('ab') for _ in range(1800))
t = time.perf_counter()
r = longest_palindrome(s)
print(json.dumps({"seconds": round(time.perf_counter() - t, 5)}))
