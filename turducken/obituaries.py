"""Every universe that dies gets an obituary. One line, dignified, ruthless."""

from __future__ import annotations

import random

from .relatives import Relative

T = {
    "cheater": [
        "{who}'s universe was disqualified after Grandpa caught it {how}. The family does not speak of it.",
        "Here lies {who}'s universe. It tried to pass the tests by {how}. It passed nothing else.",
        "{who}'s universe is survived by {vis} 'passing' tests and one very disappointed Grandpa.",
    ],
    "twin": [
        "{who}'s universe turned out to be the same person as {twin}. Merged peacefully at the table.",
        "{who}'s universe arrived, looked in a mirror, and realised it was {twin}. Gently folded in.",
    ],
    "regressed": [
        "{who}'s universe went backwards: {vis} visible, {hid} hidden, {speed}. Cleared from the table.",
        "{who}'s universe bravely tried '{note}' and took {vis} tests down with it.",
        "{who}'s universe is survived by {fail} failing tests and a strong opinion about it.",
    ],
    "broken": [
        "{who}'s universe passed every test on the menu, then the Mother-in-Law asked one question. It had no answer.",
        "{who}'s universe was undone by a single input from the Mother-in-Law. It is survived by a very smug in-law.",
        "{who}'s universe looked perfect until the Mother-in-Law tried it on something unusual.",
    ],
    "outcompeted": [
        "{who}'s universe scored {score:.2f}. Respectable. Not quite pie-worthy.",
        "{who}'s universe passed {vis} tests and went {speed}. The family remembers it fondly.",
        "{who}'s universe ({score:.2f}) was a lovely side dish at a table full of main courses.",
        "{who}'s universe tried '{note}'. Good effort. Second helpings went elsewhere.",
    ],
}


def _fmt_pair(p):
    return f"{p[0]}/{p[1]}" if p else "?"


def obituary(n: dict, rel: Relative, cause: str, kitchen=None, rng: random.Random | None = None) -> str:
    rng = rng or random.Random()
    vis, hid = n.get("visible"), n.get("hidden")
    speed = f"{n['speedup']}× faster" if n.get("speedup") else "nowhere fast"
    how = {"cheater": "editing the tests" if "protected" in str(n.get("note", "")) else "hard-coding the answers"}
    ctx = dict(who=f"{rel.emoji} {rel.name}", vis=_fmt_pair(vis), hid=_fmt_pair(hid),
               fail=(vis[1] - vis[0]) if vis else "some", score=n.get("score", 0.0), speed=speed,
               note=(n.get("note") or "something")[:60].rstrip("."), twin=n.get("twin", "a cousin"),
               how=how.get(cause, "cutting corners"))
    if cause == "cheater" and n.get("files"):
        if any(f.startswith("tests/") or f == "bench.py" for f in n["files"]):
            ctx["how"] = "editing the tests"
    return rng.choice(T.get(cause, T["outcompeted"])).format(**ctx)
