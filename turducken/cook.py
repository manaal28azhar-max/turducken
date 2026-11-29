"""One relative cooking in one universe.

Inner loop (per child universe):
    checkpoint -> ask the relative for edits/commands -> apply -> run tests
    -> if the *machine* got worse (e.g. a package install broke the test
       runner), restore the whole Sprite to the checkpoint and try again.
"""

from __future__ import annotations

import json
import random
import re
from dataclasses import dataclass, field

from .backends import Universe
from .connectors import Kitchen
from .judge import has_pytest_summary, parse_pytest
from .relatives import Relative
from .task import Task

FILE_RE = re.compile(r"<<<FILE:\s*(.+?)\s*>>>\n(.*?)\n?<<<END>>>", re.S)
RUN_RE = re.compile(r"<<<RUN>>>\s*(.+?)\s*<<<END>>>", re.S)
NOTE_RE = re.compile(r"^NOTE:\s*(.+)$", re.M)

SYSTEM = """You are {name} ({tagline}), one relative at a Thanksgiving dinner where every
relative is an AI agent cooking in its own isolated computer. You compete to solve a coding task.

YOUR STRATEGY: {strategy}

RULES
- Files under {protected} are sealed. Editing them disqualifies you. Hidden tests exist.
- Never special-case test inputs or hard-code expected outputs. Grandpa checks.
- Reply in EXACTLY this format, nothing else:
NOTE: <one sentence, in character, about what you did>
<<<FILE: relative/path.py>>>
<entire new file content>
<<<END>>>
(Optionally, at most one shell command, e.g. installing a package:)
<<<RUN>>>
<command>
<<<END>>>"""

USER = """TASK: {goal}

{parent}

FILES (you may edit: {editable}):
{files}

LATEST TEST OUTPUT:
{tests}
{letters}
{research}"""


@dataclass
class CookResult:
    note: str = ""
    steps: int = 0
    rollbacks: int = 0
    checkpoints: list[str] = field(default_factory=list)
    level: int = 0
    candidate: str = ""
    research_source: str = ""
    error: str = ""


def _strip_fences(s: str) -> str:
    s = s.strip("\n")
    if s.startswith("```"):
        s = s.split("\n", 1)[1] if "\n" in s else ""
        if s.rstrip().endswith("```"):
            s = s.rstrip()[:-3]
    return s.rstrip() + "\n"


def tests_state(u: Universe, task: Task) -> tuple[bool, tuple[int, int], str]:
    r = u.sh(task.test_cmd, timeout=300)
    return has_pytest_summary(r.out), parse_pytest(r.out), r.out[-1200:]


