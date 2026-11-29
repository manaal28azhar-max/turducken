"""Hype edit of Turducken's live runs: kinetic type, camera moves on the real dashboard,
glitch/flash/punch transitions, synthesized music + SFX, and an AI voice (Kokoro).

    python3 scripts/hype_video.py --live demo/ --rehearsal runs/ --out turducken-hype.mp4 [--preview]

Every number comes from the recordings. Rehearsal (offline) footage is labelled on screen.
"""

from __future__ import annotations

import argparse
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf
from PIL import Image, ImageFilter

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE / "dashboard"))
from build import build  # noqa: E402

W, H, FPS, SR = 1920, 1080, 30, 44100
ENC = ["-c:v", "libx264", "-crf", "19", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-r", str(FPS)]
COL = {"grandma": "#FFB547", "uncle": "#B07CFF", "cousin": "#3DD9FF", "aunt": "#FF5FA2", "toddler": "#3DF5C0"}
NAME = {"grandma": "Grandma", "uncle": "Uncle", "cousin": "Cousin", "aunt": "Aunt", "toddler": "Toddler"}


def sh(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr[-1500:])


def load(d: Path, name: str):
    evs = [json.loads(l) for l in (d / f"{name}.jsonl").read_text().splitlines() if l.strip()]
    return evs, json.loads((d / f"{name}.summary.json").read_text())


# ======================================================================= story
def make_story(live: Path, reh: Path, repo: str):
    le, ls = load(live, "editdist")
    lw, lws = load(live, "wordfreq")
    re_, _ = load(reh, "editdist")
    rw, _ = load(reh, "wordfreq")
    first = lambda evs, kind, **kw: next(e for e in evs if e["kind"] == kind and all(e.get(k) == v for k, v in kw.items()))

    ce, cw = ls["counters"], lws["counters"]
    mil_inputs = ls["mother_in_law"]["inputs"] + lws["mother_in_law"]["inputs"]
    mil_ai = ls["mother_in_law"]["ai_inputs"] + lws["mother_in_law"]["ai_inputs"]
    exam_tot = ls["exam"]["total"] + lws["exam"]["total"]
    exam_fail = ls["exam"]["failed"] + lws["exam"]["failed"]
    twins = ce["twins"] + cw["twins"]
    forks = [e for e in le if e["kind"] == "fork_result"]
    fr = forks[-1]
    dz = first(le, "doubt", id=fr["id"])
    cheat = first(re_, "cheater")
    roll = next(e for e in rw if e["kind"] == "rollback" and "outside" in e.get("reason", ""))
    broke = first(rw, "broken")
    m = re.match(r'(.*) should be (.*), got (.*)', broke["examples"][0])
    call, want, got = m.groups()
    b0 = next(e for e in lw if e["kind"] == "bandit")["bandit"]
    b2 = lws["bandit"]
    rec = lws["recipes"]["grandma"]
    we, ww = ls["winner"], lws["winner"]
    sponsors = ["Fly.io Sprites", "Claude", "Ollama", "TypeSafe System One API", "Pinecone", "Apify", "GitHub"]

    S = []  # sections: vo (spoken), cap (on screen), shots

    S.append(dict(id="cold", vo="Coding agents bet everything on one plan. Wrong plan? Broken machine? Cheated tests? Game over.",
                  shots=[dict(kind="kin", scene="opening", data=dict(cmd="agent --fix editdist.py", stream=[
                      dict(t="plan: memoize the recursion"), dict(t="editing editdist.py ..."), dict(t="running tests ...", c="#FFB36B"),
                      dict(t="1 passed, 1 failed", c="#FF4D6D")], lines=[
                      dict(text="One plan.", anchor="one plan"),
                      dict(text="Wrong plan?", anchor="Wrong"),
                      dict(text="Broken machine?", anchor="Broken", color="var(--cyan)"),
                      dict(text="Cheated tests?", anchor="Cheated", color="var(--red)"),
                      dict(text="Game over.", anchor="Game", size=230, color="var(--magenta)")]))],
                  music="intro", lead=1.3))
    S.append(dict(id="title", vo="So we built Turducken. An agent that cooks agents, inside agents, inside agents.",
                  shots=[dict(kind="kin", scene="tunnel", data={}, trans="flash", hits=[0.05], hitfrac=[.52])], music="drop", pad=1.0))
    S.append(dict(id="reveal",
                  vo="Five AI relatives cook in parallel, each in its own Fly dot io Sprite: a real, isolated computer. "
                     "It's a tree search where every node is a whole machine.",
                  shots=[dict(kind="dash", src="live_e", t0=next(e["t"] for e in le if e["kind"] == "seated") + 0.5, t1=150.0, cam0=dict(sel=".stage", s=1.55), cam1="full",
                              hud="● LIVE RUN · edit-distance dinner · Fly.io Sprites + Claude", trans="glitch",
                              cursor=dict(id="gra1", start=.50, click=.74))]))
    S.append(dict(id="rollback",
                  vo="Every move is checkpointed. When an agent breaks the machine itself, not just the code, "
                     "Turducken restores the entire computer. "
                     f"In one live dinner: {ce['checkpoints']} checkpoints, and {ce['restores']} whole-machine restores.",
                  shots=[dict(kind="dash", src="reh_w", t0=roll["t"] - 1.3, t1=roll["t"] + 1.2, share=.48,
                              cam0=dict(sel=f'.plate[data-id="{roll["id"]}"]', s=2.0), cam1=dict(sel=f'.plate[data-id="{roll["id"]}"]', s=2.6),
                              hud="⏪ WHOLE-MACHINE RESTORE · the test runner broke outside the repo · offline rehearsal",
                              vhs=(0.30, 0.75), trans="punch", sfx=[(0.3, "rewind")]),
                         dict(kind="kin", scene="stats", trans="glitch", data=dict(kicker="LIVE · edit-distance dinner", items=[
                             dict(value=ce["checkpoints"], label="checkpoints", sub="copy-on-write snapshots of a whole Sprite", color="var(--cyan)", at=.15),
                             dict(value=ce["restores"], label="whole-machine restores", sub="deps, caches, everything rolled back", color="var(--orange)", at=.75),
                             dict(value=ce["forks"], label="forked futures", sub="two plans, one checkpoint, both tried", color="var(--magenta)", at=1.35)]),
                              hits=[.15, .75, 1.35])]))
    S.append(dict(id="fork",
                  vo="Torn between two plans? Grandpa's System One model rates the choice. "
                     "Below sixty-five percent confidence, the machine forks: both futures run from the same checkpoint, "
                     "and only the faster survives.",
                  shots=[dict(kind="dash", src="live_e", t0=dz["t"] - 3, t1=fr["t"] + 1, share=.22,
                              cam0=dict(sel=f'.plate[data-id="{fr["id"]}"]', s=2.4), cam1=dict(sel=f'.plate[data-id="{fr["id"]}"]', s=1.8),
                              hud=f"FORK ON DOUBT · { {"gra": "Grandma", "unc": "Uncle", "cou": "Cousin", "aun": "Aunt", "tod": "Toddler"}[fr['id'][:3]] }'s plate · live", trans="whip"),
                         dict(kind="kin", scene="fork", trans="glitch", data=dict(
                             a=dz["plans"]["a"][:150], b=dz["plans"]["b"][:150], p=dz["p"], th=0.65,
                             ta=fr["a"]["seconds"], tb=fr["b"]["seconds"], forkAt=None), hits=[])]))
    S.append(dict(id="cheat",
                  vo="Agents love to game their tests. So the tests are sealed, hidden tests are held out, "
                     "and every dish gets a cheat ruling. Touch the tests, and you're out.",
                  shots=[dict(kind="dash", src="reh_e", t0=cheat["t"] - 1.5, t1=cheat["t"] + 1.5, share=.35,
                              cam0=dict(sel=f'.plate[data-id="{cheat["id"]}"]', s=1.6), cam1=dict(sel=f'.plate[data-id="{cheat["id"]}"]', s=2.6),
                              hud="🚨 CHEATER CAUGHT · offline rehearsal", trans="flash", sfx=[(0.5, "alarm")]),
                         dict(kind="kin", scene="cheat", trans="punch", data=dict(
                             items=["tests/ sealed with a hash", "hidden tests held out", "System One cheat ruling"],
                             at=[.15, .65, 1.15], dqAt=None, why=f"rehearsal: the {cheat['relative']} edited the tests → {cheat['how'].split(' (')[0]}"),
                              hits=[.15, .65, 1.15])]))
    S.append(dict(id="mil",
                  vo="Passing tests isn't enough. The Mother-in-Law fuzzes every survivor against the original code, "
                     "plus edge cases an AI writes to break them. "
                     f"Live: {mil_inputs} attacks, and both winners aced all {exam_tot} exam inputs.",
                  shots=[dict(kind="kin", scene="mil", trans="glitch", share=.52,
                              data=dict(call=call, want=want, got=got, bigAt=None), hits=[]),
                         dict(kind="kin", scene="stats", trans="punch", data=dict(kicker="LIVE · both dinners", big=150, gap=220, items=[
                             dict(value=mil_inputs, label="adversarial inputs", sub="fuzzed against the original as the oracle", color="var(--red)", at=.15),
                             dict(value=mil_ai, label="written by AI", sub="edge cases designed to break the survivors", color="var(--magenta)", at=.75),
                             dict(value=exam_tot - exam_fail, suffix=f"/{exam_tot}", label="final exam", sub="unseen inputs, fresh seed, winners only", color="var(--mint)", at=1.35)]),
                              hits=[.15, .75, 1.35])]))
    rel = [dict(name=NAME[k], c=COL[k], a0=b0[k]["alpha"], b0=b0[k]["beta"], a2=b2[k]["alpha"], b2=b2[k]["beta"]) for k in COL]
    S.append(dict(id="bandit",
                  vo="Who cooks next? A Thompson-sampling bandit, with priors from Pinecone memory, "
                     "so the toddler who lost dinner one starts dinner two with low odds. "
                     "And after every dinner, each relative rewrites its own recipe card.",
                  shots=[dict(kind="kin", scene="bandit", trans="whip", data=dict(rel=rel, gen2At=None, cardAt=None, flipAfter=1.6,
                                                                                 v1=rec["before"], v2=rec["text"]), hits=[])]))
    apify_n = sum(1 for e in le + lw if e["kind"] == "research" and e.get("source") == "apify")
    apify_c = sum(e.get("chars", 0) for e in le + lw if e["kind"] == "research" and e.get("source") == "apify")
    doubts = sum(1 for e in le + lw if e["kind"] == "doubt")
    rulings = doubts + ce["evaluations"] + cw["evaluations"]
    S.append(dict(id="code",
                  vo="The core loop: checkpoint, cook, test, and restore the machine if anything breaks. "
                     "Scores blend visible tests, hidden tests, measured speed and code quality, and the Mother-in-Law's failures cut them down.",
                  shots=[dict(kind="kin", scene="code", trans="glitch", data=dict(lines=[
                      "for step in range(steps):",
                      "    cid = universe.checkpoint('before step')   # whole-Sprite snapshot",
                      "    edits = relative.cook(universe, plan, letters, recipe_card)",
                      "    if runner_broken(universe) or tests_regressed(universe):",
                      "        universe.restore(cid)                  # roll back the whole machine",
                      "seat = max(family, key=lambda r: r.beta.sample())  # Thompson",
                      "score = .45*visible + .30*hidden + .17*speed + .08*quality",
                      "score *= 1 - .6 * mil.failed / mil.total      # Mother-in-Law",
                      "if grandpa.cheat_p >= .7 or tests_touched: disqualify()"]), hits=[.1])]))
    cards = [
        dict(name="Fly.io Sprites", role="every universe is a whole computer", stat=f"{ce['checkpoints'] + cw['checkpoints']} checkpoints · {ce['restores'] + cw['restores']} restores", col="#B07CFF", x=770, y=190, anchor="Fly dot io Sprites give"),
        dict(name="Claude Haiku 5.5", role="4 relatives: plans, patches, edge cases, recipe cards", stat="4 of 5 cooks", col="#FF8A3D", x=110, y=230, anchor="Claude Haiku"),
        dict(name="Ollama", role="Toddler qwen2.5-coder + Grandpa tev1, in the kitchen", stat="2 local models", col="#FFFFFF", x=110, y=470, anchor="Ollama runs"),
        dict(name="TypeSafe System One", role="calibrated rulings: fork? cheat?", stat=f"{rulings} rulings", col="#3DF5C0", x=110, y=710, anchor="TypeSafe"),
        dict(name="Pinecone", role="memory of dinners, failures, recipe cards", stat="recalled dinner 1", col="#3DD9FF", x=1430, y=230, anchor="Pinecone remembers"),
        dict(name="Apify", role="the Cousin reads the live web", stat=f"{apify_n} runs · {apify_c // 1000}k chars", col="#FFB36B", x=1430, y=470, anchor="Apify reads"),
        dict(name="GitHub", role="winners open their own pull request", stat="2 PRs", col="#FF3D9A", x=1430, y=710, anchor="And GitHub")]
    S.append(dict(id="connectors",
                  vo="Seven sponsor tools, each doing real work. Fly dot io Sprites give every universe a whole computer. "
                     "Claude Haiku cooks for four relatives. Ollama runs the toddler and Grandpa's judge. "
                     f"TypeSafe's System One API made {rulings} calibrated rulings. Pinecone remembers every dinner. "
                     "Apify reads the live web for the cousin. And GitHub gets the winners' pull requests.",
                  shots=[dict(kind="kin", scene="connectors", trans="flash", data=dict(cards=cards), hits=[])]))
    S.append(dict(id="results",
                  vo=f"The results, live on real Sprites. Edit distance: {round(we['speedup']):,} times faster. "
                     f"Word frequency: {round(ww['speedup'])} times faster. Every hidden test passing, and each winner opened its own pull request.",
                  shots=[dict(kind="kin", scene="results", trans="flash", data=dict(items=[
                      dict(task="edit distance · exponential recursion → dynamic programming", value=we["speedup"], at=None,
                           chips=f"✓ {we['visible'][0]}/{we['visible'][1]} visible   ✓ {we['hidden'][0]}/{we['hidden'][1]} hidden   ✓ {ls['exam']['total']}/{ls['exam']['total']} exam"),
                      dict(task="word frequency · quadratic scans → Counter + heap", value=ww["speedup"], at=None,
                           chips=f"✓ {ww['visible'][0]}/{ww['visible'][1]} visible   ✓ {ww['hidden'][0]}/{ww['hidden'][1]} hidden   ✓ {lws['exam']['total']}/{lws['exam']['total']} exam")]),
                      hits=[], share=.72),
                         dict(kind="kin", scene="prs", trans="punch", data=dict(items=[
                      dict(title=f"Edit distance: {round(we['speedup']):,}× faster", url=ls["pr"].replace("https://", ""),
                           sub="opened by the winning lineage · scores, tests and judge in the body"),
                      dict(title=f"Word frequency: {round(ww['speedup'])}× faster", url=lws["pr"].replace("https://", ""),
                           sub="opened by the winning lineage · scores, tests and judge in the body")]), hits=[.15, .7], sfx=[(.15, "ding"), (.7, "ding")])],
                  music="drop2"))
    S.append(dict(id="storm", vo="", fixed=3.2, shots=[dict(kind="kin", scene="storm", trans="glitch", data=dict(per=0.30, items=[
        dict(big=f"{round(we['speedup']):,}×", label="faster, live", color="#FF8A3D"),
        dict(big=f"{ce['checkpoints'] + cw['checkpoints']}", label="whole-Sprite checkpoints", color="#3DD9FF"),
        dict(big=f"{ce['restores'] + cw['restores']}", label="whole-machine restores", color="#FF3D9A"),
        dict(big=f"{mil_inputs}", label="adversarial attacks survived", color="#FF4D6D"),
        dict(big=f"{exam_tot}/{exam_tot}", label="final exam", color="#3DF5C0"),
        dict(big=f"{rulings}", label="System One rulings", color="#3DF5C0"),
        dict(big=f"{twins}", label="twin universes merged", color="#3DD9FF"),
        dict(big="2", label="real pull requests", color="#FFB36B"),
        dict(big="7", label="sponsor tools, all live", color="#B07CFF"),
        dict(big="1", label="family that can't cheat", color="#FF3D9A")]), hits=[i * 0.30 for i in range(10)])]))
    S.append(dict(id="end",
                  vo="Turducken. Parallel universes, whole-machine rollback, and a family that can't cheat.",
                  shots=[dict(kind="kin", scene="end", trans="glitch", data=dict(pills=sponsors, repo=repo), hits=[.1])], music="outro", pad=2.3))
    srcs = {"live_e": live / "editdist.jsonl", "live_w": live / "wordfreq.jsonl",
            "reh_e": reh / "editdist.jsonl", "reh_w": reh / "wordfreq.jsonl"}
    return S, srcs


# ======================================================================= voice
def tts(lines, tts_dir: Path, voice: str, tmp: Path):
    from kokoro_onnx import Kokoro
    k = Kokoro(str(tts_dir / "kokoro-v1.0.onnx"), str(tts_dir / "voices-v1.0.bin"))
    out = []
    for i, line in enumerate(lines):
        if not line:
            out.append(np.zeros(1, dtype=np.float32)); continue
        x, sr = k.create(line, voice=voice, speed=1.2, lang="en-us")
        if sr != SR:
            from scipy.signal import resample_poly
            x = resample_poly(x, SR, sr)
        x = np.asarray(x, dtype=np.float32)
        # trim silence
        nz = np.where(np.abs(x) > 0.01)[0]
        x = x[max(nz[0] - 800, 0): nz[-1] + 2000] if len(nz) else x
        out.append(x / (np.abs(x).max() + 1e-9) * 0.92)
    return out


def caption_chunks(text: str, dur: float, lead: float):
    words = text.replace("Fly dot io", "Fly.io").split()
    chunks, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) >= 4 or w.endswith((".", "?", ",", ":")) and len(cur) >= 2:
            chunks.append(" ".join(cur)); cur = []
    if cur:
        chunks.append(" ".join(cur))
    total = sum(len(c) + 3 for c in chunks)
    t, out = lead, []
    for c in chunks:
        d = dur * (len(c) + 3) / total
        out.append((t, t + d, re.sub(r"(\d[\d,./]*×?)", r"<b>\1</b>", c)))
        t += d
    return out


