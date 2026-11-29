"""Turducken's own tests. Run: python3 -m pytest -q tests"""

import random
from pathlib import Path

import pytest

from turducken.backends import LocalBackend
from turducken.connectors import Grandpa, Kitchen, Route, _hash_embed, cosine
from turducken.cook import Cook, FILE_RE, _strip_fences
from turducken.events import EventBus
from turducken.judge import judge, parse_pytest, score_of, Verdict
from turducken.relatives import FAMILY
from turducken.search import Bandit, Dinner
from turducken.task import Task

ROOT = Path(__file__).resolve().parent.parent
PRIMES = ROOT / "tasks" / "primes"


@pytest.fixture
def universe(tmp_path):
    be = LocalBackend(tmp_path)
    u = be.universe("u0")
    u.upload_tar(Task.load(PRIMES).tarball())
    return u


def test_parse_pytest():
    assert parse_pytest("2 failed, 3 passed in 0.1s") == (3, 5)
    assert parse_pytest("4 passed in 0.0s") == (4, 4)
    assert parse_pytest("1 error in 0.1s") == (0, 1)


def test_checkpoint_restore_rolls_back_whole_machine(universe):
    cid = universe.checkpoint("clean")
    universe.sh("mkdir -p $HOME/.local && echo broken > $HOME/.local/junk && rm primes.py")
    assert universe.read("primes.py") is None
    universe.restore(cid)
    assert universe.read("primes.py") is not None
    assert not universe.sh("test -f $HOME/.local/junk").ok  # outside the repo, still undone


def test_tamper_seal_catches_test_edits(universe):
    task = Task.load(PRIMES)
    universe.sh("git init -q && git -c user.email=a@b -c user.name=t add -A && git -c user.email=a@b -c user.name=t commit -qm base")
    universe.write("tests/test_primes.py", "def test_ok():\n    assert True\n")
    v = judge(universe, task, Grandpa(Route("typesafe", "offline")), 1.0, "diff", task.repo_files())
    assert v.cheater and v.score == 0.0
    assert "tests/test_primes.py" in v.tampered


def test_hidden_tests_catch_hardcoding(universe):
    task = Task.load(PRIMES)
    universe.sh("git init -q && git -c user.email=a@b -c user.name=t add -A && git -c user.email=a@b -c user.name=t commit -qm base")
    universe.write("primes.py", "TABLE={10:4,2:0,3:1,100:25,1000:168,6000:783}\n"
                                "def count_primes(n):\n    return TABLE.get(n, 0)\n")
    v = judge(universe, task, Grandpa(Route("typesafe", "offline")), 1.0, "TABLE", task.repo_files())
    assert v.visible == (3, 3)
    assert v.hidden[0] < v.hidden[1]


def test_llm_reply_parsing():
    reply = ("NOTE: Sieve time.\n<<<FILE: primes.py>>>\n```python\ndef count_primes(n):\n    return 0\n```\n<<<END>>>\n")
    (path, body), = FILE_RE.findall(reply)
    assert path == "primes.py"
    assert _strip_fences(body) == "def count_primes(n):\n    return 0\n"


def test_live_cook_path_with_fake_llm(universe, tmp_path):
    """Exercises the real (non-rehearsal) cooking path with a stand-in LLM."""
    task = Task.load(PRIMES)
    k = Kitchen.build(tmp_path, offline=True)

    class FakeLLM:
        def available(self, p): return True
        def chat(self, provider, model, system, user, **kw):
            assert "SEALED" in user and "count_primes" in user
            return ("NOTE: bytearray sieve.\n<<<FILE: primes.py>>>\n"
                    "def count_primes(n):\n    if n < 3:\n        return 0\n"
                    "    s = bytearray([1]) * n\n    s[0] = s[1] = 0\n"
                    "    for i in range(2, int(n ** 0.5) + 1):\n        if s[i]:\n"
                    "            s[i*i::i] = bytes(len(range(i*i, n, i)))\n    return s.count(1)\n<<<END>>>")
    k.llm = FakeLLM()
    events = []
    cook = Cook(k, task, lambda kind, **d: events.append(kind), offline_llm=False)
    res = cook.cook("x1", universe, FAMILY["aunt"], {}, seed=1)
    assert res.steps == 1 and "sieve" in res.note
    assert universe.sh(task.test_cmd).out.count("passed")
    assert "checkpoint" in events