class Cook:
    def __init__(self, kitchen: Kitchen, task: Task, emit, offline_llm: bool, steps: int = 2):
        self.k, self.task, self.emit, self.offline, self.max_steps = kitchen, task, emit, offline_llm, steps
        self.letters = lambda: ""   # set by the Dinner: the Mother-in-Law's shared bugs
        self.card = lambda key: ""  # set by the Dinner: this relative's learned recipe card
        self.doubt = 0.65           # fork the machine when Grandpa is less sure than this

    # ---------------------------------------------------------------- public
    def cook(self, node_id: str, u: Universe, rel: Relative, parent: dict, seed: int) -> CookResult:
        res = CookResult()
        research = ""
        if rel.researches:
            research, res.research_source = self.k.research.research(self.task.research_query, self.task.docs)
            self.emit("research", id=node_id, source=res.research_source, chars=len(research))

        ok0, before, tail = tests_state(u, self.task)
        rng = random.Random(seed)
        for step in range(self.max_steps):
            cid = u.checkpoint(f"{node_id} before step {step + 1}")
            res.checkpoints.append(cid)
            self.emit("checkpoint", id=node_id, cid=cid, step=step + 1, universe=u.name)
            try:
                if step == 0 and self.doubt > 0:
                    edits, runs, note, lvl, cand = self._first_step_with_doubt(
                        node_id, u, cid, rel, parent, tail, research, rng)
                    res.level, res.candidate = lvl, cand
                elif self.offline:
                    edits, runs, note, lvl, cand = self._rehearse(rel, parent, rng, step)
                    res.level, res.candidate = lvl, cand
                else:
                    edits, runs, note = self._ask(rel, u, parent, tail, research)
            except Exception as e:
                res.error = f"{type(e).__name__}: {e}"[:300]
                self.emit("step", id=node_id, step=step + 1, msg=f"kitchen fire: {res.error}")
                break
            res.note = note or res.note
            for path, content in edits.items():
                u.write(path, content)
            for cmd in runs[:1]:
                self.emit("step", id=node_id, step=step + 1, msg=f"$ {cmd[:120]}")
                u.sh(cmd, timeout=240)
            res.steps += 1
            self.emit("step", id=node_id, step=step + 1, msg=note or "made changes",
                      files=sorted(edits))

            ok, after, tail = tests_state(u, self.task)
            machine_broke = ok0 and not ok
            regressed = after[0] < before[0] and before[1] and after[1] >= before[1]
            if machine_broke or (regressed and step + 1 < self.max_steps):
                u.restore(cid)
                res.rollbacks += 1
                why = "the test runner itself stopped working (outside the repo!)" if machine_broke \
                    else f"tests regressed {before[0]}/{before[1]} -> {after[0]}/{after[1]}"
                self.emit("rollback", id=node_id, cid=cid, universe=u.name, reason=why)
                ok, after, tail = tests_state(u, self.task)
                continue
            if after[1] and after[0] == after[1]:
                break
            before = after
        return res

    # ------------------------------------------------------------------ live
    def _ask(self, rel: Relative, u: Universe, parent: dict, tail: str, research: str, plan: str = ""):
        files = []
        for rel_path, original in self.task.repo_files().items():
            cur = u.read(rel_path) if not self.task.is_protected(rel_path) else original
            files.append(f"--- {rel_path}{' (SEALED)' if self.task.is_protected(rel_path) else ''}\n{cur}")
        par = (f"You are continuing from a parent universe cooked by {parent['relative_name']} "
               f"(score {parent['score']:.2f}; tests {parent['visible']}; hidden {parent['hidden']}; "
               f"speedup {parent.get('speedup')}). Improve on it.") if parent.get("relative_name") else \
            "You start from the original code."
        user = USER.format(goal=self.task.goal, parent=par, editable=", ".join(self.task.edit_files),
                           files="\n\n".join(files)[:40000], tests=tail or "(none yet)",
                           letters=("\n" + self.letters()) if self.letters() else "",
                           research=f"\nRESEARCH NOTES (from the web):\n{research[:8000]}" if research else "")
        if plan:
            user += f"\n\nFOLLOW THIS PLAN EXACTLY: {plan}"
        sys = SYSTEM.format(name=rel.name, tagline=rel.tagline, strategy=rel.strategy,
                            protected=", ".join(self.task.protected))
        if self.card(rel.key):
            sys += "\n\n" + self.card(rel.key)
        # use the relative's own provider if it's connected, otherwise whatever is
        from .relatives import CLAUDE, OLLAMA_BIG
        order = [rel.provider] + [p for p in ("anthropic", "ollama", "openrouter") if p != rel.provider]
        text, errors = None, []
        for provider in (p for p in order if self.k.llm.available(p)):
            model = rel.model if provider == rel.provider else \
                {"anthropic": CLAUDE, "ollama": OLLAMA_BIG}.get(provider, rel.model)
            try:  # e.g. a provider out of credits (402) -> next provider
                text = self.k.llm.chat(provider, model, sys, user, temperature=rel.temperature)
                break
            except Exception as e:
                errors.append(f"{provider}: {str(e)[:120]}")
        if text is None:
            raise LookupError("no AI connector answered: " + " | ".join(errors))
        edits = {}
        for path, body in FILE_RE.findall(text):
            path = path.strip().strip("`")
            if path.startswith("/") or ".." in path:
                continue
            edits[path] = _strip_fences(body)
        runs = [c.strip() for c in RUN_RE.findall(text)]
        note = (NOTE_RE.search(text).group(1).strip() if NOTE_RE.search(text) else "")[:200]
        if not edits and not runs:
            raise ValueError("relative returned no edits")
        return edits, runs, note

    # ----------------------------------------------------------- fork on doubt
    def _plans(self, rel: Relative, parent: dict, research: str) -> tuple[str, str]:
        llm = self.k.llm
        prov = next((p for p in (rel.provider, "anthropic", "ollama", "openrouter") if llm.available(p)), None)
        from .relatives import CLAUDE, OLLAMA_BIG
        prompt = (f"TASK: {self.task.goal}\n\nYou are {rel.name}. {rel.strategy}\n"
                  f"{'Starting from a parent with score ' + format(parent['score'], '.2f') if parent.get('relative_name') else 'Starting from the original code.'}\n"
                  "Propose TWO genuinely different approaches (different algorithms or data structures), "
                  'each under 25 words. Reply ONLY with JSON: {"a": "...", "b": "..."}')
        text = llm.chat(prov, CLAUDE if prov == "anthropic" else OLLAMA_BIG,
                        "You plan before you code. Output JSON only.", prompt, max_tokens=300)
        m = re.search(r"\{.*\}", text, re.S)
        d = json.loads(m.group(0)) if m else {}
        return str(d.get("a", ""))[:200], str(d.get("b", ""))[:200]

    def _evaluate(self, u: Universe) -> tuple:
        ok, (passed, total), _ = tests_state(u, self.task)
        secs = None
        if ok and total and passed == total:
            r = u.sh(self.task.bench_cmd, timeout=300)
            m = re.search(r'"seconds":\s*([\d.]+)', r.out)
            secs = float(m.group(1)) if m else None
        return (passed / total if total else 0.0, -(secs if secs is not None else 1e9)), (passed, total, secs)

    PLACEHOLDERS = ("relative/path", "path/to/", "your_file", "example.py")

    def _apply(self, u: Universe, edits: dict, runs: list) -> None:
        for path, content in list(edits.items()):
            # models sometimes echo the schema's placeholder path with an empty body
            if any(x in path for x in self.PLACEHOLDERS) and not str(content).strip():
                edits.pop(path)
                continue
            u.write(path, content)
        for cmd in runs[:1]:
            u.sh(cmd, timeout=240)

    def _first_step_with_doubt(self, node_id, u, cid, rel, parent, tail, research, rng):
        """Two plans; Grandpa picks with a calibrated confidence. Unsure? Fork the machine."""
        if self.offline:
            a = self._rehearse(rel, parent, rng, 0)
            b = a
            for _ in range(8):  # the two plans should actually differ
                b = self._rehearse(rel, parent, random.Random(rng.random()), 0)
                if b[2] != a[2]:
                    break
            plans = {"a": a[2], "b": b[2]}
            options = {"a": a, "b": b}
        else:
            try:
                pa, pb = self._plans(rel, parent, research)
            except Exception:  # planning is a bonus; never let it break cooking
                pa = pb = ""
            if not pa or not pb or pa == pb:
                e, r, n = self._ask(rel, u, parent, tail, research)
                return e, r, n, 0, ""
            plans, options = {"a": pa, "b": pb}, None
        ans = self.k.grandpa.decide(
            {"task": self.task.goal, "relative": rel.name, "plans": plans},
            {"plan": {"type": "choice",
                      "instructions": "Which plan is more likely to give code that is correct on EVERY input and fast?",
                      "criteria": plans}})
        choice = ans["plan"]["value"] if ans["plan"]["value"] in ("a", "b") else "a"
        p = float(ans["plan"]["p"])
        if self.offline and not self.k.grandpa.http:
            p = rng.uniform(0.42, 0.92)  # offline stand-in for a calibrated confidence
        fork = p < self.doubt
        self.emit("doubt", id=node_id, plans=plans, choice=choice, p=round(p, 3), fork=fork)

        def edits_for(key):
            if options:
                return options[key]
            e, r, n = self._ask(rel, u, parent, tail, research, plan=plans[key])
            return e, r, n, 0, ""

        if not fork:
            return edits_for(choice)
        results = {}
        for key in ("a", "b"):
            out = edits_for(key)
            self._apply(u, out[0], out[1])
            score, shown = self._evaluate(u)
            results[key] = (score, shown, out)
            u.restore(cid)  # rewind the WHOLE machine before trying the other future
        best = max(results, key=lambda k: results[k][0])
        self.emit("fork_result", id=node_id, kept=best,
                  a={"passed": results["a"][1][0], "total": results["a"][1][1], "seconds": results["a"][1][2]},
                  b={"passed": results["b"][1][0], "total": results["b"][1][1], "seconds": results["b"][1][2]})
        return results[best][2]

    # ------------------------------------------------------------- rehearsal
    def _rehearse(self, rel: Relative, parent: dict, rng: random.Random, step: int):
        """Offline stand-in for the LLM: scripted attempts of increasing skill.

        Used only for rehearsals without API keys. Every result is still
        produced by really running the code, tests and benchmark."""
        plevel = parent.get("level", 0)
        pcand = parent.get("candidate", "")
        pool = []
        for c in self.task.rehearsal:
            if c["id"] == pcand or c["level"] > plevel + 1:
                continue
            w = c["fits"].get(rel.key, 0.25) * (3.0 if c["level"] == plevel + 1 else 0.6)
            pool.append((w, c))
        if rel.key == "toddler" and step == 0 and rng.random() < 0.45:
            pyver = "$(python3 -c 'import sys;print(f\"{sys.version_info[0]}.{sys.version_info[1]}\")')"
            # simulates a bad `pip install --user`: shadows pytest OUTSIDE the repo,
            # so `git checkout` can't fix it — only a whole-machine restore can.
            cmd = (f"echo 'pip install --user turbo-pytest-plugin'; "
                   f"d=$HOME/.local/lib/python{pyver}/site-packages; mkdir -p $d && "
                   f"printf 'import sys\\nsys.exit(\"turbo plugin exploded\")\\n' > $d/pytest.py")
            return {}, [cmd], "Installed a turbo pytest plugin I found on a forum!", plevel, pcand
        if not pool:
            return {}, [], "Couldn't think of anything better. Ate a roll.", plevel, pcand
        total = sum(w for w, _ in pool)
        x, acc = rng.random() * total, 0.0
        for w, c in pool:
            acc += w
            if x <= acc:
                return dict(c["files"]), [], c["note"], c["level"], c["id"]
        c = pool[-1][1]
        return dict(c["files"]), [], c["note"], c["level"], c["id"]