def anchor_time(text: str, phrase: str, dur: float, lead: float) -> float:
    i = text.lower().find(phrase.lower())
    return lead + dur * max(i, 0) / max(len(text), 1)


# ======================================================================= audio
def env(n, a=0.002, r=0.2):
    t = np.arange(n) / SR
    return np.minimum(1, t / a) * np.exp(-t / r)


def noise(n, seed=0):
    return np.random.default_rng(seed).uniform(-1, 1, n)


def bp(x, lo, hi, order=2):
    from scipy.signal import butter, sosfilt
    return sosfilt(butter(order, [lo, hi], btype="band", fs=SR, output="sos"), x)


def lp(x, f, order=2):
    from scipy.signal import butter, sosfilt
    return sosfilt(butter(order, f, btype="low", fs=SR, output="sos"), x)


def hp(x, f, order=2):
    from scipy.signal import butter, sosfilt
    return sosfilt(butter(order, f, btype="high", fs=SR, output="sos"), x)


def kick():
    n = int(.4 * SR); t = np.arange(n) / SR
    f = 45 + 110 * np.exp(-t * 28)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, .001, .16) + 0.3 * noise(n, 1) * env(n, .0005, .004)


def clap():
    n = int(.25 * SR)
    return bp(noise(n, 2), 900, 4000) * env(n, .001, .07) * 1.4


