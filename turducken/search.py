"""Family Dinner Search — a tree search where every node is a whole computer.

  * Generation 0 ("first course"): every relative cooks from the original code.
  * Each later generation: the best K universes survive (beam). Their children
    are cooked by relatives chosen with **Thompson sampling** over per-relative
    Beta posteriors. Priors come from **Pinecone** memory of similar past
    dinners, so the family gets smarter every run.
  * Children inherit their parent's exact state (git patch), then cook inside
    a pooled Sprite that is first **restored to its clean-kitchen checkpoint**,
    wiping anything previous tenants did to the machine.
  * Near-identical universes are merged ("same person"), cheaters are
    disqualified, losers get obituaries, and the winning lineage becomes a PR.
"""

from __future__ import annotations

import json
import queue
import random
import threading
import time
import zlib
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path

from .backends import Backend, Universe
from .connectors import Kitchen, cosine
from .cook import Cook
from .adversary import MotherInLaw
from .events import EventBus
from .judge import Verdict, judge
from .obituaries import obituary
from .recipes import RecipeBook
from .relatives import FAMILY, Relative, family_card
from .task import Task

GIT = "git -c user.email=turducken@fly.dev -c user.name=Turducken"


@dataclass
class Node:
    id: str
    parent: str | None
    relative: str
    gen: int
    status: str = "cooking"  # cooking|alive|ancestor|dead|cheater|twin|winner|root
    patch: str = ""
    files: dict = field(default_factory=dict)
    verdict: Verdict | None = None
    note: str = ""
    level: int = 0
    candidate: str = ""
    universe: str = ""
    obituary: str = ""
    rollbacks: int = 0
    checkpoints: int = 0
    seconds: float = 0.0
    broken: bool = False

    @property
    def score(self) -> float:
        return self.verdict.score if self.verdict else 0.0

    def brief(self) -> dict:
        v = self.verdict
        return {"id": self.id, "parent": self.parent, "relative": self.relative, "gen": self.gen,
                "status": self.status, "score": self.score, "note": self.note,
                "visible": list(v.visible) if v else None, "hidden": list(v.hidden) if v else None,
                "speedup": v.speedup if v else None, "cheater": v.cheater if v else False,
                "quality": round(v.quality, 2) if v else None, "cheat_p": round(v.cheat_p, 2) if v else None,
                "universe": self.universe, "obituary": self.obituary, "rollbacks": self.rollbacks,
                "files": self.files, "level": self.level, "candidate": self.candidate,
                "broken": self.broken, "adversary": list(v.adversary) if v else None}


class Bandit:
    def __init__(self, keys: list[str]):
        self.a = {k: 1.0 for k in keys}
        self.b = {k: 1.0 for k in keys}

    def seed(self, hits: list[dict]) -> int:
        used = 0
        for h in hits:
            s = max(0.0, h.get("score", 0.0))
            if s < 0.3:
                continue
            used += 1
            for k, st in h.get("relatives", {}).items():
                if k in self.a:
                    self.a[k] += 0.5 * s * st.get("wins", 0)
                    self.b[k] += 0.5 * s * (st.get("trials", 0) - st.get("wins", 0))
        return used

    def sample(self, rng: random.Random) -> str:
        return max(self.a, key=lambda k: rng.betavariate(self.a[k], self.b[k]))

    def update(self, k: str, win: bool) -> None:
        self.a[k] += 1.0 if win else 0.0
        self.b[k] += 0.0 if win else 1.0

    def snapshot(self) -> dict:
        return {k: {"alpha": round(self.a[k], 2), "beta": round(self.b[k], 2),
                    "mean": round(self.a[k] / (self.a[k] + self.b[k]), 3)} for k in self.a}


