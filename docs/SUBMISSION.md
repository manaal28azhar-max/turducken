# Turducken — submission kit

**Deadline:** before midnight PST, Sunday Nov 29 = **1:30 PM IST, Monday Nov 30**.
Aim to submit by **Monday 10:00 AM IST** so you have buffer.

## Timeline (IST)

| When | What |
|---|---|
| Sat night | Accounts + connectors (checklist below). Push repo to GitHub. |
| Sun morning | Kitchen Sprite up, `turducken doctor` all green. One live dinner on `primes`. |
| Sun afternoon | `turducken bench` live. Fix anything odd. Screenshot the benchmark tab. |
| Sun evening | Record the demo video (script below). |
| Sun night | Post on X/LinkedIn tagging @flydotio. |
| Mon morning | Fill the Google Form. Done by 10:00 AM IST. |

## Setup checklist

1. Fly.io account: https://fly.io/app/sign-up?s=hacksgiving
2. Sprites token: sprites.dev/account (or `sprite org auth`)
3. Keys from: Anthropic (or OpenRouter), Ollama Cloud, TypeSafe AI, Pinecone, Apify, Box, GitHub
4. Fly dashboard → **Sprites → Connectors → Add connector** for each one. Access policy: Sprite names starting with `turducken`.
5. Pinecone: create a serverless index, **dimension 1024, cosine** (for `multilingual-e5-large`). Set `TURDUCKEN_URL_PINECONE_INDEX` to its host.
6. GitHub: create a public repo `turducken` (the code) and `turducken-playground` (copy `tasks/primes/repo` into it: the PR lands there).
7. Never paste a key into chat or commit one.

## Demo video (75 seconds, screen recording + voiceover)

| Time | Show | Say |
|---|---|---|
| 0–8s | Dashboard, empty table | "Coding agents try one plan. If it's wrong, you're stuck. Turducken tries *all* of them, each in its own computer." |
| 8–25s | First course: plates appear, steam rings spinning | "Every relative is an agent in its own Fly.io Sprite. Grandma's careful, the Weird Uncle rewrites everything, the Cousin googles first with Apify." |
| 25–38s | A rollback line in Table talk; a plate flashes | "The Toddler installed a package that broke the test runner, outside the repo. Sprites restore the *entire machine* in under a second." |
| 38–50s | A red "disqualified" plate; open the inspector | "This one 'passed' by hard-coding answers. Hidden tests and TypeSafe's Jev caught it. Disqualified." |
| 50–62s | Gold lineage lights up; open the PR on GitHub | "The best universes split again, a bandit backed by Pinecone memory picks who cooks next, and the winner becomes a real pull request: [live speedup] faster." |
| 62–75s | Benchmark tab | "Same budget, whole family vs one agent alone: [live result]. Turducken: agents inside agents inside agents." |

Fill in the bracketed numbers **only from your live run**.

## Google Form

**Code:** `https://github.com/<you>/turducken`
**Demo:** your video link (YouTube unlisted or the X/LinkedIn post)
**Description:**
> Turducken is a coding agent that runs a tree search where every node is a whole Fly.io Sprite: a Thanksgiving family of differently-prompted agents (Claude, Ollama, Apify-powered research) cook in parallel; Sprite checkpoints give whole-machine rollback and cheap forking, TypeSafe's Jev and hidden tests catch reward hacking, Pinecone remembers who wins what, and the winning lineage ships as a GitHub PR with its report filed in Box.

## Social post

> 🦃 Built Turducken for #Hacksgiving: an agent that cooks agents inside agents inside agents.
>
> Every "relative" is a coding agent in its own @flydotio Sprite. They cook in parallel, broken machines get restored in under a second, cheaters get caught by hidden tests + TypeSafe's Jev, and the winning lineage becomes a PR.
>
> [video] [repo]