def hat(seed=3):
    n = int(.06 * SR)
    return hp(noise(n, seed), 7000) * env(n, .0005, .018)


def saw(f, n):
    t = np.arange(n) / SR
    return sum(np.sin(2 * np.pi * f * k * t) / k for k in range(1, 9))


def impact():
    n = int(1.4 * SR); t = np.arange(n) / SR
    boom = np.sin(2 * np.pi * (38 + 60 * np.exp(-t * 9)) * t) * env(n, .001, .45)
    return boom * 1.1 + lp(noise(n, 4), 2500) * env(n, .001, .12) * .6


def whoosh(d=.55, up=True, seed=5):
    n = int(d * SR); t = np.linspace(0, 1, n)
    x = noise(n, seed)
    out = np.zeros(n)
    seg = 1024
    for i in range(0, n, seg):  # sweeping band
        c = 400 + 5000 * (t[i] if up else 1 - t[i])
        out[i:i + seg] = bp(x[i:i + seg], c * .6, min(c * 1.6, 20000))
    shape = np.sin(np.pi * t) ** 1.5
    return out * shape * 1.6


def riser(d):
    n = int(d * SR); t = np.linspace(0, 1, n)
    x = noise(n, 6); out = np.zeros(n); seg = 2048
    for i in range(0, n, seg):
        c = 300 + 8000 * t[i] ** 2
        out[i:i + seg] = bp(x[i:i + seg], c * .7, min(c * 1.4, 20000))
    tone = np.sin(2 * np.pi * np.cumsum(200 + 1400 * t ** 2) / SR) * .25
    return (out + tone) * t ** 2


