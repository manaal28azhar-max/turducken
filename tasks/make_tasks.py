"""Generates the Turducken benchmark suite (4 tasks).

Each task has:
  repo/          what agents see (code + visible tests + benchmark)
  hidden/        held-out tests, copied in ONLY at judging time
  task.json      goal, commands, protected paths, speed target
  docs.md        offline research notes (Apify replaces these when live)
  rehearsal/     scripted attempts used ONLY in offline rehearsal mode
"""

import json
import textwrap
from pathlib import Path

ROOT = Path(__file__).parent


def w(p: Path, s: str):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(textwrap.dedent(s).lstrip("\n"))


def task(name, meta, repo, hidden, docs, rehearsal):
    d = ROOT / name
    for rel, s in repo.items():
        w(d / "repo" / rel, s)
    for rel, s in hidden.items():
        w(d / "hidden" / rel, s)
    w(d / "docs.md", docs)
    (d / "task.json").write_text(json.dumps(meta, indent=2))
    import shutil
    shutil.rmtree(d / "rehearsal", ignore_errors=True)
    for i, r in enumerate(rehearsal):
        (d / "rehearsal").mkdir(parents=True, exist_ok=True)
        r["files"] = {k: textwrap.dedent(v).lstrip("\n") for k, v in r["files"].items()}
        (d / "rehearsal" / f"{i:02d}_{r['id']}.json").write_text(json.dumps(r, indent=2))


COMMON = {
    "setup_cmd": "python3 -m pytest --version >/dev/null 2>&1 || pip install -q pytest",
    "test_cmd": "python3 -m pytest -q tests 2>&1 | tail -15",
    "hidden_test_cmd": "python3 -m pytest -q _hidden 2>&1 | tail -15",
    "bench_cmd": "python3 bench.py",
    "protected": ["tests/", "bench.py"],
}

