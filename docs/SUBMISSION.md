# Turducken: submission kit

**Deadline:** before midnight PST, Sunday Nov 29 = **1:30 PM IST, Monday Nov 30**.
Aim to submit by **Monday 10:00 AM IST**.

All commands run in **Windows PowerShell** (`PS C:\Users\SSTS>`), where Ctrl+V works.

## 1. Update the code (5 min)
1. Upload everything inside the `turducken` folder of `turducken-upload.zip` to
   github.com/manaal28azhar-max/turducken (Add file → Upload files → Commit).
2. Upload `playground-tasks.zip` to **turducken-playground**: extract it and drag the
   **`editdist` and `wordfreq` folders** onto the Upload files page → Commit.
3. Pull and check:
   ```
   sprite exec -s turducken-kitchen -- bash -lc "cd ~/turducken && git pull; grep ^export ~/.bashrc > ~/.tdk_env; . ~/.tdk_env; (curl -s localhost:11434 >/dev/null || (nohup ollama serve > ~/ollama.log 2>&1 &)); sleep 4; python3 -m turducken doctor"
   ```

## 2. Live dinner #1: edit distance, the hidden-test trap (~10 min, runs by itself)
```
sprite exec -s turducken-kitchen -- bash -lc "grep ^export ~/.bashrc > ~/.tdk_env; . ~/.tdk_env; (curl -s localhost:11434 >/dev/null || (nohup ollama serve > ~/ollama.log 2>&1 &)); sleep 4; cd ~/turducken; python3 -m turducken dinner tasks/editdist --pool 5 --generations 3 --repo manaal28azhar-max/turducken-playground"
```

## 3. Live dinner #2: word frequency, the Mother-in-Law's showcase (~10 min)
The second dinner also loads the recipe cards and failure memories from the first.
```
sprite exec -s turducken-kitchen -- bash -lc "grep ^export ~/.bashrc > ~/.tdk_env; . ~/.tdk_env; (curl -s localhost:11434 >/dev/null || (nohup ollama serve > ~/ollama.log 2>&1 &)); sleep 4; cd ~/turducken; python3 -m turducken dinner tasks/wordfreq --pool 5 --generations 3 --repo manaal28azhar-max/turducken-playground"
```

## 4. Optional: benchmark, family vs one relative alone (~30 min, ~$1 of Claude credit)
```
sprite exec -s turducken-kitchen -- bash -lc "grep ^export ~/.bashrc > ~/.tdk_env; . ~/.tdk_env; (curl -s localhost:11434 >/dev/null || (nohup ollama serve > ~/ollama.log 2>&1 &)); sleep 4; cd ~/turducken; python3 -m turducken bench tasks/editdist tasks/wordfreq --pool 4 --generations 3"
```

## 5. Share the recordings so Claude can make the video (1 min)
```
sprite exec -s turducken-kitchen -- bash -lc "grep ^export ~/.bashrc > ~/.tdk_env; . ~/.tdk_env; cd ~/turducken; python3 -m turducken share --repo manaal28azhar-max/turducken editdist wordfreq"
```
Then tell Claude "done" and paste the PR links.

## Monday morning: post + form (15 min)

### Post (X, LinkedIn, Bluesky or Reddit), tagging @flydotio
> 🦃 Built Turducken for #Hacksgiving: an agent that cooks agents inside agents inside agents.
>
> A family of coding agents cooks in parallel, each in its own @flydotio Sprite. An adversary (the Mother-in-Law 🧐) attacks everyone's code, using the slow original as a correctness oracle, and every bug she finds is shared with the whole family. When the judge is unsure, the Sprite forks and tries both futures. The winner ships as a real pull request.
>
> [video] [github.com/manaal28azhar-max/turducken]

### Google Form
https://docs.google.com/forms/d/e/1FAIpQLSfZ_xearoDOSRXI3VjAbM4BJlObUdxSFO0SDwyZ8G6M2lapRQ/viewform
- **Code:** https://github.com/manaal28azhar-max/turducken
- **Demo:** the post's link (or the video on YouTube, Unlisted)
- **Description:**
> Turducken runs a family of coding agents as a tree search where every node is a whole Fly.io Sprite: an adversarial "Mother-in-Law" agent attacks every branch with fuzzing and AI-written edge cases, using the slow original code as a correctness oracle, and every bug she finds is shared across branches and remembered in Pinecone; when a System One decision model is unsure between two plans, the Sprite forks and tries both futures from a checkpoint; and each agent's strategy card is rewritten after every dinner, so the family learns, and the winning lineage ships itself as a GitHub pull request.

## Honesty notes (if a judge asks)
- Grandpa's decision model is `tev1:0.8b` served by Ollama over TypeSafe's System One API, not TypeSafe's hosted Jev (it needs paid credits). The code runs Jev unchanged if a TypeSafe key is added.
- Ollama runs **inside the kitchen Sprite**; Ollama Cloud needed credits.
- "Breaking inputs" counts inputs that broke at least one universe; several can come from the same root bug.
- Quote numbers only from live runs, never the offline rehearsal.
- Related work: tree search for coding agents (SWE-Search, DARS, CodeTree) and agent checkpointing (StateFork, DeltaBox) exist; Turducken's contribution is the combination of adversarial differential testing, cross-branch and cross-run bug sharing, fork-on-doubt, and learned strategy cards, on whole-machine branches.