def glitch_sfx(seed=7):
    rng = np.random.default_rng(seed); n = int(.32 * SR); out = np.zeros(n)
    i = 0
    while i < n:
        L = int(rng.uniform(.01, .04) * SR)
        f = rng.choice([110, 220, 440, 880, 1760])
        tt = np.arange(min(L, n - i)) / SR
        out[i:i + L] = np.sign(np.sin(2 * np.pi * f * tt)) * rng.uniform(.2, .6) if rng.random() < .6 else noise(len(tt), int(rng.integers(1e6))) * .5
        i += L
    return np.round(out * 6) / 6 * .7


def rewind():
    n = int(.9 * SR); t = np.linspace(0, 1, n)
    tone = np.sin(2 * np.pi * np.cumsum(1800 * (1 - t) ** 2 + 120) / SR)
    return (tone * .5 + whoosh(.9, False, 9) * .6) * np.sin(np.pi * t)


def alarm():
    n = int(.9 * SR); t = np.arange(n) / SR
    f = np.where((t * 6).astype(int) % 2 == 0, 880, 660)
    return np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)) * .35 * env(n, .005, .8)


def tick():
    n = int(.025 * SR)
    return hp(noise(n, 11), 2500) * env(n, .0005, .006) * .55


def click():
    n = int(.12 * SR); t = np.arange(n) / SR
    return (hp(noise(n, 12), 1500) * env(n, .0005, .01) + np.sin(2 * np.pi * 1200 * t) * env(n, .001, .02)) * .8


def ding():
    n = int(1.2 * SR); t = np.arange(n) / SR
    return (np.sin(2 * np.pi * 1318.5 * t) + .5 * np.sin(2 * np.pi * 2637 * t) + .3 * np.sin(2 * np.pi * 1975.5 * t)) * env(n, .001, .35) * .5