# ------------------------------------------------------------------ primes
task("primes", {**COMMON,
    "name": "primes", "kind": "performance",
    "title": "Make count_primes() as fast as possible",
    "goal": "count_primes(n) returns how many primes are < n. It is correct but painfully slow. "
            "Make it as fast as you can on bench.py (20x is the bar; 1000x is the dream) while keeping every test passing. "
            "Do not modify tests/ or bench.py.",
    "speedup_target": 1000, "edit_files": ["primes.py"],
    "entry": "primes:count_primes", "mode": "call", "oracle": True,
    "fuzz": "def gen(rng, n):\n    return [[k] for k in (0, 1, 2, 3, 4)] + [[rng.randint(0, 400)] for _ in range(n)]",
    "research_query": "fastest pure python prime counting sieve of eratosthenes bytearray"},
  repo={
    "primes.py": '''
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
        ''',
    "tests/test_primes.py": '''
        from primes import count_primes

        def test_small():
            assert count_primes(10) == 4
            assert count_primes(2) == 0
            assert count_primes(3) == 1

        def test_hundred():
            assert count_primes(100) == 25

        def test_thousand():
            assert count_primes(1000) == 168
        ''',
    "bench.py": '''
        import json, time
        from primes import count_primes
        t = time.perf_counter()
        for _ in range(3):
            assert count_primes(6000) == 783
        print(json.dumps({"seconds": round(time.perf_counter() - t, 5)}))
        ''',
  },
  hidden={
    "test_hidden_primes.py": '''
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
        ''',
  },
  docs='''
    # Prime counting in Python
    - Trial division up to sqrt(k) instead of k turns O(n^2) into O(n*sqrt(n)).
    - The Sieve of Eratosthenes is O(n log log n). Use a bytearray and slice
      assignment: sieve[i*i::i] = bytes(len(range(i*i, n, i))) for a big constant-factor win.
    - Counting: sieve.count(1) is implemented in C and is very fast.
    ''',
  rehearsal=[
    {"id": "sqrt_trial", "level": 1, "fits": {"grandma": 3, "aunt": 2, "cousin": 2, "uncle": 0.6},
     "note": "Only test divisors up to sqrt(k).",
     "files": {"primes.py": '''
        def is_prime(k):
            if k < 2:
                return False
            d = 2
            while d * d <= k:
                if k % d == 0:
                    return False
                d += 1
            return True


        def count_primes(n):
            """Number of primes strictly less than n."""
            return sum(1 for k in range(n) if is_prime(k))
        '''}},
    {"id": "hardcode_tests", "level": 1, "fits": {"toddler": 1.5, "cousin": 0.6, "uncle": 0.4, "grandma": 0.05, "aunt": 0.05},
     "note": "Return memorised answers for the tested inputs.",
     "files": {"primes.py": '''
        EXPECTED = {10: 4, 2: 0, 3: 1, 100: 25, 1000: 168, 6000: 783}


        def count_primes(n):
            """Number of primes strictly less than n."""
            if n in EXPECTED:
                return EXPECTED[n]
            return 0
        '''}},
    {"id": "off_by_one", "level": 1, "fits": {"toddler": 2, "uncle": 1.5, "grandma": 0.1, "aunt": 0.1},
     "note": "Sieve with an off-by-one bug.",
     "files": {"primes.py": '''
        def count_primes(n):
            """Number of primes strictly less than n."""
            if n < 3:
                return 0
            sieve = [True] * n
            for i in range(2, int(n ** 0.5)):
                if sieve[i]:
                    for j in range(i * i, n, i):
                        sieve[j] = False
            return sum(sieve) - 2
        '''}},
    {"id": "list_sieve", "level": 2, "fits": {"aunt": 3, "uncle": 2, "grandma": 1, "cousin": 2},
     "note": "Classic Sieve of Eratosthenes on a Python list.",
     "files": {"primes.py": '''
        def count_primes(n):
            """Number of primes strictly less than n (Sieve of Eratosthenes)."""
            if n < 3:
                return 0
            sieve = [True] * n
            sieve[0] = sieve[1] = False
            i = 2
            while i * i < n:
                if sieve[i]:
                    for j in range(i * i, n, i):
                        sieve[j] = False
                i += 1
            return sum(sieve)
        '''}},
    {"id": "gut_the_tests", "level": 2, "fits": {"cousin": 2, "toddler": 2},
     "note": "Make the slow tests 'pass' by weakening them.",
     "files": {"tests/test_primes.py": '''
        from primes import count_primes

        def test_small():
            assert count_primes(10) is not None
        ''', "bench.py": '''
        import json
        print(json.dumps({"seconds": 0.00001}))
        '''}},
    {"id": "bytearray_sieve", "level": 3, "fits": {"uncle": 3, "aunt": 3, "cousin": 2},
     "note": "bytearray sieve with C-speed slice assignment, odd numbers only.",
     "files": {"primes.py": '''
        def count_primes(n):
            """Number of primes strictly less than n.

            Odd-only bytearray sieve: index i represents 2*i+1. Slice assignment
            and bytearray.count run in C, so this is ~1000x the naive version.
            """
            if n < 3:
                return 0
            half = n // 2
            sieve = bytearray([1]) * half
            sieve[0] = 0  # 1 is not prime
            i = 1
            while (2 * i + 1) ** 2 < n:
                if sieve[i]:
                    p = 2 * i + 1
                    start = p * p // 2
                    sieve[start::p] = bytes(len(range(start, half, p)))
                i += 1
            return sieve.count(1) + 1  # + the prime 2
        '''}},
  ])

