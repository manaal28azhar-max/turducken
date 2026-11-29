"""🧐 The Mother-in-Law: an adversary at the dinner table.

Every relative tries to *solve* the task. She tries to *break* their solutions.

Each course, in her own Sprite, she:
  1. generates attack inputs: seeded random fuzzing (thousands of cheap cases) plus
     AI-written edge cases aimed at the current best code;
  2. runs every contender on every input, side by side (differential testing);
  3. decides who is wrong:
       * ORACLE mode: when the original code is correct-but-slow, the original IS the
         truth, so any disagreement is a proven bug;
       * CONSENSUS mode: otherwise the majority of independent universes is the
         reference, and the minority is flagged;
  4. turns every input that broke someone into a *family test*: it is re-run against
     every future universe, quoted in every relative's prompt ("this broke your
     cousin"), and remembered across dinners in Pinecone.

So branches that never talk to each other start sharing what they learn, and the
test suite grows during the dinner.
"""

from __future__ import annotations

import json
import random
import re
from dataclasses import dataclass, field

from .backends import Universe
from .task import Task

HARNESS = r'''
import importlib.util, json, os, signal, sys
spec = json.load(open(sys.argv[1], encoding="utf-8"))
class _TO(Exception):
    pass
def _alarm(*_):
    raise _TO()
signal.signal(signal.SIGALRM, _alarm)
def load(d, mod, tag):
    s = importlib.util.spec_from_file_location(f"{mod}_{tag}", os.path.join(d, mod + ".py"))
    m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
def norm(x):
    return json.loads(json.dumps(x, default=str, ensure_ascii=False))
def call(fn, args, mode, limit):
    signal.setitimer(signal.ITIMER_REAL, limit)
    try:
        if mode == "class_ops":
            cap, ops = args
            obj, out = fn(cap), []
            for op in ops:
                if op[0] == "put":
                    obj.put(op[1], op[2])
                else:
                    out.append(obj.get(op[1]))
            r = out
        else:
            r = fn(*args)
        return ["OK", norm(r)]
    except _TO:
        return ["TIMEOUT"]
    except RecursionError:
        return ["EXC", "RecursionError"]
    except Exception as e:
        return ["EXC", type(e).__name__]
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
mod, name = spec["entry"].split(":")
res = {}
for cid, d in spec["candidates"].items():
    try:
        fn = getattr(load(d, mod, cid), name)
    except Exception as e:
        res[cid] = "LOADFAIL"
        continue
    res[cid] = [call(fn, a, spec["mode"], spec["timeout"]) for a in spec["cases"]]
oracle = None
if spec.get("oracle_dir"):
    fn = getattr(load(spec["oracle_dir"], mod, "oracle"), name)
    oracle = [call(fn, a, spec["mode"], spec["oracle_timeout"]) for a in spec["cases"]]
print("@@MIL@@" + json.dumps({"results": res, "oracle": oracle}))
'''

EDGE_PROMPT = """You are the Mother-in-Law at a Thanksgiving dinner of AI coding agents. Your job is to
BREAK their code. Here is the task they were given:

{goal}

The function under attack is `{entry}` (mode: {mode}). Here is the current best attempt:

{code}

Already known to break someone: {known}

Reply with ONLY a JSON array of at most 12 argument lists that are most likely to expose a
bug (edge cases, unicode, empty values, boundaries, tricky ordering). {shape}
Keep every input small (strings under 40 characters, numbers under 500). No prose."""

SHAPE = {"call": "Each item is the list of positional arguments, e.g. [\"\", \"abc\"].",
         "class_ops": "Each item is [capacity, ops] where ops is a list like [\"put\", 1, 5] or [\"get\", 1]."}


def _key(args) -> str:
    return json.dumps(args, sort_keys=True, ensure_ascii=False)


def short(args, mode: str) -> str:
    if mode == "class_ops":
        cap, ops = args
        return f"cap={cap}, ops={json.dumps(ops, ensure_ascii=False)[:70]}"
    return ", ".join(json.dumps(a, ensure_ascii=False) for a in args)[:80]


def show(r) -> str:
    if r is None:
        return "?"
    if r[0] == "OK":
        return json.dumps(r[1], ensure_ascii=False)[:40]
    return r[1] if r[0] == "EXC" else r[0]