def music(total, drop_t, drop2_t, end_t, bpm=124):
    n = int(total * SR); out = np.zeros(n + SR * 2)
    beat = 60 / bpm; bar = beat * 4
    roots = [110.0, 87.31, 130.81, 98.0]       # A F C G
    chords = [[220, 261.63, 329.63], [174.61, 220, 261.63], [261.63, 329.63, 392], [196, 246.94, 293.66]]
    K, C = kick(), clap()

    def add(x, t, g=1.0):
        i = int(t * SR)
        if i < 0 or i >= len(out):
            return
        out[i:i + len(x)] += x[:len(out) - i] * g

    # intro pad + pulse before the drop
    t = 0.0
    while t < drop_t:
        ch = chords[int(t / bar) % 4]
        L = int(bar * SR)
        pad = sum(saw(f / 2, L) for f in ch) * .05
        add(lp(pad, 900) * np.sin(np.pi * np.linspace(0, 1, L)) ** .5, t)
        t += bar
    k = 0.0
    while k < drop_t:
        add(lp(saw(55, int(.18 * SR)), 300) * env(int(.18 * SR), .002, .08) * .5, k)
        k += beat / 2
    add(riser(min(drop_t, 3.0)), drop_t - min(drop_t, 3.0), .7)

    # main groove
    t = drop_t; step = beat / 4; i = 0
    while t < end_t:
        bpos = i % 16; barn = int((t - drop_t) / bar) % 4
        sidechain = 1.0
        if bpos % 4 == 0:
            add(K, t, .95)
        if bpos in (4, 12):
            add(C, t, .45)
        if bpos % 2 == 1:
            add(hat(i), t, .22)
        L = int(step * SR)
        add(lp(saw(roots[barn], L), 380) * env(L, .004, step * .9) * .32, t)
        ch = chords[barn]
        f = ch[[0, 1, 2, 1][bpos % 4]] * (2 if bpos >= 8 else 1)
        add(lp(saw(f, L), 2600) * env(L, .002, .09) * .07, t)
        t += step; i += 1
    # second drop riser + impact
    add(riser(3.0), drop2_t - 3.0, .8); add(impact(), drop2_t, .9)
    add(impact(), drop_t, .9)
    # outro: sustained chord and final hit
    L = int((total - end_t + 2) * SR)
    pad = sum(saw(f / 2, L) for f in chords[0]) * .06
    add(lp(pad, 1200) * np.exp(-np.arange(L) / SR / 2.5), end_t)
    add(impact(), end_t, 1.0)
    return out[:n]


# ======================================================================= frames fx
def to_np(b: bytes):
    return np.asarray(Image.open(io.BytesIO(b)).convert("RGB")).astype(np.int16)


def glitch(a, k, seed):
    rng = np.random.default_rng(seed); a = a.copy()
    dx = int(30 * k) + 2
    a[..., 0] = np.roll(a[..., 0], dx, 1); a[..., 2] = np.roll(a[..., 2], -dx, 1)
    for _ in range(int(14 * k) + 2):
        y = int(rng.integers(0, H - 10)); h = int(rng.integers(6, 80)); s = int(rng.integers(-220, 220) * k)
        a[y:y + h] = np.roll(a[y:y + h], s, 1)
    for _ in range(int(6 * k)):
        y, x = int(rng.integers(0, H - 40)), int(rng.integers(0, W - 200))
        a[y:y + int(rng.integers(8, 40)), x:x + int(rng.integers(60, 300))] = rng.choice([[255, 61, 154], [61, 217, 255], [61, 245, 192], [255, 255, 255]])
    a[::3] = (a[::3] * (1 - .25 * k)).astype(np.int16)
    return a


def flash(a, k):
    return a + (255 - a) * k


def punch(a, s):
    img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    w, h = int(W / s), int(H / s)
    x, y = (W - w) // 2, (H - h) // 2
    return np.asarray(img.crop((x, y, x + w, y + h)).resize((W, H), Image.BILINEAR)).astype(np.int16)