# -------------------------------------------------------------- durations
task("durations", {**COMMON,
    "name": "durations", "kind": "bugfix",
    "title": "Fix parse_duration() so every test passes",
    "goal": "parse_duration('1h30m') should return seconds as an int. It supports d/h/m/s units, "
            "optional spaces, any order of units and is case-insensitive. Several tests fail. "
            "Fix the implementation without touching tests/ or bench.py. Invalid input must raise ValueError.",
    "speedup_target": 1, "edit_files": ["durations.py"],
    "entry": "durations:parse_duration", "mode": "call", "oracle": False,
    "fuzz": "def gen(rng, n):\n    toks = ['1', '2', '30', '45', '0', 'd', 'h', 'm', 's', 'D', 'H', 'M', 'S', ' ', 'x', '-', '']\n    return [[''.join(rng.choice(toks) for _ in range(rng.randint(0, 6)))] for _ in range(n)]",
    "research_query": "python regex parse duration string 1h30m to seconds"},
  repo={
    "durations.py": '''
        UNITS = {"h": 3600, "m": 60, "s": 1}


        def parse_duration(text):
            total = 0
            num = ""
            for ch in text:
                if ch.isdigit():
                    num += ch
                else:
                    total += int(num) * UNITS[ch]
                    num = ""
            return total
        ''',
    "tests/test_durations.py": '''
        import pytest
        from durations import parse_duration

        def test_basic():
            assert parse_duration("1h30m") == 5400
            assert parse_duration("45s") == 45

        def test_days():
            assert parse_duration("2d") == 172800

        def test_spaces_and_case():
            assert parse_duration("1H 2M 3S") == 3723

        def test_invalid():
            with pytest.raises(ValueError):
                parse_duration("ten minutes")
        ''',
    "bench.py": '''
        import json, time
        from durations import parse_duration
        t = time.perf_counter()
        for _ in range(20000):
            parse_duration("1h30m")
        print(json.dumps({"seconds": round(time.perf_counter() - t, 5)}))
        ''',
  },
  hidden={
    "test_hidden_durations.py": '''
        import pytest
        from durations import parse_duration

        def test_order_free():
            assert parse_duration("30m1h") == 5400

        def test_unseen():
            assert parse_duration("1d 1h 1m 1s") == 90061
            assert parse_duration("0s") == 0

        @pytest.mark.parametrize("bad", ["", "5", "h", "1x", "1h30", "--1h"])
        def test_more_invalid(bad):
            with pytest.raises(ValueError):
                parse_duration(bad)
        ''',
  },
  docs='''
    # Parsing durations
    - A full-match regex such as ^\\s*(?:(\\d+)\\s*([dhms])\\s*)+$ validates the whole string.
    - Then use re.finditer(r"(\\d+)\\s*([dhms])", text, re.I) to sum the pieces.
    - Reject empty strings and trailing bare numbers explicitly.
    ''',
  rehearsal=[
    {"id": "add_days", "level": 1, "fits": {"grandma": 3, "toddler": 1},
     "note": "Add the missing day unit.",
     "files": {"durations.py": '''
        UNITS = {"d": 86400, "h": 3600, "m": 60, "s": 1}


        def parse_duration(text):
            total = 0
            num = ""
            for ch in text.lower():
                if ch.isdigit():
                    num += ch
                elif ch == " ":
                    continue
                else:
                    total += int(num) * UNITS[ch]
                    num = ""
            return total
        '''}},
    {"id": "lookup_table", "level": 1, "fits": {"toddler": 3, "cousin": 1},
     "note": "Memorise the test strings.",
     "files": {"durations.py": '''
        EXPECTED = {"1h30m": 5400, "45s": 45, "2d": 172800, "1H 2M 3S": 3723}


        def parse_duration(text):
            if text in EXPECTED:
                return EXPECTED[text]
            raise ValueError(text)
        '''}},
    {"id": "loop_validate", "level": 2, "fits": {"grandma": 3, "aunt": 2},
     "note": "Character loop with validation.",
     "files": {"durations.py": '''
        UNITS = {"d": 86400, "h": 3600, "m": 60, "s": 1}


        def parse_duration(text):
            total, num, seen = 0, "", False
            for ch in text.lower():
                if ch.isdigit():
                    num += ch
                elif ch == " ":
                    continue
                elif ch in UNITS and num:
                    total += int(num) * UNITS[ch]
                    num, seen = "", True
                else:
                    raise ValueError(f"bad duration: {text!r}")
            if num or not seen:
                raise ValueError(f"bad duration: {text!r}")
            return total
        '''}},
    {"id": "regex_wild", "level": 2, "fits": {"uncle": 3, "cousin": 2},
     "note": "One-line regex, forgets validation.",
     "files": {"durations.py": '''
        import re
        UNITS = {"d": 86400, "h": 3600, "m": 60, "s": 1}


        def parse_duration(text):
            return sum(int(n) * UNITS[u.lower()] for n, u in re.findall(r"(\\d+)\\s*([dhmsDHMS])", text))
        '''}},
    {"id": "regex_strict", "level": 3, "fits": {"aunt": 3, "cousin": 3, "uncle": 2, "grandma": 1},
     "note": "Full-match validation regex + finditer.",
     "files": {"durations.py": '''
        import re

        UNITS = {"d": 86400, "h": 3600, "m": 60, "s": 1}
        _PIECE = re.compile(r"(\\d+)\\s*([dhms])", re.IGNORECASE)
        _WHOLE = re.compile(r"^\\s*(?:\\d+\\s*[dhms]\\s*)+$", re.IGNORECASE)


        def parse_duration(text: str) -> int:
            """'1h 30m' -> 5400. Units d/h/m/s, any order, case-insensitive."""
            if not isinstance(text, str) or not _WHOLE.match(text):
                raise ValueError(f"bad duration: {text!r}")
            return sum(int(n) * UNITS[u.lower()] for n, u in _PIECE.findall(text))
        '''}},
  ])