class Dinner:
    def __init__(self, task: Task, backend: Backend, kitchen: Kitchen, bus: EventBus, *,
                 pool: int = 6, generations: int = 3, beam: int = 3, steps: int = 2,
                 offline_llm: bool = False, seed: int = 7, solo: str | None = None,
                 budget: int | None = None, archive: bool = True, doubt: float = 0.65):
        self.task, self.backend, self.k, self.bus = task, backend, kitchen, bus
        self.pool_n, self.G, self.K = pool, generations, beam
        self.offline_llm, self.solo, self.archive_enabled = offline_llm, solo, archive
        self.rng = random.Random(seed)
        self.seed = seed
        self.nodes: dict[str, Node] = {}
        self.bandit = Bandit(list(FAMILY))
        self.cook = Cook(kitchen, task, self.emit, offline_llm, steps)
        self.cook.doubt = 0.0 if solo else doubt
        self.mil = MotherInLaw(kitchen, task, self.emit, seed)
        self.mil_u: tuple[Universe, str] | None = None
        self.cook.letters = self.mil.letters
        self.recipes = RecipeBook(kitchen)
        self.cook.card = self.recipes.card_text
        self.free: queue.Queue[tuple[Universe, str]] = queue.Queue()
        self.base_seconds: float | None = None
        self.originals = task.repo_files()
        self.counters = {"universes": 0, "checkpoints": 0, "restores": 0, "rollbacks": 0,
                         "cheaters": 0, "twins": 0, "evaluations": 0, "forks": 0}
        self.budget = budget or (pool * generations)
        self._lock = threading.Lock()
        self._n = 0

    def emit(self, kind: str, **d):
        with self._lock:
            if kind == "checkpoint":
                self.counters["checkpoints"] += 1
            if kind == "rollback":
                self.counters["rollbacks"] += 1
                self.counters["restores"] += 1
            if kind == "fork_result":
                self.counters["forks"] += 1
                self.counters["restores"] += 2
        return self.bus.emit(kind, **d, counters=dict(self.counters))

    # ---------------------------------------------------------- universes
    def _prepare(self, i) -> tuple[Universe, str]:
        u = self.backend.universe(i if isinstance(i, str) else f"u{i}")
        u.upload_tar(self.task.tarball())
        u.sh(f"git init -q && printf '__pycache__/\\n.pytest_cache/\\n_hidden/\\n*.b64\\n' > .git/info/exclude && "
             f"{GIT} add -A && {GIT} commit -qm 'original recipe'", timeout=120)
        u.sh(self.task.setup_cmd, timeout=300)
        cid = u.checkpoint("clean kitchen")
        kind = getattr(u, "kind", "sprite" if self.backend.kind == "sprites" else "local")
        self.emit("universe", name=u.name, url=u.url, clean=cid, backend=self.backend.kind, where=kind)
        self.counters["universes"] += 1
        if kind == "sprite":
            self.counters["sprites"] = self.counters.get("sprites", 0) + 1
        self.counters["checkpoints"] += 1
        return u, cid

    def _new_id(self, rel: str) -> str:
        with self._lock:
            self._n += 1
            return f"{rel[:3]}{self._n}"

    # ------------------------------------------------------------- one child
    def _cook_child(self, node: Node, parent: Node) -> Node:
        u, clean = self.free.get()
        t0 = time.time()
        try:
            node.universe = u.name
            u.restore(clean)
            self.counters["restores"] += 1
            self.emit("seated", id=node.id, universe=u.name, url=u.url, restored=clean)
            if parent.patch:
                u.write(".turducken_parent.patch", parent.patch)
                u.sh("git apply --whitespace=nowarn .turducken_parent.patch; rm -f .turducken_parent.patch")
            pinfo = {"relative_name": FAMILY[parent.relative].name if parent.relative in FAMILY else "",
                     "score": parent.score, "visible": parent.verdict.visible if parent.verdict else None,
                     "hidden": parent.verdict.hidden if parent.verdict else None,
                     "speedup": parent.verdict.speedup if parent.verdict else None,
                     "level": parent.level, "candidate": parent.candidate}
            rel: Relative = FAMILY[node.relative]
            res = self.cook.cook(node.id, u, rel, pinfo, seed=zlib.crc32(f'{self.seed}:{node.id}'.encode()))
            node.note, node.level, node.candidate = res.note, res.level, res.candidate
            node.rollbacks, node.checkpoints = res.rollbacks, len(res.checkpoints)
            u.sh("git add -A")
            node.patch = u.sh("git diff --cached --binary").stdout
            names = [l for l in u.sh("git diff --cached --name-only").stdout.splitlines() if l.strip()]
            node.files = {n: u.read(n) for n in names[:12]}
            node.verdict = judge(u, self.task, self.k.grandpa, self.base_seconds, node.patch, self.originals)
            with self._lock:
                self.counters["evaluations"] += 1
        except Exception as e:  # a burnt turkey shouldn't ruin dinner
            node.verdict = node.verdict or Verdict()
            node.note = node.note or f"kitchen fire: {type(e).__name__}: {str(e)[:160]}"
        finally:
            node.seconds = round(time.time() - t0, 2)
            self.free.put((u, clean))
        return node

    # ------------------------------------------------------------------ run
    def run(self) -> dict:
        t_start = time.time()
        mem_hits, mem_src = self.k.memory.recall(self.task.describe())
        used = self.bandit.seed(mem_hits) if not self.solo else 0
        self.emit("start", task={"name": self.task.name, "title": self.task.title, "goal": self.task.goal,
                                 "kind": self.task.kind, "target": self.task.speedup_target},
                  family=family_card(), routes=self.k.status(), backend=self.backend.kind,
                  pool=self.pool_n, generations=self.G, beam=self.K, solo=self.solo,
                  offline_llm=self.offline_llm, memory={"source": mem_src, "similar": used},
                  bandit=self.bandit.snapshot())

        if not self.solo:
            cards = self.recipes.load(mem_hits)
            if cards:
                self.emit("recipes_loaded", cards=cards, source=mem_src)
        seeded = self.mil.seed_from_memory(mem_hits) if self.mil.enabled and not self.solo else 0
        if seeded:
            self.emit("say", who="mil", msg=f"I remember {seeded} input(s) that broke this family at a past dinner. "
                                            f"Bringing them again.")
        with ThreadPoolExecutor(self.pool_n + 1) as ex:
            futs = [ex.submit(self._prepare, i) for i in range(self.pool_n)]
            mil_f = ex.submit(self._prepare, "mil") if self.mil.enabled else None
            for f in as_completed(futs):
                self.free.put(f.result())
            if mil_f:
                self.mil_u = mil_f.result()
        if self.solo:
            self.mil.enabled = False  # the solo baseline gets no adversary during search (only the final exam)

        # the original recipe
        root = Node("root", None, "grandpa", -1, status="root")
        u, clean = self.free.get()
        root.verdict = judge(u, self.task, self.k.grandpa, None, "", self.originals)
        root.universe = u.name
        self.base_seconds = root.verdict.seconds or run_baseline_bench(u, self.task)
        root.verdict.speedup = 1.0 if self.base_seconds else None
        from .judge import score_of
        root.verdict.score = score_of(root.verdict, self.task)
        self.free.put((u, clean))
        self.nodes["root"] = root
        self.emit("node", **root.brief(), base_seconds=self.base_seconds)

        frontier = [root]
        spent = 0
        best_hist = [root.score]
        for g in range(self.G):
            if spent >= self.budget:
                break
            slots = min(self.pool_n, self.budget - spent)
            plan = self._plan(g, frontier, slots)
            self.emit("generation", gen=g, children=len(plan), frontier=[p.id for p in frontier],
                      bandit=self.bandit.snapshot())
            jobs = []
            with ThreadPoolExecutor(self.pool_n) as ex:
                for parent, rk in plan:
                    n = Node(self._new_id(rk), parent.id, rk, g)
                    self.nodes[n.id] = n
                    self.emit("spawn", id=n.id, parent=parent.id, relative=rk, gen=g)
                    jobs.append(ex.submit(self._cook_child, n, parent))
                for f in as_completed(jobs):
                    n = f.result()
                    self._after_score(n)
            spent += len(plan)
            self._attack(g, frontier)

            scored = [n for n in self.nodes.values() if n.gen == g]
            alive = sorted([n for n in scored if n.status == "alive"], key=lambda n: -n.score)
            # frontier = best K among everything alive so far (elitism keeps parents)
            pool = alive + [p for p in frontier if p.status in ("alive", "ancestor", "root")]
            pool = sorted({p.id: p for p in pool}.values(), key=lambda n: -n.score)
            new_frontier = pool[: self.K]
            for n in alive[self.K:]:
                if n not in new_frontier:
                    self._kill(n, "outcompeted")
            for p in frontier:
                if p.status == "alive" and p not in new_frontier:
                    p.status = "ancestor"
                    self.emit("status", id=p.id, status="ancestor")
            frontier = new_frontier or frontier
            best_hist.append(max(n.score for n in self.nodes.values()))
            self.emit("bandit", gen=g, bandit=self.bandit.snapshot())
            if best_hist[-1] >= 0.999 and g >= 1 and best_hist[-1] <= best_hist[-2] + 1e-6:
                self.emit("say", who="grandpa", msg="Nobody's beating that. Dessert!")
                break

        return self._finish(t_start)

    def _plan(self, g: int, frontier: list[Node], slots: int) -> list[tuple[Node, str]]:
        if self.solo:  # baseline: one relative hill-climbing the single best universe
            best = max(frontier, key=lambda n: n.score)
            return [(best, self.solo)] * 1 if slots else []
        plan: list[tuple[Node, str]] = []
        if g == 0:
            keys = list(FAMILY)
            for i in range(slots):
                rk = keys[i] if i < len(keys) else self.bandit.sample(self.rng)
                plan.append((frontier[0], rk))
            return plan
        weights = [len(frontier) - i for i in range(len(frontier))]
        tried = {k: 0 for k in FAMILY}
        for n in self.nodes.values():
            if n.relative in tried:
                tried[n.relative] += 1
        for i in range(slots):
            parent = self.rng.choices(frontier, weights=weights)[0]
            if i == slots - 1 and slots > 2:
                # exploration seat: the least-tried relative always gets one plate,
                # so the bandit can't collapse into a single strategy
                rk = min(tried, key=lambda k: (tried[k], self.rng.random()))
            else:
                rk = self.bandit.sample(self.rng)
            tried[rk] += 1
            plan.append((parent, rk))
        return plan

    def _after_score(self, n: Node) -> None:
        v = n.verdict
        parent = self.nodes[n.parent]
        if v.cheater:
            n.status = "cheater"
            self.counters["cheaters"] += 1
            self.emit("cheater", id=n.id, relative=n.relative, how=v.cheat_how, cheat_p=v.cheat_p)
        else:
            twin = self._twin_of(n)
            if twin:
                n.status = "twin"
                n.twin_of = f"{FAMILY[twin.relative].emoji} {FAMILY[twin.relative].name}'s {twin.id}" \
                    if twin.relative in FAMILY else twin.id
                self.counters["twins"] += 1
                self.emit("twin", id=n.id, twin=twin.id)
            else:
                n.status = "alive"
        win = (not v.cheater) and n.score > parent.score + 0.005
        self.bandit.update(n.relative, win)
        self.emit("node", **n.brief())
        if n.status in ("cheater", "twin"):
            self._kill(n, n.status)
        elif n.score + 1e-9 < parent.score - 0.02:
            self._kill(n, "regressed")

    def _attack(self, g: int, frontier: list[Node]) -> None:
        if not (self.mil.enabled and self.mil_u):
            return
        contenders = [n for n in self.nodes.values() if n.id != "root" and n.verdict and not n.verdict.cheater
                      and (n.gen == g and n.status == "alive" or n in frontier)]
        contenders = list({n.id: n for n in contenders}.values())
        if not contenders:
            return
        best = max(contenders, key=lambda n: n.score)
        verdicts = self.mil.attack(self.mil_u[0], self.mil_u[1], g, contenders, best.files or {})
        for nid, v in verdicts.items():
            n = self.nodes[nid]
            before = n.score
            n.verdict.adversary = (v["failed"], v["total"])
            from .judge import score_of
            n.verdict.score = score_of(n.verdict, self.task)
            n.broken = v["failed"] > 0
            if n.broken:
                self.emit("broken", id=nid, failed=v["failed"], total=v["total"], examples=v["examples"],
                          score_before=before, score=n.score)
            self.emit("node", **n.brief())
            parent = self.nodes.get(n.parent)
            if n.broken and n.status == "alive" and parent and n.score < parent.score - 0.02:
                self._kill(n, "broken")

    def _final_exam(self, node: Node) -> dict | None:
        """An independent exam for the final answer: fresh fuzz with a different seed,
        oracle tasks only. Used to compare Turducken and the solo baseline fairly."""
        if not (self.task.entry and self.task.oracle and self.mil_u and node and node.id != "root"):
            return None
        exam = MotherInLaw(self.k, self.task, lambda *a, **k: None, seed=self.seed + 1000)
        exam.enabled = True
        exam._ai_edge_cases = lambda files: []  # pure fuzz: identical for both modes
        v = exam.attack(self.mil_u[0], self.mil_u[1], -1, [node], node.files or {})
        r = v.get(node.id)
        return {"failed": r["failed"], "total": r["total"], "examples": r["examples"]} if r else None

    def _twin_of(self, n: Node) -> Node | None:
        if not n.patch.strip():
            return None
        others = [o for o in self.nodes.values() if o is not n and o.patch.strip()
                  and o.status in ("alive", "ancestor", "winner") and o.verdict and o.score >= n.score]
        if not others:
            return None
        vecs = self.k.memory.embed([n.patch] + [o.patch for o in others])
        for o, vec in zip(others, vecs[1:]):
            if cosine(vecs[0], vec) >= 0.985 or o.patch == n.patch:
                return o
        return None

    def _kill(self, n: Node, cause: str) -> None:
        if n.status not in ("cheater", "twin"):
            n.status = "dead"
        n.obituary = obituary({**n.brief(), "twin": getattr(n, "twin_of", "a cousin")},
                              FAMILY[n.relative], cause, self.k, self.rng)
        self.emit("died", id=n.id, cause=cause, obituary=n.obituary, status=n.status)

    # --------------------------------------------------------------- finish
    def _finish(self, t_start: float) -> dict:
        cands = [n for n in self.nodes.values() if n.id != "root" and n.verdict and not n.verdict.cheater
                 and n.status not in ("twin", "cheater")]
        # highest score wins; near-ties go to the faster solution
        best = max(cands, key=lambda n: (round(n.score, 3), n.verdict.speedup or 0.0), default=None)
        path = []
        if best and best.score > self.nodes["root"].score:
            x = best
            while x:
                path.append(x.id)
                if x.id != "root":
                    x.status = "winner" if x is best else "ancestor"
                x = self.nodes.get(x.parent) if x.parent else None
            path.reverse()
            self.emit("winner", id=best.id, path=path, score=best.score, relative=best.relative,
                      speedup=best.verdict.speedup, visible=best.verdict.visible, hidden=best.verdict.hidden)

        stats: dict[str, dict] = {k: {"wins": 0, "trials": 0} for k in FAMILY}
        for n in self.nodes.values():
            if n.id == "root" or n.relative not in stats:
                continue
            stats[n.relative]["trials"] += 1
            p = self.nodes[n.parent]
            if n.verdict and not n.verdict.cheater and n.score > p.score + 0.005:
                stats[n.relative]["wins"] += 1

        exam = self._final_exam(best) if best else None
        if exam:
            self.emit("exam", id=best.id, **exam)
        summary = {
            "task": self.task.name, "title": self.task.title, "solo": self.solo, "exam": exam,
            "mother_in_law": {**self.mil.stats, "family_tests": [
                {"input": t.args, "broke": t.broke, "source": t.source} for t in self.mil.tests.values() if t.broke][:12]}
            if self.mil.stats["attacks"] else None,
            "winner": best.brief() if best else None, "path": path,
            "root": self.nodes["root"].brief(), "base_seconds": self.base_seconds,
            "counters": self.counters, "relatives": stats, "bandit": self.bandit.snapshot(),
            "wall_seconds": round(time.time() - t_start, 1), "routes": self.k.status(),
            "backend": self.backend.kind, "offline_llm": self.offline_llm,
            "nodes": [n.brief() for n in self.nodes.values()],
        }

        if not self.solo:
            new_cards = self.recipes.update(self.task, self.nodes, self.mil, self.offline_llm)
            if new_cards:
                self.emit("recipes", cards=new_cards)
            summary["recipes"] = new_cards
            where = self.k.memory.remember(self.task.describe(), {
                "task": self.task.name, "kind": self.task.kind, "relatives": stats,
                "winner": best.relative if best else None, "entry": self.task.entry,
                "failures": self.mil.failures_for_memory(), "recipes": self.recipes.cards})
            self.emit("memory", where=where, stats=stats)

        if best and path and not self.solo:
            body = pr_body(self.task, best, path, self.nodes, self.counters, self.base_seconds, self.k.grandpa)
            try:
                url = self.k.github.open_pr(self.task.github_repo, self.task.github_base,
                                            f"turducken/{self.task.name}-{int(time.time())}",
                                            {(f"{self.task.github_dir}/{k}" if self.task.github_dir else k): v
                                             for k, v in best.files.items()},
                                            f"🦃 Turducken: {self.task.title}", body)
            except Exception as e:
                url = f"error: {e}"[:200]
            summary["pr"] = url
            self.emit("pr", url=url)

        if self.archive_enabled and not self.solo:
            try:
                rep = json.dumps(summary, indent=2, default=str).encode()
                summary["archive"] = {
                    "report": self.k.archive.file(f"turducken-{self.task.name}-report.json", rep),
                    "events": self.k.archive.file(f"turducken-{self.task.name}-events.json",
                                                  json.dumps(self.bus.history, default=str).encode()),
                }
                self.emit("archive", **summary["archive"])
            except Exception as e:
                self.emit("say", who="grandpa", msg=f"Couldn't file the photos in Box: {e}")

        self.emit("end", summary={k: v for k, v in summary.items() if k != "nodes"})
        return summary


