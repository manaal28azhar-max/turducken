"""One relative cooking in one universe.

Inner loop (per child universe):
    checkpoint -> ask the relative for edits/commands -> apply -> run tests
    -> if the *machine* got worse (e.g. a package install broke the test
       runner), restore the whole Sprite to the checkpoint and try again.
"""

from __future__ import annotations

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
                if self.offline:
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
    def _ask(self, rel: Relative, u: Universe, parent: dict, tail: str, research: str):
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
                           research=f"\nRESEARCH NOTES (from the web):\n{research[:8000]}" if research else "")
        sys = SYSTEM.format(name=rel.name, tagline=rel.tagline, strategy=rel.strategy,
                            protected=", ".join(self.task.protected))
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
