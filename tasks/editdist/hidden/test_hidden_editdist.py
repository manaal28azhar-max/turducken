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