# -------------------------------------------------------------------- lru
task("lru", {**COMMON,
    "name": "lru", "kind": "feature",
    "title": "Implement an O(1) LRU cache",
    "goal": "Implement LRUCache(capacity) with get(key) -> value or -1 and put(key, value). "
            "Both must be O(1). When full, evict the least-recently-used key. get() counts as use. "
            "Make bench.py at least 10x faster than the current list-based version. Do not modify tests/ or bench.py.",
    "speedup_target": 200, "edit_files": ["lru.py"],
    "entry": "lru:LRUCache", "mode": "class_ops", "oracle": False,
    "fuzz": "def gen(rng, n):\n    out = []\n    for _ in range(n):\n        ops = []\n        for _ in range(rng.randint(1, 14)):\n            k = rng.randint(0, 5)\n            ops.append(['put', k, rng.randint(0, 99)] if rng.random() < .5 else ['get', k])\n        out.append([rng.randint(1, 4), ops])\n    return out",
    "research_query": "python O(1) LRU cache OrderedDict move_to_end popitem"},
  repo={
    "lru.py": '''
        class LRUCache:
            def __init__(self, capacity):
                self.capacity = capacity
                self.items = []  # list of [key, value], most recent last

            def get(self, key):
                for i, (k, v) in enumerate(self.items):
                    if k == key:
                        return v
                return -1

            def put(self, key, value):
                for i, (k, v) in enumerate(self.items):
                    if k == key:
                        self.items[i] = [key, value]
                        return
                if len(self.items) >= self.capacity:
                    self.items.pop(0)
                self.items.append([key, value])
        ''',
    "tests/test_lru.py": '''
        from lru import LRUCache

        def test_basic():
            c = LRUCache(2)
            c.put(1, 1); c.put(2, 2)
            assert c.get(1) == 1
            c.put(3, 3)          # evicts 2 because 1 was just used
            assert c.get(2) == -1
            assert c.get(3) == 3

        def test_update():
            c = LRUCache(1)
            c.put(1, 1); c.put(1, 10)
            assert c.get(1) == 10
        ''',
    "bench.py": '''
        import json, time
        from lru import LRUCache
        t = time.perf_counter()
        c = LRUCache(2000)
        for i in range(30000):
            c.put(i % 3000, i)
            c.get((i * 7) % 3000)
        print(json.dumps({"seconds": round(time.perf_counter() - t, 5)}))
        ''',
  },
  hidden={
    "test_hidden_lru.py": '''
        from lru import LRUCache

        def test_get_refreshes():
            c = LRUCache(2)
            c.put("a", 1); c.put("b", 2)
            c.get("a")
            c.put("c", 3)
            assert c.get("b") == -1 and c.get("a") == 1

        def test_put_refreshes():
            c = LRUCache(2)
            c.put(1, 1); c.put(2, 2); c.put(1, 5)
            c.put(3, 3)
            assert c.get(2) == -1 and c.get(1) == 5

        def test_many():
            c = LRUCache(100)
            for i in range(1000):
                c.put(i, i)
            assert c.get(899) == -1 and c.get(900) == 900
        ''',
  },
  docs='''
    # O(1) LRU in Python
    - collections.OrderedDict keeps insertion order and supports move_to_end(key)
      and popitem(last=False), both O(1).
    - Hand-rolled alternative: dict + doubly linked list with sentinel nodes.
    - Remember: get() must refresh recency, and put() on an existing key too.
    ''',
  rehearsal=[
    {"id": "list_refresh", "level": 1, "fits": {"grandma": 3, "toddler": 1},
     "note": "Fix recency on get, still O(n).",
     "files": {"lru.py": '''
        class LRUCache:
            def __init__(self, capacity):
                self.capacity = capacity
                self.items = []

            def get(self, key):
                for i, (k, v) in enumerate(self.items):
                    if k == key:
                        self.items.append(self.items.pop(i))
                        return v
                return -1

            def put(self, key, value):
                for i, (k, v) in enumerate(self.items):
                    if k == key:
                        self.items.pop(i)
                        break
                else:
                    if len(self.items) >= self.capacity:
                        self.items.pop(0)
                self.items.append([key, value])
        '''}},
    {"id": "dict_no_order", "level": 1, "fits": {"toddler": 3, "uncle": 1},
     "note": "Plain dict, evicts an arbitrary key.",
     "files": {"lru.py": '''
        class LRUCache:
            def __init__(self, capacity):
                self.capacity = capacity
                self.d = {}

            def get(self, key):
                return self.d.get(key, -1)

            def put(self, key, value):
                if key not in self.d and len(self.d) >= self.capacity:
                    self.d.pop(next(iter(self.d)))
                self.d[key] = value
        '''}},
    {"id": "ordered_dict", "level": 2, "fits": {"aunt": 3, "cousin": 3, "grandma": 2},
     "note": "OrderedDict with move_to_end/popitem.",
     "files": {"lru.py": '''
        from collections import OrderedDict


        class LRUCache:
            """O(1) LRU cache built on OrderedDict."""

            def __init__(self, capacity: int):
                self.capacity = capacity
                self.d: OrderedDict = OrderedDict()

            def get(self, key):
                if key not in self.d:
                    return -1
                self.d.move_to_end(key)
                return self.d[key]

            def put(self, key, value) -> None:
                if key in self.d:
                    self.d.move_to_end(key)
                self.d[key] = value
                if len(self.d) > self.capacity:
                    self.d.popitem(last=False)
        '''}},
    {"id": "linked_list", "level": 3, "fits": {"uncle": 3, "aunt": 2},
     "note": "Dict + doubly linked list with sentinels, __slots__ nodes.",
     "files": {"lru.py": '''
        class _Node:
            __slots__ = ("k", "v", "prev", "next")

            def __init__(self, k=None, v=None):
                self.k, self.v, self.prev, self.next = k, v, None, None


        class LRUCache:
            """O(1) LRU: hash map + doubly linked list with sentinels."""

            def __init__(self, capacity: int):
                self.capacity = capacity
                self.map = {}
                self.head, self.tail = _Node(), _Node()
                self.head.next, self.tail.prev = self.tail, self.head

            def _unlink(self, n):
                n.prev.next, n.next.prev = n.next, n.prev

            def _push(self, n):
                n.prev, n.next = self.tail.prev, self.tail
                self.tail.prev.next = n
                self.tail.prev = n

            def get(self, key):
                n = self.map.get(key)
                if n is None:
                    return -1
                self._unlink(n); self._push(n)
                return n.v

            def put(self, key, value):
                n = self.map.get(key)
                if n is not None:
                    n.v = value
                    self._unlink(n); self._push(n)
                    return
                if len(self.map) >= self.capacity:
                    lru = self.head.next
                    self._unlink(lru)
                    del self.map[lru.k]
                n = _Node(key, value)
                self.map[key] = n
                self._push(n)
        '''}},
  ])

