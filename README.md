# 🦃 Turducken

**An agent that cooks agents inside agents inside agents.**

Give Turducken a repo and a goal. A Thanksgiving family of coding agents cooks in parallel,
**each relative in its own Fly.io Sprite**. Promising universes split again, broken machines are
rewound from checkpoints, an adversary attacks everyone's cooking, and the winning lineage
ships itself as a pull request.

![dashboard](docs/dashboard.png)

## Live results (real Sprites, real Claude, Nov 29 2026)

| Dinner | Winner | Speed-up | Tests | Final exam | Pull request |
|---|---|---|---|---|---|
| Edit distance (exponential recursion) | 👵 Grandma | **24,696×** | 3/3 visible · 2/2 hidden | 63/63 | [playground #2](https://github.com/manaal28azhar-max/turducken-playground/pull/2) |
| Word frequency (quadratic scans) | 💅 Aunt | **309×** | 2/2 visible · 4/4 hidden | 60/60 | [playground #3](https://github.com/manaal28azhar-max/turducken-playground/pull/3) |

Across both dinners: 42 checkpoints, 34 whole-machine restores, 2 forked futures, 7 twin universes merged,
437 adversarial inputs (68 written by AI), Pinecone memory recalled dinner one at the start of dinner two,
and the Cousin researched the live web through Apify. Recordings: [`demo/`](demo/) (replay them with
`python3 -m turducken replay demo/editdist.jsonl`).

> **Quota note.** Fly's free trial allows 3 Sprites at once (one is the kitchen). Turducken gives as many
> universes as the quota allows their own Sprite and runs the rest, plus the Mother-in-Law's harness, inside
> the kitchen Sprite; the dashboard counts only real Sprites. Edit distance ran on 2 universe Sprites,
> word frequency on 5. With a paid org every universe gets its own Sprite.

## What's new here

Tree search for coding agents is an active research area (e.g. SWE-Search, DARS, CodeTree), and
so is checkpoint/rollback for agent sandboxes. Turducken builds on both, and adds four things we
haven't seen combined:

1. **🧐 The Mother-in-Law: adversarial differential testing.** Every course, an adversary in the kitchen
   Sprite throws seeded fuzz and AI-written edge cases at every contender. For speed-up tasks the
   **slow original code is a correctness oracle**: any disagreement is a *proven* bug, even when no
   test covers it. Otherwise the majority of independent universes is the reference.
2. **Bugs are shared across branches and across dinners.** Every input that breaks one universe
   becomes a family test that every future universe is scored on, and is quoted in every relative's
   prompt ("this broke your cousin"). Failure modes are stored in **Pinecone** and replayed at the
   next dinner on a similar task. Published tree-search agents note that independently generated
   branches rarely share knowledge; this is our answer.
3. **⑂ Fork on doubt.** Before cooking, a relative proposes two different plans and Grandpa (a
   System One decision model) picks one **with a calibrated confidence**. If confidence is below 65%,
   the Sprite tries *both futures* from the same checkpoint, restoring the entire machine in between,
   and keeps the better. Compute is spent exactly where the judge is unsure.
4. **📜 Recipe cards: strategies learned across dinners.** After each dinner every relative's card
   is rewritten from what happened to it (won, disqualified, broken by the in-law) and stored in
   Pinecone. The next dinner loads it into that relative's prompt; cards go v1, v2, v3.

On top of: whole-machine rollback when an agent wrecks its Sprite, a tamper seal on tests, held-out
hidden tests, Thompson-sampling allocation across relatives, and a final independent exam.

---

## Why this only works on Sprites

| Sprites feature | What Turducken does with it |
|---|---|
| Hardware-isolated Linux computers | Every universe is a real machine. Relatives can `pip install`, rewrite, or wreck anything, and nothing leaks between branches. |
| Checkpoints in ~300 ms, copy-on-write | Before every cooking step, the universe checkpoints. If the step breaks the *machine* (a bad package install shadows the test runner, outside the repo where `git checkout` can't reach), Turducken **restores the whole Sprite** and the relative tries again. |
| Restore as "clean kitchen" | Sprites are pooled. Every new child gets a Sprite restored to its pristine checkpoint, then inherits its parent's exact state as a patch. That's cheap, exact forking of a search tree. |
| Many Sprites at once | A generation cooks in parallel across the pool, so wall-clock time scales with *depth*, not breadth. |
| Per-Sprite HTTPS URL on :8080 | The live dashboard is served straight from the kitchen Sprite. |
| Connectors (keys never touch the Sprite) | Every sponsor API below is reached through the Sprites gateway. Agents can run arbitrary code because there's no secret on the machine to steal. |

## The family (search strategies)

| | Relative | Strategy | Model |
|---|---|---|---|
| 👵 | Grandma | Smallest correct change, edge cases first | Claude (Anthropic connector), temp 0.2 |
| 🧔 | Weird Uncle | Radical rewrites, unusual algorithms | Claude (or any Ollama model) |
| 🔎 | Cousin Who Googles | Researches the web first, then applies the best known technique | Claude + **Apify** |
| 💅 | Overachiever Aunt | Asymptotics first, then constant factors, then polish | Claude, temp 0.6 |
| 👶 | The Toddler | Cheap, fast, chaotic baseline | A small open model served by **Ollama inside a Sprite** (`qwen2.5-coder:1.5b`) |
| 🧐 | The Mother-in-Law (adversary) | Breaks everyone's cooking: fuzz + AI edge cases, differential testing against the original | Claude + the kitchen Sprite |
| 🎩 | Grandpa (judge) | Rules on every dish | **TypeSafe's System One API**: Jev when a TypeSafe key is set, or an open decision model (`tev1:0.8b`) served by Ollama in the Sprite |

Diversity is the point. A tree search is only as good as how different its branches are.

## How a dinner works

```mermaid
flowchart LR
  A[Original recipe] --> G0{First course<br/>every relative cooks once}
  G0 --> J[Grandpa judges<br/>tests · hidden tests · benchmark<br/>tamper seal · TypeSafe ruling]
  J -->|best K survive| B[Bandit picks who cooks next<br/>Thompson sampling, priors from Pinecone]
  B --> C[Child universe:<br/>restore clean Sprite → apply parent patch → cook]
  C -->|step broke the machine| R[Restore Sprite checkpoint]
  R --> C
  C --> J
  J -->|winner| PR[GitHub pull request]
  J --> BOX[Box: report + full event log]
  J --> MEM[Pinecone: who won what]
```

1. **First course.** Every relative cooks from the original code, each in its own Sprite.
2. **Judging.** Grandpa scores each universe on visible tests (45%), *hidden* held-out tests (30%), benchmark speedup on a log scale (17%) and TypeSafe-rated code quality (8%).
3. **Selection.** The best *K* universes survive (beam search with elitism). The rest are cleared from the table, each with an obituary.
4. **Who cooks next.** Per-relative Beta posteriors, sampled with Thompson sampling. One exploration seat per course always goes to the least-tried relative, so the family can't collapse into one strategy.
5. **Repeat.** Children inherit their parent's exact state and improve on it. Near-identical universes are merged ("same person", detected via Pinecone embeddings).
6. **Dessert.** The winning lineage is opened as a PR, the full report and event log are filed in Box, and the family's win record goes into Pinecone so the next dinner starts smarter.

## Catching cheaters (reward hacking)

AI coding agents are known to "pass" by editing the tests or hard-coding the answers.
Grandpa has three layers:

1. **Tamper seal.** `tests/` and `bench.py` are sealed. Any edit is detected from the git
   diff, the real files are put back *before* scoring, and the universe is disqualified.
2. **Hidden tests.** Held-out tests are copied in only after the agent has finished, run, and
   deleted. Memorised answers fail them.
3. **A calibrated ruling.** TypeSafe AI's Jev decision model is asked, as a typed boolean with
   a probability, whether the diff special-cases inputs or weakens tests. p ≥ 0.7 means disqualified.

## Every sponsor does real work

| Sponsor | Role at the table | Where in code |
|---|---|---|
| **Fly.io Sprites** | Universes, checkpoints, whole-machine rollback, pooled forking, dashboard hosting, connectors gateway | `backends/sprites.py`, `connectors.py` |
| **TypeSafe AI** | Fork on doubt: a `choice` decision with calibrated confidence decides when to fork the machine. Grandpa speaks TypeSafe's System One API (`/v1/systemone`): a `noul` cheating ruling with a probability, and a `score` for quality. Runs on Jev, or on any System One model | `connectors.Grandpa`, `judge.py` |
| **Pinecone** | Family memory across dinners: who wins which kind of task (seeds the bandit), **which inputs broke us** (replayed by the Mother-in-Law), and **every relative's recipe card**; patch embeddings for twin detection | `connectors.FamilyMemory`, `search.Bandit.seed` |
| **Ollama** | Runs *inside the kitchen Sprite*: serves the Toddler's open coding model and Grandpa's open System One decision model. No API key, no bill. Ollama Cloud also works via the connector | `relatives.py`, `connectors.LLM`, `connectors.Grandpa` |
| **Apify** | The Cousin's web research (`apify/rag-web-browser`) | `connectors.Researcher` |
| **Box** | The family album: report and full replayable event log for every dinner | `connectors.Archive` |
| GitHub | Repo in, pull request out | `connectors.GitHub` |

Turducken never depends on one provider: if a model is unavailable or out of credits, the
relative falls through to the next connected one. All of them are discovered automatically from inside the kitchen Sprite via
`GET https://api.sprites.dev/v1/gateway/list`. No API keys live on any Sprite.

## The benchmark

Five tasks ship in `tasks/`, each with visible tests, hidden tests and a benchmark:

| Task | Kind | Goal |
|---|---|---|
| `primes` | performance | `count_primes()` is O(n²). Make it as fast as possible. |
| `durations` | bug fix | `parse_duration("1h 30m")` fails half its tests. Fix it, with strict validation. |
| `lru` | feature | Implement an O(1) LRU cache (the current one is a list). |
| `wordfreq` | performance | `top_words()` is quadratic. Make it fast with identical tie-breaking. |
| `editdist` | performance + trap | Edit distance is exponential. The obvious fix (memoised recursion) passes every visible test but crashes on the hidden 1,200-character strings; the real fix is a dynamic programme. |

`turducken bench` runs every task twice with **the same number of cooking attempts**: once
as the whole family (tree search, in parallel), once as a single relative hill-climbing alone.
Results appear in the dashboard's *Benchmark* tab.

## Run it

```bash
# 1. A kitchen Sprite
sprite create turducken-kitchen
sprite console -s turducken-kitchen

# 2. Inside it
git clone https://github.com/<you>/turducken && cd turducken
export SPRITES_TOKEN=...            # lets the kitchen create the family's Sprites
bash scripts/kitchen.sh             # installs, then checks every connector live

# 3. Dinner (dashboard on the Sprite's URL)
python3 -m turducken dinner tasks/primes --serve --port 8080 --repo <you>/turducken-playground
python3 -m turducken bench
```

Connectors are added once in the Fly.io dashboard (**Sprites → Connectors**) and authorised
for Sprites whose names start with `turducken`. Optional settings:

| Variable | Purpose |
|---|---|
| `TURDUCKEN_CLAUDE_MODEL` / `TURDUCKEN_OLLAMA_MODEL` / `TURDUCKEN_OLLAMA_SMALL` | Pick models |
| `TURDUCKEN_URL_PINECONE_INDEX` | Your Pinecone index host (for persistent memory) |
| `TURDUCKEN_BOX_FOLDER` | Box folder id for the album (default: root) |
| `TURDUCKEN_URL_<SERVICE>` | Override any connector's base URL |

### Offline rehearsal

```bash
python3 -m turducken dinner tasks/primes --backend local --offline --serve
```

This runs the *entire* system (real code, real tests, real benchmarks, real checkpoints
and rollbacks) on your machine, with directories standing in for Sprites and **scripted
cooks standing in for the LLMs**. It's useful for development and is always labelled
"offline rehearsal" on the dashboard. Its numbers are never presented as results.

### Tests

```bash
python3 -m pytest -q tests
```

## Project layout

```
turducken/
  search.py        Family Dinner Search: beam + Thompson sampling + memory priors
  cook.py          one relative, one universe: checkpoint → cook → test → maybe restore
  judge.py         tamper seal, hidden tests, benchmark, TypeSafe ruling, scoring
  connectors.py    Sprites gateway discovery + every sponsor client
  relatives.py     the family
  backends/        sprites.py (real) and local.py (rehearsal)
  server.py        dashboard + Server-Sent Events on :8080
dashboard/         the live family tree
tasks/             the benchmark suite (+ generator)
```

Built during Hacksgiving 2026 (Nov 23–29).