@dataclass
class FamilyTest:
    args: list
    source: str               # fuzz | ai | memory
    expected: list | None = None
    broke: list[str] = field(default_factory=list)


class MotherInLaw:
    def __init__(self, kitchen, task: Task, emit, seed: int = 7):
        self.k, self.task, self.emit = kitchen, task, emit
        self.rng = random.Random(seed)
        self.tests: dict[str, FamilyTest] = {}
        self.stats = {"attacks": 0, "inputs": 0, "ai_inputs": 0, "bugs": 0, "broken_universes": 0}
        self.enabled = bool(task.entry and task.fuzz)

    # ------------------------------------------------------------- inputs
    def seed_from_memory(self, hits: list[dict]) -> int:
        n = 0
        for h in hits:
            if h.get("entry") != self.task.entry:
                continue
            for a in h.get("failures", [])[:10]:
                if _key(a) not in self.tests:
                    self.tests[_key(a)] = FamilyTest(a, "memory")
                    n += 1
        return n

    def _fuzz(self, n: int) -> list:
        ns: dict = {}
        exec(self.task.fuzz, ns)  # task-defined generator (ours, from tasks/)
        return ns["gen"](self.rng, n)

    def _ai_edge_cases(self, best_files: dict[str, str]) -> list:
        llm = self.k.llm
        prov = next((p for p in ("anthropic", "ollama", "openrouter") if llm.available(p)), None)
        if not prov:
            return []
        from .relatives import CLAUDE, OLLAMA_BIG
        code = "\n\n".join(f"--- {k}\n{v}" for k, v in list(best_files.items())[:2])[:6000] or "(original code)"
        known = "; ".join(short(t.args, self.task.mode) for t in list(self.tests.values())[:6]) or "nothing yet"
        prompt = EDGE_PROMPT.format(goal=self.task.goal, entry=self.task.entry, mode=self.task.mode,
                                    code=code, known=known, shape=SHAPE[self.task.mode])
        try:
            text = llm.chat(prov, CLAUDE if prov == "anthropic" else OLLAMA_BIG,
                            "You write adversarial test inputs. Output JSON only.", prompt, max_tokens=1200)
            m = re.search(r"\[.*\]", text, re.S)
            cases = json.loads(m.group(0)) if m else []
        except Exception:
            return []
        good = []
        for c in cases[:12]:
            if not isinstance(c, list):
                continue
            if len(json.dumps(c, ensure_ascii=False)) > 600:
                continue
            try:  # LLMs sometimes emit half an emoji (a lone surrogate): not a real string
                json.dumps(c, ensure_ascii=False).encode("utf-8")
            except UnicodeEncodeError:
                continue
            if self.task.mode == "class_ops" and not (len(c) == 2 and isinstance(c[0], int) and isinstance(c[1], list)):
                continue
            good.append(c)
        return good

    # ------------------------------------------------------------- attack
    def attack(self, u: Universe, clean: str, gen: int, contenders: list, best_files: dict) -> dict:
        """Run every contender on every family test + fresh attacks. Returns
        {node_id: {"failed": n, "total": m, "examples": [...]}}."""
        if not self.enabled or not contenders:
            return {}
        fresh = self._fuzz(60 if self.task.mode == "call" else 40)
        ai = self._ai_edge_cases(best_files)
        for a in fresh:
            self.tests.setdefault(_key(a), FamilyTest(a, "fuzz"))
        for a in ai:
            self.tests.setdefault(_key(a), FamilyTest(a, "ai"))
        keys = list(self.tests)
        cases = [self.tests[k].args for k in keys]
        self.stats["attacks"] += 1
        self.stats["inputs"] += len(fresh) + len(ai)
        self.stats["ai_inputs"] += len(ai)
        self.emit("attack_start", gen=gen, fuzz=len(fresh), ai=len(ai), total=len(cases),
                  contenders=[n.id for n in contenders])

        u.restore(clean)
        mod = self.task.entry.split(":")[0]
        cand = {}
        for n in contenders:
            d = f"_mil/c_{n.id}"
            src = n.files.get(f"{mod}.py") if n.files else None
            if src is None:  # unchanged module: the original
                src = self.task.repo_files().get(f"{mod}.py", "")
            u.write(f"{d}/{mod}.py", src)
            cand[n.id] = d
        spec = {"entry": self.task.entry, "mode": self.task.mode, "cases": cases, "candidates": cand,
                "timeout": 2.0, "oracle_timeout": 4.0, "oracle_dir": "." if self.task.oracle else None}
        u.write("_mil/spec.json", json.dumps(spec))
        u.write("_mil/harness.py", HARNESS)
        r = u.sh("python3 _mil/harness.py _mil/spec.json", timeout=600)
        m = re.search(r"@@MIL@@(\{.*\})", r.stdout or r.out, re.S)
        if not m:
            self.emit("say", who="mil", msg=f"My attack harness failed: {r.out[-160:]}")
            return {}
        data = json.loads(m.group(1))
        res, oracle = data["results"], data["oracle"]

        # the reference answer for every case
        expected: list = []
        mode_used = "oracle" if oracle else "consensus"
        for i in range(len(cases)):
            if oracle:
                o = oracle[i]
                expected.append(None if o[0] == "TIMEOUT" else o)
            else:
                votes: dict[str, int] = {}
                outs = [res[c][i] for c in res if res[c] != "LOADFAIL"]
                for o in outs:
                    votes[json.dumps(o)] = votes.get(json.dumps(o), 0) + 1
                top = max(votes.items(), key=lambda kv: kv[1]) if votes else None
                ok = top and len(outs) >= 3 and top[1] > len(outs) / 2
                expected.append(json.loads(top[0]) if ok else None)

        verdicts: dict[str, dict] = {}
        new_bugs = []
        for cid, outs in res.items():
            if outs == "LOADFAIL":
                verdicts[cid] = {"failed": 1, "total": 1, "examples": ["module failed to load"]}
                continue
            failed, total, ex = 0, 0, []
            for i, (o, e) in enumerate(zip(outs, expected)):
                if e is None:
                    continue
                total += 1
                if o != e:
                    failed += 1
                    t = self.tests[keys[i]]
                    t.expected = e
                    if cid not in t.broke:
                        t.broke.append(cid)
                    if len(ex) < 3:
                        ex.append(f"{self.task.entry.split(':')[1]}({short(t.args, self.task.mode)}) "
                                  f"should be {show(e)}, got {show(o)}")
            verdicts[cid] = {"failed": failed, "total": total, "examples": ex}

        for i, k in enumerate(keys):
            t = self.tests[k]
            if expected[i] is not None and t.expected is None:
                t.expected = expected[i]
            if t.broke and not getattr(t, "_counted", False):
                t._counted = True
                new_bugs.append(t)
        self.stats["bugs"] += len(new_bugs)
        broken = [c for c, v in verdicts.items() if v["failed"]]
        self.stats["broken_universes"] += len(broken)
        # forget fuzz cases that broke nobody (keep the suite sharp), keep every bug
        for k in list(self.tests):
            t = self.tests[k]
            if t.source == "fuzz" and not t.broke:
                del self.tests[k]
        self.emit("attack", gen=gen, mode=mode_used, inputs=len(cases), fuzz=len(fresh), ai=len(ai),
                  new_bugs=[{"input": short(t.args, self.task.mode), "expected": show(t.expected),
                             "source": t.source, "broke": t.broke[:6]} for t in new_bugs[:6]],
                  broke={c: v["failed"] for c, v in verdicts.items() if v["failed"]},
                  family_tests=len([t for t in self.tests.values() if t.broke]), stats=dict(self.stats))
        return verdicts

    # --------------------------------------------------- sharing with the family
    def letters(self, limit: int = 6) -> str:
        """Short notes quoted in every relative's prompt: what broke whom."""
        bugs = [t for t in self.tests.values() if t.broke and t.expected is not None][:limit]
        if not bugs:
            return ""
        fn = self.task.entry.split(":")[1]
        lines = [f"- {fn}({short(t.args, self.task.mode)}) must give {show(t.expected)} "
                 f"(it broke {len(t.broke)} universe{'s' if len(t.broke) > 1 else ''})" for t in bugs]
        return ("LETTERS FROM THE MOTHER-IN-LAW (inputs that already broke your relatives; "
                "your code must handle all of them):\n" + "\n".join(lines))

    def failures_for_memory(self) -> list:
        return [t.args for t in self.tests.values() if t.broke][:10]