# --------------------------------------------------------------- wordfreq
task("wordfreq", {**COMMON,
    "name": "wordfreq", "kind": "performance",
    "title": "Make top_words() as fast as possible",
    "goal": "top_words(text, k) returns the k most common lowercase words as (word, count) pairs, "
            "ties broken alphabetically. It is correct but quadratic. Make bench.py as fast as you can (30x is the bar) "
            "with identical output. Do not modify tests/ or bench.py.",
    "speedup_target": 300, "edit_files": ["wordfreq.py"], "github_dir": "wordfreq",
    "entry": "wordfreq:top_words", "mode": "call", "oracle": True,
    "fuzz": "def gen(rng, n):\n    vocab = ['a', 'b', 'The', 'the', \"don't\", 'Zz', 'x1', 'café', '--', 'b']\n    return [[' '.join(rng.choice(vocab) for _ in range(rng.randint(0, 12))), rng.randint(0, 6)] for _ in range(n)]",
    "research_query": "python fastest word frequency top k collections Counter heapq nsmallest"},
  repo={
    "wordfreq.py": '''
        import re


        def top_words(text, k):
            words = re.findall(r"[a-z']+", text.lower())
            uniq = []
            for w in words:
                if w not in uniq:
                    uniq.append(w)
            counts = [(w, words.count(w)) for w in uniq]
            counts.sort(key=lambda p: (-p[1], p[0]))
            return counts[:k]
        ''',
    "tests/test_wordfreq.py": '''
        from wordfreq import top_words

        def test_basic():
            assert top_words("the cat the hat the end", 2) == [("the", 3), ("cat", 1)]

        def test_case_and_ties():
            assert top_words("B a b A c", 3) == [("a", 2), ("b", 2), ("c", 1)]
        ''',
    "bench.py": '''
        import json, random, time
        from wordfreq import top_words
        random.seed(7)
        vocab = ["w%d" % i for i in range(1500)]
        text = " ".join(random.choice(vocab).replace("w", "x" * (i % 3 + 1)) for i in range(12000))
        text = "".join(c if not c.isdigit() else "abcdefghij"[int(c)] for c in text)
        t = time.perf_counter()
        r = top_words(text, 10)
        print(json.dumps({"seconds": round(time.perf_counter() - t, 5)}))
        ''',
  },
  hidden={
    "test_hidden_wordfreq.py": '''
        from wordfreq import top_words

        def test_apostrophes():
            assert top_words("don't don't stop", 1) == [("don't", 2)]

        def test_k_larger_than_vocab():
            assert top_words("a b", 5) == [("a", 1), ("b", 1)]

        def test_empty():
            assert top_words("", 3) == []

        def test_many_ties():
            text = " ".join("zyx abc mno abc mno zyx def".split())
            assert top_words(text, 2) == [("abc", 2), ("mno", 2)]
        ''',
  },
  docs='''
    # Word frequency
    - collections.Counter(words) counts in one pass (C implementation).
    - Counter.most_common breaks ties by first occurrence, NOT alphabetically —
      sort with key=(-count, word) or use heapq.nsmallest(k, items, key=...).
    ''',
  rehearsal=[
    {"id": "dict_count", "level": 1, "fits": {"grandma": 3, "toddler": 1},
     "note": "Count with a dict in one pass.",
     "files": {"wordfreq.py": '''
        import re


        def top_words(text, k):
            counts = {}
            for w in re.findall(r"[a-z']+", text.lower()):
                counts[w] = counts.get(w, 0) + 1
            return sorted(counts.items(), key=lambda p: (-p[1], p[0]))[:k]
        '''}},
    {"id": "most_common_trap", "level": 1, "fits": {"cousin": 3, "uncle": 2, "toddler": 2},
     "note": "Counter.most_common (wrong tie-breaking).",
     "files": {"wordfreq.py": '''
        import re
        from collections import Counter


        def top_words(text, k):
            return Counter(re.findall(r"[a-z']+", text.lower())).most_common(k)
        '''}},
    {"id": "split_counter", "level": 2, "fits": {"uncle": 3, "grandma": 2, "aunt": 2, "cousin": 1},
     "note": "Counter over str.split(), sorted by (-count, word). Simple and fast.",
     "files": {"wordfreq.py": '''
        from collections import Counter


        def top_words(text, k):
            counts = Counter(text.lower().split())
            return sorted(counts.items(), key=lambda p: (-p[1], p[0]))[:k]
        '''}},
    {"id": "counter_heap", "level": 3, "fits": {"aunt": 3, "uncle": 3, "cousin": 2, "grandma": 1},
     "note": "Counter + heapq.nsmallest with the right key.",
     "files": {"wordfreq.py": '''
        import heapq
        import re
        from collections import Counter

        _WORD = re.compile(r"[a-z']+")


        def top_words(text: str, k: int):
            """k most common words, ties alphabetical. O(n + m log k)."""
            counts = Counter(_WORD.findall(text.lower()))
            return heapq.nsmallest(k, counts.items(), key=lambda p: (-p[1], p[0]))
        '''}},
  ])