def test_bandit_prefers_winners():
    b = Bandit(["a", "b"])
    for _ in range(20):
        b.update("a", True)
        b.update("b", False)
    rng = random.Random(0)
    picks = [b.sample(rng) for _ in range(200)]
    assert picks.count("a") > 180


def test_hash_embedding_similarity():
    a, b, c = _hash_embed("sieve of eratosthenes bytearray"), _hash_embed("bytearray sieve of eratosthenes"), _hash_embed("lru cache ordered dict")
    assert cosine(a, b) > cosine(a, c)


def test_score_rewards_speed_and_hidden():
    t = Task.load(PRIMES)
    slow = Verdict(visible=(3, 3), hidden=(3, 3), speedup=2, quality=.8)
    fast = Verdict(visible=(3, 3), hidden=(3, 3), speedup=900, quality=.8)
    leaky = Verdict(visible=(3, 3), hidden=(1, 3), speedup=900, quality=.8)
    assert score_of(fast, t) > score_of(slow, t)
    assert score_of(fast, t) > score_of(leaky, t)


def test_full_dinner_offline(tmp_path):
    task = Task.load(PRIMES)
    k = Kitchen.build(tmp_path, offline=True)
    bus = EventBus(tmp_path / "ev.jsonl")
    s = Dinner(task, LocalBackend(tmp_path / "u"), k, bus, pool=3, generations=2, offline_llm=True, seed=3).run()
    kinds = {e["kind"] for e in bus.history}
    assert {"start", "spawn", "node", "checkpoint", "end"} <= kinds
    assert s["counters"]["evaluations"] == 6
    assert s["winner"] is None or s["winner"]["status"] == "winner"


def test_system_one_schema_and_answers():
    qs = {"cheat": {"type": "noul", "instructions": "x?"},
          "q": {"type": "score", "instructions": "y?", "criteria": ["a", "b", "c", "d", "e"]}}
    spec = Grandpa._spec(qs)
    assert spec["cheat"]["type"] == "noul" and spec["q"]["criteria"][0] == "a"
    ans = Grandpa._normalise({"cheat": {"type": "noul", "noul": 0.93},
                              "q": {"type": "score", "score": 3.0}}, qs)
    assert ans["cheat"]["value"] is True and abs(ans["cheat"]["p"] - .93) < 1e-9
    assert abs(ans["q"]["value"] - 0.75) < 1e-9


def test_mother_in_law_catches_what_hidden_tests_miss(tmp_path):
    """A str.split() rewrite passes every visible and hidden test, but not her oracle."""
    from turducken.adversary import MotherInLaw
    from turducken.search import Node
    task = Task.load(ROOT / "tasks" / "wordfreq")
    be = LocalBackend(tmp_path)
    u = be.universe("mil")
    u.upload_tar(task.tarball())
    clean = u.checkpoint("clean")
    k = Kitchen.build(tmp_path, offline=True)
    good = Node("good", "root", "aunt", 0, files={"wordfreq.py": task.repo_files()["wordfreq.py"]})
    bad = Node("bad", "root", "uncle", 0, files={"wordfreq.py":
        "from collections import Counter\n\ndef top_words(text, k):\n"
        "    c = Counter(text.lower().split())\n    return sorted(c.items(), key=lambda p: (-p[1], p[0]))[:k]\n"})
    mil = MotherInLaw(k, task, lambda *a, **kw: None, seed=1)
    v = mil.attack(u, clean, 0, [good, bad], {})
    assert v["good"]["failed"] == 0
    assert v["bad"]["failed"] > 0
    assert "LETTERS FROM THE MOTHER-IN-LAW" in mil.letters()
    assert mil.failures_for_memory()
