"""turducken — command line.

  turducken doctor                      check every sponsor connector, live
  turducken dinner tasks/primes         run one dinner (tree search) on a task
  turducken bench                       Turducken vs a solo agent on every task
  turducken replay runs/primes.jsonl    replay a recorded dinner on the dashboard
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

from .backends import make_backend
from .connectors import Kitchen, discover_gateway, resolve_routes
from .events import EventBus
from .search import Dinner
from .task import Task

HERE = Path(__file__).resolve().parent.parent
RUNS = Path(os.environ.get("TURDUCKEN_RUNS", HERE / "runs"))


def _kitchen(offline: bool) -> Kitchen:
    return Kitchen.build(RUNS, offline=offline)


def cmd_doctor(a):
    print("🦃 Turducken doctor\n")
    gw = discover_gateway()
    print(f"Sprites gateway connectors found: {sorted(gw) or 'none (not inside a Sprite, or none authorised)'}")
    routes = resolve_routes()
    k = Kitchen.build(RUNS)
    checks = {
        "anthropic": lambda: k.llm.chat("anthropic", os.environ.get("TURDUCKEN_CLAUDE_MODEL", "claude-sonnet-5-5"),
                                        "Reply with one word.", "Say: gobble", max_tokens=10),
        "ollama": lambda: k.llm.chat("ollama", os.environ.get("TURDUCKEN_OLLAMA_SMALL", "gpt-oss:20b"),
                                     "Reply with one word.", "Say: gobble", max_tokens=10),
        "typesafe": lambda: k.grandpa.decide("The turkey is golden brown and fully cooked.",
                                             {"done": {"type": "noul", "instructions": "Is the turkey done?"}}),
        "pinecone": lambda: (k.memory.embed(["turducken"]), k.memory.embed_mode,
                             k.memory.recall("turducken test", 1)[1])[1:],
        "apify": lambda: k.research.research("turducken recipe", "")[1],
        "github": lambda: k.github.http.req("GET", "/user").json().get("login"),
        "box": lambda: k.archive.http.req("GET", "/2.0/users/me").json().get("login"),
    }
    ok = 0
    for svc, r in routes.items():
        line = f"  {svc:<11} {r.mode:<8}"
        if r.live and svc in checks:
            try:
                res = checks[svc]()
                if isinstance(res, dict) and "_error" in res:
                    raise RuntimeError(res["_error"]["value"])
                if svc == "apify" and res != "apify":
                    raise RuntimeError(k.research.last_error or "fell back to offline")
                if svc == "pinecone" and res[-1] != "pinecone":
                    raise RuntimeError(getattr(k.memory, "last_error", "") or "recall fell back to local")
                line += f" ✅ {str(res)[:70]}"
                ok += 1
            except Exception as e:
                line += f" ❌ {str(e)[:700]}"
        elif not r.live:
            line += " ⚪ offline stand-in"
        print(line)
    pine = os.environ.get("TURDUCKEN_URL_PINECONE_INDEX") or os.environ.get("PINECONE_INDEX_HOST")
    print(f"\n  pinecone index host: {pine or '⚠️  not set (memory stays local)'}")
    print(f"  sprites token:       {'✅' if os.environ.get('SPRITES_TOKEN') else '⚠️  SPRITES_TOKEN not set'}")
    print(f"\n{ok} live connectors working.")


def _narrate(bus: EventBus) -> None:
    """Print a one-line story of the dinner as it happens."""
    import threading
    from .relatives import FAMILY
    q = bus.subscribe()

    def who(ev):
        r = FAMILY.get(ev.get("relative", ""))
        return f"{r.emoji} {r.name}" if r else ev.get("id", "")

    def loop():
        while True:
            ev = q.get()
            k, t = ev["kind"], f"[{ev['t']:6.1f}s]"
            line = {
                "start": lambda: f"🦃 dinner started: {ev['task']['title']} ({ev['backend']}, pool {ev['pool']})",
                "universe": lambda: f"🍽  Sprite ready: {ev['name']}",
                "generation": lambda: f"🎩 course {ev['gen'] + 1}: {ev['children']} plates",
                "spawn": lambda: f"   {who(ev)} starts cooking ({ev['id']})",
                "rollback": lambda: f"   🕰  rolled back {ev['id']}'s whole machine: {ev['reason']}",
                "node": lambda: (f"   judged the original recipe" if ev["id"] == "root" else
                                 f"   {who(ev)} {ev['id']}: score {ev['score']:.2f}, tests {ev['visible']}, "
                                 f"hidden {ev['hidden']}, speedup {ev['speedup']}"),
                "cheater": lambda: f"   🚨 {ev['id']} caught cheating: {ev['how']}",
                "winner": lambda: f"🥧 winner {ev['id']}: {ev['speedup']}x faster, score {ev['score']:.3f}",
                "pr": lambda: f"🐙 PR: {ev['url']}",
                "end": lambda: "✅ dinner over",
            }.get(k)
            if line:
                try:
                    print(t, line(), flush=True)
                except Exception:
                    pass
            if k == "end":
                return

    threading.Thread(target=loop, daemon=True).start()


def run_dinner(task_path: str, a, bus: EventBus | None = None, solo: str | None = None,
               tag: str = "") -> dict:
    task = Task.load(task_path)
    if a.repo:
        task.github_repo = a.repo
    RUNS.mkdir(parents=True, exist_ok=True)
    name = f"{task.name}{tag}"
    bus = bus or EventBus(RUNS / f"{name}.jsonl")
    _narrate(bus)
    print("(this prints as it goes; the first lines can take a minute)", flush=True)
    kitchen = _kitchen(a.offline)
    offline_llm = a.offline or not any(kitchen.llm.available(p) for p in ("anthropic", "ollama", "openrouter"))
    if offline_llm and not a.offline:
        print("⚠️  No live LLM route — running an OFFLINE REHEARSAL (scripted attempts).", file=sys.stderr)
    backend = make_backend(a.backend, prefix=f"tdk-{task.name}{tag.replace('_','-')}")
    gens, pool = a.generations, a.pool
    if solo:  # same number of cooking attempts, one at a time
        gens, pool = a.pool * a.generations, 1
    try:
        d = Dinner(task, backend, kitchen, bus, pool=pool, generations=gens, beam=a.beam, steps=a.steps,
                   offline_llm=offline_llm, seed=a.seed, solo=solo, budget=a.pool * a.generations,
                   doubt=a.doubt)
        summary = d.run()
    finally:
        if not a.keep:
            backend.close()
    (RUNS / f"{name}.summary.json").write_text(json.dumps(summary, indent=2, default=str))
    return summary


def cmd_dinner(a):
    from .server import serve
    bus = None
    if a.serve:
        task = Task.load(a.task)
        RUNS.mkdir(parents=True, exist_ok=True)
        bus = EventBus(RUNS / f"{task.name}.jsonl")
        serve(bus, a.port, RUNS / "bench.json")
        print(f"🍽  dashboard: http://localhost:{a.port}")
    s = run_dinner(a.task, a, bus)
    w = s.get("winner")
    print(json.dumps({"winner": w and {k: w[k] for k in ("id", "relative", "score", "visible", "hidden", "speedup")},
                      "counters": s["counters"], "pr": s.get("pr"), "wall_seconds": s["wall_seconds"]}, indent=2))
    if a.serve:
        print("Dinner's over. Dashboard stays up — Ctrl+C to leave the table.")
        while True:
            time.sleep(3600)


def cmd_bench(a):
    tasks = a.tasks or sorted(str(p.parent) for p in (HERE / "tasks").glob("*/task.json"))
    results = []
    for t in tasks:
        for mode in ("turducken", "solo"):
            print(f"▶ {Path(t).name} · {mode}", flush=True)
            s = run_dinner(t, a, solo=a.solo if mode == "solo" else None,
                           tag="" if mode == "turducken" else "_solo")
            w = s.get("winner") or s["root"]
            results.append({"task": s["task"], "title": s["title"], "mode": mode,
                            "score": w["score"], "visible": w["visible"], "hidden": w["hidden"],
                            "speedup": w["speedup"], "cheaters": s["counters"]["cheaters"],
                            "rollbacks": s["counters"]["rollbacks"], "evaluations": s["counters"]["evaluations"],
                            "wall": s["wall_seconds"], "winner_relative": w["relative"],
                            "offline_llm": s["offline_llm"], "backend": s["backend"],
                            "root_score": s["root"]["score"], "exam": s.get("exam"),
                            "mil": (s.get("mother_in_law") or {}).get("bugs")})
            print(f"  score {w['score']:.3f}  hidden {w['hidden']}  speedup {w['speedup']}", flush=True)
    out = {"generated": time.strftime("%Y-%m-%d %H:%M:%S"), "budget": a.pool * a.generations,
           "solo_relative": a.solo, "results": results}
    (RUNS / "bench.json").write_text(json.dumps(out, indent=2))
    print(f"\nwrote {RUNS / 'bench.json'}")


def cmd_replay(a):
    from .server import serve
    bus = EventBus(None)
    evs = [json.loads(l) for l in Path(a.events).read_text().splitlines() if l.strip()]
    srv = serve(bus, a.port, RUNS / "bench.json")
    print(f"🍽  replaying {len(evs)} events at {a.speed}x on http://localhost:{a.port}")
    t_prev = 0.0
    for ev in evs:
        time.sleep(max(0.0, (ev["t"] - t_prev) / a.speed))
        t_prev = ev["t"]
        bus.emit(ev.pop("kind"), **{k: v for k, v in ev.items() if k != "t"})
    while True:
        time.sleep(3600)


def cmd_share(a):
    """Copy run recordings (events, summary, benchmark) into <repo>/demo/ on GitHub."""
    import base64
    k = _kitchen(False)
    if not k.github.http:
        sys.exit("GitHub connector isn't live; check `turducken doctor`.")
    names = [f"{t}.jsonl" for t in a.tasks] + [f"{t}.summary.json" for t in a.tasks] + ["bench.json"]
    for n in names:
        p = RUNS / n
        if not p.exists():
            print(f"  skip {n} (not found)")
            continue
        path = f"demo/{n}"
        sha = None
        try:
            sha = k.github.http.req("GET", f"/repos/{a.repo}/contents/{path}").json().get("sha")
        except Exception:
            pass
        body = {"message": f"turducken: share {n}", "content": base64.b64encode(p.read_bytes()).decode()}
        if sha:
            body["sha"] = sha
        k.github.http.req("PUT", f"/repos/{a.repo}/contents/{path}", json=body)
        print(f"  ✅ {path}")
    print(f"\nShared to https://github.com/{a.repo}/tree/main/demo")


def cmd_url(a):
    """Print the kitchen Sprite's URL, optionally making it public for the dashboard."""
    from sprites import SpritesClient
    from sprites.types import URLSettings
    c = SpritesClient(token=os.environ.get("SPRITES_TOKEN"))
    sp = c.get_sprite(a.name)
    if a.public:
        sp.update_url_settings(URLSettings(auth="public"))
        sp = c.get_sprite(a.name)
    print(sp.url)