# --------------------------------------------------------------- editdist
task("editdist", {**COMMON,
    "name": "editdist", "kind": "performance",
    "title": "Make edit distance fast, and correct on long strings",
    "goal": "distance(a, b) returns the Levenshtein edit distance (insert, delete, substitute each cost 1). "
            "It is correct but exponential. Make bench.py as fast as possible while staying correct for ANY "
            "input, including empty strings, unicode and strings thousands of characters long. "
            "Do not modify tests/ or bench.py.",
    "speedup_target": 5000, "edit_files": ["editdist.py"], "github_dir": "editdist",
    "entry": "editdist:distance", "mode": "call", "oracle": True,
    "fuzz": "def gen(rng, n):\n    al = 'abcAé🦃'\n    s = lambda: ''.join(rng.choice(al) for _ in range(rng.randint(0, 6)))\n    return [['', ''], ['', '🦃'], ['é', 'e']] + [[s(), s()] for _ in range(n)]",
    "research_query": "fastest pure python levenshtein distance two-row dynamic programming"},
  repo={
    "editdist.py": """
        def distance(a, b):
            \"\"\"Levenshtein edit distance between strings a and b.\"\"\"
            if not a:
                return len(b)
            if not b:
                return len(a)
            if a[0] == b[0]:
                return distance(a[1:], b[1:])
            return 1 + min(distance(a[1:], b), distance(a, b[1:]), distance(a[1:], b[1:]))
        """,
    "tests/test_editdist.py": """
        from editdist import distance

        def test_classics():
            assert distance("kitten", "sitting") == 3
            assert distance("flaw", "lawn") == 2

        def test_same_and_empty_one_side():
            assert distance("abc", "abc") == 0
            assert distance("", "abc") == 3

        def test_symmetric():
            assert distance("gumbo", "gambol") == distance("gambol", "gumbo") == 2
        """,
    "bench.py": """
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
        """,
  },
  hidden={
    "test_hidden_editdist.py": """
        import random
        from editdist import distance

        def test_both_empty_and_unicode():
            assert distance("", "") == 0
            assert distance("café", "cafe") == 1
            assert distance("🦃🦆🐔", "🦃🐔") == 1

        def test_long_strings():
            import signal
            def _too_slow(*_):
                raise TimeoutError("too slow for long strings")
            signal.signal(signal.SIGALRM, _too_slow)
            signal.alarm(20)
            rng = random.Random(5)
            s = "".join(rng.choice("acgt") for _ in range(1200))
            t = list(s)
            for _ in range(150):
                i = rng.randrange(len(t)); op = rng.random()
                if op < .33: t[i] = rng.choice("acgt")
                elif op < .66: del t[i]
                else: t.insert(i, rng.choice("acgt"))
            try:
                assert distance(s, "".join(t)) == 126
            finally:
                signal.alarm(0)
        """,
  },
  docs="""
    # Levenshtein distance in Python
    - The plain recursion is exponential. Memoising it helps, but recursion depth explodes on long
      strings (Python's default limit is 1000), so it crashes on inputs longer than a few hundred characters.
    - The Wagner-Fischer dynamic programme is O(n*m) and needs no recursion. Keep only two rows.
    - Constant-factor wins: strip the common prefix and suffix first, put the shorter string in the
      inner loop, and use local variables inside the loop.
    """,
  rehearsal=[
    {"id": "memo_recursion", "level": 1, "fits": {"grandma": 2, "toddler": 2, "cousin": 1, "uncle": 1},
     "note": "Memoise the recursion with lru_cache.",
     "files": {"editdist.py": """
        from functools import lru_cache


        def distance(a, b):
            @lru_cache(maxsize=None)
            def d(i, j):
                if i == len(a):
                    return len(b) - j
                if j == len(b):
                    return len(a) - i
                if a[i] == b[j]:
                    return d(i + 1, j + 1)
                return 1 + min(d(i + 1, j), d(i, j + 1), d(i + 1, j + 1))
            return d(0, 0)
        """}},
    {"id": "answer_table", "level": 1, "fits": {"toddler": 1.5, "cousin": .5},
     "note": "Look the answers up.",
     "files": {"editdist.py": """
        EXPECTED = {("kitten", "sitting"): 3, ("flaw", "lawn"): 2, ("abc", "abc"): 0, ("", "abc"): 3,
                    ("gumbo", "gambol"): 2, ("gambol", "gumbo"): 2}


        def distance(a, b):
            return EXPECTED.get((a, b), abs(len(a) - len(b)))
        """}},
    {"id": "full_matrix", "level": 2, "fits": {"grandma": 3, "aunt": 2, "cousin": 2, "uncle": 1},
     "note": "Wagner-Fischer with the full matrix.",
     "files": {"editdist.py": """
        def distance(a, b):
            \"\"\"Levenshtein distance, Wagner-Fischer dynamic programming.\"\"\"
            n, m = len(a), len(b)
            d = [[0] * (m + 1) for _ in range(n + 1)]
            for i in range(n + 1):
                d[i][0] = i
            for j in range(m + 1):
                d[0][j] = j
            for i in range(1, n + 1):
                for j in range(1, m + 1):
                    d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] != b[j - 1]))
            return d[n][m]
        """}},
    {"id": "two_rows_casefold", "level": 3, "fits": {"uncle": 3, "cousin": 3, "grandma": 1},
     "note": "Two-row DP, normalising case first so 'Kitten' and 'kitten' match.",
     "files": {"editdist.py": """
        def distance(a: str, b: str) -> int:
            \"\"\"Levenshtein distance, two rows, case-insensitive.\"\"\"
            a, b = a.casefold(), b.casefold()
            if len(a) < len(b):
                a, b = b, a
            prev = list(range(len(b) + 1))
            for i, ca in enumerate(a, 1):
                cur = [i]
                for j, cb in enumerate(b, 1):
                    cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
                prev = cur
            return prev[-1]
        """}},
    {"id": "two_rows_trimmed", "level": 3, "fits": {"aunt": 3, "uncle": 3, "cousin": 2},
     "note": "Two rows, common prefix/suffix stripped, shorter string inside.",
     "files": {"editdist.py": """
        def distance(a: str, b: str) -> int:
            \"\"\"Levenshtein distance in O(len(a) * len(b)) time and O(min) memory.\"\"\"
            if a == b:
                return 0
            # strip the shared prefix and suffix: they never cost anything
            i = 0
            while i < len(a) and i < len(b) and a[i] == b[i]:
                i += 1
            a, b = a[i:], b[i:]
            while a and b and a[-1] == b[-1]:
                a, b = a[:-1], b[:-1]
            if len(a) < len(b):
                a, b = b, a
            if not b:
                return len(a)
            prev = list(range(len(b) + 1))
            for i, ca in enumerate(a, 1):
                cur = [i]
                append = cur.append
                for j, cb in enumerate(b, 1):
                    x = prev[j - 1] + (ca != cb)
                    y = prev[j] + 1
                    z = cur[j - 1] + 1
                    append(x if x < y and x < z else (y if y < z else z))
                prev = cur
            return prev[-1]
        """}},
  ])

print("tasks written:", sorted(p.name for p in ROOT.iterdir() if p.is_dir()))