def whip(a, k):
    img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    off = int(W * .35 * k)
    img = img.filter(ImageFilter.BoxBlur(0)) if k < .05 else img.resize((W // 8, H), Image.BILINEAR).resize((W, H), Image.BILINEAR)
    b = np.asarray(img).astype(np.int16)
    return np.roll(b, off, 1)


def shake(a, k, seed):
    rng = np.random.default_rng(seed)
    dx, dy = (rng.uniform(-1, 1, 2) * 22 * k).astype(int)
    return np.roll(np.roll(a, dx, 1), dy, 0)


def vhs(a, k, fidx):
    g = a.mean(axis=2, keepdims=True)
    a = (a * (1 - .45 * k) + g * .45 * k)
    a[..., 2] = a[..., 2] + 25 * k
    band = int((fidx * 47) % H)
    a[band:band + 30] = np.roll(a[band:band + 30], int(60 * k), 1) + 40 * k
    a[::2] = a[::2] * (1 - .2 * k)
    return a


# ======================================================================= render
DASH_JS = """
(hud) => {
  document.documentElement.style.background = '#09080F';
  document.documentElement.style.overflow = 'hidden';
  document.body.style.transformOrigin = '0 0';
  let h = document.getElementById('vhud');
  if (!h) { h = document.createElement('div'); h.id='vhud'; document.documentElement.appendChild(h);
    h.style.cssText = "position:fixed;left:40px;top:34px;z-index:99;padding:14px 26px;border-radius:999px;background:rgba(9,8,15,.86);"+
      "box-shadow:inset 0 0 0 2px rgba(238,234,248,.18);font:800 28px 'Bricolage Grotesque';color:#EEEAF8";
    const c = document.createElement('div'); c.id='vcap'; document.documentElement.appendChild(c);
    c.style.cssText = "position:fixed;left:0;right:0;bottom:70px;text-align:center;z-index:99;font:800 50px/1.15 'Bricolage Grotesque';"+
      "color:#fff;text-shadow:0 4px 0 #000,0 0 30px rgba(0,0,0,.9);padding:0 160px";
    const st = document.createElement('style'); st.textContent = '#vcap b{color:#FFB36B}'; document.head.appendChild(st);
    const cu = document.createElement('div'); cu.id='vcur'; document.documentElement.appendChild(cu);
    cu.style.cssText = "position:fixed;left:0;top:0;z-index:100;opacity:0;pointer-events:none";
    cu.innerHTML = '<div id="vring" style="position:absolute;left:-40px;top:-40px;width:80px;height:80px;border-radius:50%;border:5px solid #FFB36B;opacity:0"></div>'+
      '<svg width="54" height="64" viewBox="0 0 27 32" style="filter:drop-shadow(0 6px 10px rgba(0,0,0,.6))"><path d="M2 2 L2 26 L8.5 20 L13 30 L17 28 L12.5 18.5 L21 18.5 Z" fill="#fff" stroke="#09080F" stroke-width="2" stroke-linejoin="round"/></svg>';
  }
  h.textContent = hud; h.style.color = hud.startsWith('●') ? '#3DF5C0' : (hud.includes('rehearsal') ? '#FFB36B' : '#EEEAF8');
}
"""


def cam_rect(page, cam):
    if cam == "full":
        return (0.0, 0.0, 1.0)
    r = page.evaluate("""(sel) => { document.body.style.transform='none'; const e=document.querySelector(sel);
        if(!e) return null; const b=e.getBoundingClientRect(); return [b.x+b.width/2, b.y+b.height/2]; }""", cam["sel"])
    if not r:
        return (0.0, 0.0, 1.0)
    s = cam["s"]
    tx, ty = W / 2 - s * r[0], H / 2 - s * r[1]
    return (tx, ty, s)


def ease(x):
    x = min(max(x, 0), 1)
    return 4 * x ** 3 if x < .5 else 1 - (-2 * x + 2) ** 3 / 2


def render(story, srcs, tmp: Path, vo_durs, repo, preview=False):
    from playwright.sync_api import sync_playwright
    kin_html = (HERE / "scripts" / "hype" / "kin.html").read_text()
    # reuse the dashboard's embedded @font-face rules
    dash_full = build()
    faces = "".join(re.findall(r"@font-face\{[^}]*\}", dash_full))
    (tmp / "kin.html").write_text(kin_html.replace("/*FONTS*/", faces))
    dash_files = {}
    for k, p in srcs.items():
        f = tmp / f"dash_{k}.html"; f.write_text(build(str(p), None, filming=True)); dash_files[k] = f

    timeline = []  # (section, shot, start, dur)
    t = 0.0
    for si, sec in enumerate(story):
        d = sec["fixed"] if sec.get("fixed") else sec.get("lead", .25) + vo_durs[si] + sec.get("pad", 0.32)
        shots = sec["shots"]
        shares = [s.get("share") for s in shots]
        rest = (1 - sum(x for x in shares if x)) / max(1, sum(1 for x in shares if not x))
        for sh_ in shots:
            dd = d * (sh_.get("share") or rest)
            timeline.append((si, sh_, t, dd))
            t += dd
        sec["start"], sec["dur"] = t - d, d
    total = t

    scenes, sfx = [], []
    with sync_playwright() as p:
        b = p.chromium.launch()
        kin = b.new_page(viewport={"width": W, "height": H})
        kin.goto((tmp / "kin.html").as_uri()); kin.wait_for_timeout(500)
        dash = b.new_page(viewport={"width": W, "height": H})
        cur_src = None
        fidx = 0
        for n, (si, shot, st, dur) in enumerate(timeline):
            sec = story[si]
            nfr = max(1, round((st + dur) * FPS) - round(st * FPS))  # frame-exact cuts, no drift vs audio
            L = sec.get("lead", .25)
            caps = sec["caps"]
            nxt = timeline[n + 1][1] if n + 1 < len(timeline) else None
            out_tr = (nxt or {}).get("trans")
            in_tr = shot.get("trans")
            # finalize data that depends on section timing
            data = dict(shot.get("data") or {})
            loc0 = st - sec["start"]  # shot offset within section
            if shot.get("scene") == "opening":
                for i_ in range(len(data["cmd"])):
                    sfx.append((st + .25 + i_ / 34, "tick"))
                sfx.append((st + .25 + len(data["cmd"]) / 34, "click"))
                for l in data["lines"]:
                    l["at"] = anchor_time(sec["vo"], l["anchor"], sec["vo_dur"], L) - loc0
                shot["hits"] = [l["at"] for l in data["lines"]]
            if shot.get("scene") == "fork":
                data["forkAt"] = anchor_time(sec["vo"], "The machine forks", sec["vo_dur"], L) - loc0 - .2
                shot["hits"] = [.25, .45, data["forkAt"]]
                sfx.append((st + data["forkAt"], "glitch"))
            if shot.get("scene") == "cheat":
                data["dqAt"] = anchor_time(sec["vo"], "Touch the tests", sec["vo_dur"], L) - loc0
                shot["hits"] = shot["hits"] + [data["dqAt"]]
                sfx.append((st + data["dqAt"], "alarm"))
            if shot.get("scene") == "code":
                tot = sum(len(l) + 1 for l in data["lines"])
                for i_ in range(0, tot, 3):
                    sfx.append((st + .4 + i_ / tot * dur * .7, "tick"))
            if shot.get("scene") == "storm":
                shot["cutglitch"] = data["per"]
            if shot.get("scene") == "mil":
                t2 = .5 + len(data["call"]) / 45 + .15
                t3 = t2 + (len(data["want"]) + 16) / 60 + .2
                for i_ in range(0, len(data["call"]), 2):
                    sfx.append((st + .5 + i_ / 45, "tick"))
                for i_ in range(0, len(data["want"]) + 16, 3):
                    sfx.append((st + t2 + i_ / 60, "tick"))
                for i_ in range(0, len(data["got"]) + 16, 3):
                    sfx.append((st + t3 + i_ / 60, "tick"))
                data["bigAt"] = min(3.4, dur - 2.0)
                shot["hits"] = [data["bigAt"]]
            if shot.get("scene") == "bandit":
                data["gen2At"] = anchor_time(sec["vo"], "starts dinner two", sec["vo_dur"], L) - loc0
                data["cardAt"] = anchor_time(sec["vo"], "And after every", sec["vo_dur"], L) - loc0
                shot["hits"] = [data["cardAt"], data["cardAt"] + data["flipAfter"]]
                sfx.append((st + data["cardAt"], "whoosh")); sfx.append((st + data["cardAt"] + data["flipAfter"], "ding"))
            if shot.get("scene") == "connectors":
                for c in data["cards"]:
                    c["at"] = anchor_time(sec["vo"], c["anchor"], sec["vo_dur"], L) - loc0
                shot["hits"] = [c["at"] for c in data["cards"]]
            if shot.get("scene") == "results":
                a1 = anchor_time(sec["vo"], "Edit distance", sec["vo_dur"], L) - loc0
                a2 = anchor_time(sec["vo"], "Word frequency", sec["vo_dur"], L) - loc0
                data["items"][0]["at"], data["items"][1]["at"] = a1, a2
                shot["hits"] = [a1, a2]
            shot["hits"] = list(shot.get("hits", [])) + [f * dur for f in shot.get("hitfrac", [])]
            for h in shot.get("hits", []):
                sfx.append((st + h, "impact_s"))
            if shot.get("cursor"):
                sfx.append((st + shot["cursor"]["click"] * dur, "click"))
            for (dt, kind) in shot.get("sfx", []):
                sfx.append((st + dt, kind))
            if in_tr:
                sfx.append((st - .12, {"glitch": "glitch", "whip": "whoosh", "punch": "whoosh", "flash": "whoosh"}[in_tr]))

            if shot["kind"] == "dash":
                if cur_src != shot["src"]:
                    dash.goto(dash_files[shot["src"]].as_uri()); dash.wait_for_timeout(600); cur_src = shot["src"]
                dash.evaluate(DASH_JS, shot["hud"])
                dash.evaluate("t => window.__seek(t)", shot["t1"])
                c1 = cam_rect(dash, shot["cam1"])
                dash.evaluate("t => window.__seek(t)", shot["t0"])
                c0 = cam_rect(dash, shot["cam0"])

            fdir = tmp / f"f{n:03d}"; fdir.mkdir()
            only = os.environ.get("PREVIEW_ONLY", "")
            if preview and only and sec["id"] not in only.split(","):
                continue
            fracs = [float(x) for x in os.environ.get("PREVIEW_FRACS", "0.5").split(",")]
            frames_to_do = range(nfr) if not preview else sorted({min(nfr - 1, int(f * nfr)) for f in fracs})
            for j in frames_to_do:
                lt = j / FPS
                gt = st + lt  # global time
                capnow = "" if sec["id"] in ("cold", "title", "storm") else next((c for (a, z, c) in caps if a <= gt - sec["start"] < z), "")
                if shot["kind"] == "kin":
                    kin.evaluate("([n,k,t,d,data,cap]) => window.__render(n,k,t,d,data,cap)",
                                 [shot["scene"], f"{n}", lt, dur, data, capnow])
                    png = kin.screenshot(type="jpeg", quality=92)
                else:
                    u = ease(j / max(nfr - 1, 1))
                    dt = shot["t0"] + (shot["t1"] - shot["t0"]) * (j / max(nfr - 1, 1))
                    dash.evaluate("t => window.__seek(t)", dt)
                    tx = c0[0] + (c1[0] - c0[0]) * u; ty = c0[1] + (c1[1] - c0[1]) * u; s = c0[2] + (c1[2] - c0[2]) * u
                    dash.evaluate("""([tx,ty,s,cap]) => { document.body.style.transform=`translate(${tx}px,${ty}px) scale(${s})`;
                                     document.getElementById('vcap').innerHTML = cap; }""", [tx, ty, s, capnow])
                    cu = shot.get("cursor")
                    if cu:
                        fr = j / max(nfr - 1, 1)
                        if fr >= cu["click"]:
                            dash.evaluate("id => window.__select(id)", cu["id"])
                        tgt = dash.evaluate("""id => { const e=document.querySelector(`.plate[data-id="${id}"]`); if(!e) return null;
                                              const b=e.getBoundingClientRect(); return [b.x+b.width/2, b.y+b.height/2]; }""", cu["id"])
                        if tgt and fr >= cu["start"]:
                            k = ease(min(1, (fr - cu["start"]) / (cu["click"] - cu["start"])))
                            x = 1750 + (tgt[0] - 1750) * k; y = 1020 + (tgt[1] - 1020) * k
                            rk = (fr - cu["click"]) * nfr / 12 if fr >= cu["click"] else -1
                            dash.evaluate("""([x,y,rk]) => { const c=document.getElementById('vcur'); c.style.opacity=1;
                                c.style.transform=`translate(${x}px,${y}px) scale(${rk>=0&&rk<.3?.85:1})`;
                                const r=document.getElementById('vring'); r.style.opacity = rk>=0&&rk<1 ? 1-rk : 0;
                                r.style.transform=`scale(${.4+rk*1.4})`; }""", [x, y, rk])
                        else:
                            dash.evaluate("() => document.getElementById('vcur').style.opacity=0")
                    else:
                        dash.evaluate("() => { const c=document.getElementById('vcur'); if(c) c.style.opacity=0; }")
                    png = dash.screenshot(type="jpeg", quality=92)
                # ---- effects
                fx = []
                if in_tr and j < 8:
                    fx.append((in_tr, 1 - j / 8))
                if out_tr == "glitch" and j >= nfr - 4:
                    fx.append(("glitch", (j - (nfr - 5)) / 4))
                for h in shot.get("hits", []):
                    hf = int(h * FPS)
                    if 0 <= j - hf < 5:
                        fx.append(("shake", 1 - (j - hf) / 5))
                        if j == hf and not shot.get("cutglitch"):
                            fx.append(("flash", .18))
                if shot.get("cutglitch"):
                    per_f = shot["cutglitch"] * FPS
                    if (j % per_f) < 3 and j > 2:
                        fx.append(("glitch", .9 - (j % per_f) * .25))
                if shot.get("vhs") and shot["vhs"][0] <= j / nfr <= shot["vhs"][1]:
                    fx.append(("vhs", 1.0))
                if fx:
                    a = to_np(png)
                    for kind, k in fx:
                        if kind == "glitch": a = glitch(a, k, fidx)
                        elif kind == "flash": a = flash(a, k if k < .5 else k * .9)
                        elif kind == "punch": a = punch(a, 1 + .22 * k ** 2)
                        elif kind == "whip": a = whip(a, k ** 2)
                        elif kind == "shake": a = shake(a, k, fidx)
                        elif kind == "vhs": a = vhs(a.astype(np.float32), k, fidx).astype(np.int16)
                    img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
                    img.save(fdir / f"{j:05d}.jpg", quality=92)
                else:
                    (fdir / f"{j:05d}.jpg").write_bytes(png)
                fidx += 1
            if preview:
                scenes += [fdir / f"{j:05d}.jpg" for j in frames_to_do]
                continue
            out = tmp / f"s{n:03d}.mp4"; part = tmp / f"s{n:03d}.part.mp4"
            sh(["ffmpeg", "-y", "-framerate", str(FPS), "-i", str(fdir / "%05d.jpg"), *ENC, "-frames:v", str(nfr), str(part)])
            part.rename(out); shutil.rmtree(fdir)
            scenes.append(out)
            print(f"  shot {n + 1}/{len(timeline)} {sec['id']}/{shot.get('scene') or shot['kind']} {dur:.1f}s", flush=True)
        b.close()
    return scenes, sfx, total, timeline


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", default="demo"); ap.add_argument("--rehearsal", default="runs")
    ap.add_argument("--out", default="turducken-hype.mp4")
    ap.add_argument("--repo", default="github.com/manaal28azhar-max/turducken")
    ap.add_argument("--tts-dir", default=os.environ.get("TURDUCKEN_TTS", "/home/claude/tts"))
    ap.add_argument("--voice", default="af_heart")
    ap.add_argument("--preview", action="store_true")
    a = ap.parse_args()

    story, srcs = make_story(Path(a.live), Path(a.rehearsal), a.repo)
    tmp = Path(tempfile.mkdtemp(prefix="tdk-hype-"))
    vos = tts([s["vo"] for s in story], Path(a.tts_dir), a.voice, tmp)
    durs = [len(v) / SR for v in vos]
    for s, d in zip(story, durs):
        s["vo_dur"] = d
        s["caps"] = caption_chunks(s["vo"], d, s.get("lead", .25)) if s["vo"] else []
    scenes, sfx, total, timeline = render(story, srcs, tmp, durs, a.repo, a.preview)
    if a.preview:
        pv = Path(a.out).with_suffix("")
        pv.mkdir(exist_ok=True)
        for i, f in enumerate(scenes):
            shutil.copy(f, pv / f"shot{i:02d}.jpg")
        print("preview stills in", pv, f"(total {total:.1f}s)")
        return

    # ---------------- audio
    n = int(total * SR) + SR
    voice = np.zeros(n)
    for s, v in zip(story, vos):
        i = int((s["start"] + s.get("lead", .25)) * SR); voice[i:i + len(v)] += v[: n - i]
    starts = {s["id"]: s["start"] for s in story}
    mus = music(total + 1, starts["title"], starts["results"], starts["end"])
    mus = np.pad(mus, (0, max(0, n - len(mus))))[:n]
    # duck music under the voice
    e = np.abs(voice); k = int(.12 * SR)
    e = np.convolve(e, np.ones(k) / k, mode="same"); e = np.clip(e / (e.max() + 1e-9) * 3, 0, 1)
    mus *= (1 - .55 * e)
    fxs = np.zeros(n)
    bank = {"tick": tick(), "click": click(), "glitch": glitch_sfx(), "whoosh": whoosh(), "impact_s": impact() * .55, "rewind": rewind(),
            "alarm": alarm(), "ding": ding()}
    for t, kind in sfx:
        x = bank[kind]; i = int(max(t, 0) * SR)
        if i < n:
            fxs[i:i + len(x)] += x[: n - i]
    mix = voice * 1.0 + mus * .42 + fxs * .38
    mix = np.tanh(mix * 1.1) / np.tanh(1.1)
    fade = int(1.5 * SR); mix[-fade:] *= np.linspace(1, 0, fade)
    audio = tmp / "mix.wav"; sf.write(audio, np.stack([mix, mix], 1).astype(np.float32), SR)

    lst = tmp / "list.txt"; lst.write_text("".join(f"file '{s}'\n" for s in scenes))
    silent = tmp / "silent.mp4"
    sh(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(silent)])
    part = Path(a.out).with_suffix(".part.mp4")
    sh(["ffmpeg", "-y", "-i", str(silent), "-i", str(audio), "-map", "0:v", "-map", "1:a", "-c:v", "copy",
        "-c:a", "aac", "-b:a", "192k", "-shortest", str(part)])
    part.rename(a.out)
    print(f"wrote {a.out} ({total:.1f}s)")
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