def main(argv=None):
    p = argparse.ArgumentParser(prog="turducken", description="An agent that cooks agents inside agents.")
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp):
        sp.add_argument("--backend", default=os.environ.get("TURDUCKEN_BACKEND", "sprites"), choices=["sprites", "local"])
        sp.add_argument("--offline", action="store_true", help="rehearsal: no network calls at all")
        sp.add_argument("--pool", type=int, default=6, help="parallel Sprites")
        sp.add_argument("--generations", type=int, default=3)
        sp.add_argument("--beam", type=int, default=3)
        sp.add_argument("--steps", type=int, default=2, help="cook steps per universe")
        sp.add_argument("--seed", type=int, default=7)
        sp.add_argument("--repo", default="", help="owner/name to open the PR against")
        sp.add_argument("--keep", action="store_true", help="keep Sprites after the run")
        sp.add_argument("--doubt", type=float, default=0.65, help="fork when the judge is less sure than this (0 = off)")

    sp = sub.add_parser("doctor"); sp.set_defaults(f=cmd_doctor)
    sp = sub.add_parser("dinner"); sp.add_argument("task"); common(sp)
    sp.add_argument("--serve", action="store_true"); sp.add_argument("--port", type=int, default=8080)
    sp.set_defaults(f=cmd_dinner)
    sp = sub.add_parser("bench"); sp.add_argument("tasks", nargs="*"); common(sp)
    sp.add_argument("--solo", default="aunt", help="relative used for the single-agent baseline")
    sp.set_defaults(f=cmd_bench)
    sp = sub.add_parser("share"); sp.add_argument("--repo", required=True)
    sp.add_argument("tasks", nargs="*", default=["primes", "editdist"]); sp.set_defaults(f=cmd_share)
    sp = sub.add_parser("url"); sp.add_argument("--name", default="turducken-kitchen")
    sp.add_argument("--public", action="store_true"); sp.set_defaults(f=cmd_url)
    sp = sub.add_parser("replay"); sp.add_argument("events"); sp.add_argument("--speed", type=float, default=1.0)
    sp.add_argument("--port", type=int, default=8080); sp.set_defaults(f=cmd_replay)
    a = p.parse_args(argv)
    a.f(a)


if __name__ == "__main__":
    main()