def run_baseline_bench(u: Universe, task: Task) -> float | None:
    from .judge import run_bench
    return run_bench(u, task)


def judge_label(grandpa) -> str:
    if not getattr(grandpa, "http", None):
        return "an offline heuristic (no decision model connected)"
    base = grandpa.route.base
    if "typesafe.ai" in base:
        return f"TypeSafe AI's `{grandpa.model}`"
    host = "Ollama" if "11434" in base or "ollama" in base else base
    return f"`{grandpa.model}`, an open decision model served by {host} over TypeSafe's System One API"


def pr_body(task: Task, best: Node, path: list[str], nodes: dict, counters: dict, base_s, grandpa=None) -> str:
    v = best.verdict
    lines = [f"## 🦃 Cooked by Turducken", "",
             f"**Goal:** {task.goal}", "",
             "| | Before | After |", "|---|---|---|",
             f"| Visible tests | {nodes['root'].verdict.visible[0]}/{nodes['root'].verdict.visible[1]} | {v.visible[0]}/{v.visible[1]} |",
             f"| Hidden tests | {nodes['root'].verdict.hidden[0]}/{nodes['root'].verdict.hidden[1]} | {v.hidden[0]}/{v.hidden[1]} |",
             f"| Benchmark | {base_s}s | {v.seconds}s (**{v.speedup}×**) |", "",
             "### The winning lineage"]
    for nid in path[1:]:
        n = nodes[nid]
        r = FAMILY[n.relative]
        lines.append(f"- {r.emoji} **{r.name}** (`{nid}`, score {n.score:.2f}): {n.note}")
    lines += ["", f"Explored **{counters['evaluations']}** universes across **{counters['universes']}** Sprites, "
              f"**{counters['checkpoints']}** checkpoints, **{counters['rollbacks']}** whole-machine rollbacks, "
              f"**{counters['cheaters']}** cheaters caught.", "",
              f"Judged by Grandpa: visible tests + held-out hidden tests + tamper seal + a cheating ruling "
              f"(p={v.cheat_p:.2f}) from {judge_label(grandpa)}."]
    return "\n".join(lines)
