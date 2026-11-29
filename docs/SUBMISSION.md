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

### Post (X, LinkedIn, Bluesky or Reddit), tagging @flydotio, with the video attached
> 🦃 Built Turducken for #Hacksgiving: an agent that cooks agents inside agents inside agents.
>
> A family of AI coding agents runs a tree search where every node is a whole @flydotio Sprite. Broken machines get restored from checkpoints, a judge forks the machine when it's unsure, and the Mother-in-Law 🧐 attacks every survivor using the slow original code as a correctness oracle.
>
> Live tonight: 24,696× and 309× speed-ups, all hidden tests passing, 437 adversarial inputs survived, and two real pull requests opened by the winners.
>
> github.com/manaal28azhar-max/turducken

### Google Form
https://docs.google.com/forms/d/e/1FAIpQLSfZ_xearoDOSRXI3VjAbM4BJlObUdxSFO0SDwyZ8G6M2lapRQ/viewform
- **Code:** https://github.com/manaal28azhar-max/turducken
- **Demo:** the link to your post (or the video on YouTube as Unlisted)
- **Description:**
> Turducken runs a family of coding agents as a tree search where every node is a whole Fly.io Sprite, with whole-machine rollback, fork-on-doubt from checkpoints, Thompson-sampling compute allocation seeded by Pinecone memory, and an adversarial "Mother-in-Law" that differential-tests every branch against the original code; in live runs it made two real repos 24,696× and 309× faster with every hidden test passing, and the winners opened their own GitHub pull requests.

## Honesty notes (if a judge asks)
- Grandpa's decision model is `tev1:0.8b` served by Ollama over TypeSafe's System One API, not TypeSafe's hosted Jev (it needs paid credits). The code runs Jev unchanged if a TypeSafe key is added.
- Ollama runs **inside the kitchen Sprite**; Ollama Cloud needed credits.
- "Breaking inputs" counts inputs that broke at least one universe; several can come from the same root bug.
- Quote numbers only from live runs, never the offline rehearsal. In the video, the rollback, cheater and Mother-in-Law-catch clips are from the offline rehearsal and are labelled on screen; every number is from the live runs.
- Fly's free trial allows 3 Sprites at once, so dinner one ran 2 universes on their own Sprites and the rest inside the kitchen Sprite (dinner two got 5). The dashboard counts only real Sprites.
- Related work: tree search for coding agents (SWE-Search, DARS, CodeTree) and agent checkpointing (StateFork, DeltaBox) exist; Turducken's contribution is the combination of adversarial differential testing, cross-branch and cross-run bug sharing, fork-on-doubt, and learned strategy cards, on whole-machine branches.
