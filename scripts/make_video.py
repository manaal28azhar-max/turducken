"""Turn a recorded dinner into a narrated demo video.

    python3 scripts/make_video.py --events runs/editdist.jsonl --summary runs/editdist.summary.json \
        --pr https://github.com/you/turducken-playground/pull/2 --repo https://github.com/you/turducken \
        --out turducken-demo.mp4

Every number in the narration comes from the recording. Voice: Kokoro (open-source TTS).
Needs: playwright (chromium), ffmpeg, kokoro-onnx + model files (--tts-dir).
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE / "dashboard"))
from build import build  # noqa: E402

W, H, FPS, CAP_FPS = 1920, 1080, 30, 15
NAMES = {"grandma": "Grandma", "uncle": "the Weird Uncle", "cousin": "the Cousin Who Googles",
         "aunt": "the Overachiever Aunt", "toddler": "the Toddler"}
ENC = ["-c:v", "libx264", "-crf", "18", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-r", str(FPS)]


def fx(x: float) -> str:
    return f"{round(x):,}" if x >= 100 else f"{x:.1f}"


def sh(cmd: list[str]) -> None:
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr[-1500:])


# ------------------------------------------------------------------ the story
def story(events: list[dict], summary: dict, bench: dict | None) -> tuple[list[dict], dict]:
    c = summary["counters"]
    win = summary.get("winner") or {}
    t_end = events[-1]["t"]
    first = lambda kind: next((e for e in events if e["kind"] == kind), None)
    roll, cheat, winner_ev = first("rollback"), first("cheater"), first("winner")
    gen1 = next((e for e in events if e["kind"] == "generation" and e["gen"] == 1), None)
    tw = winner_ev["t"] if winner_ev else t_end
    facts = {"universes": c["evaluations"], "sprites": c.get("sprites", c["universes"]), "checkpoints": c["checkpoints"],
             "rollbacks": c["rollbacks"], "cheaters": c["cheaters"], "winner": NAMES.get(win.get("relative"), "a relative"),
             "speedup": win.get("speedup"), "hidden": win.get("hidden"), "title": summary["title"]}

    beats = [  # (dinner time it belongs to, narration)
        (0.0, "Every relative at this Thanksgiving dinner is an AI coding agent with its own strategy, "
              "and every one of them cooks in its own Fly dot io Sprite: a whole computer."),
    ]
    hl = []
    if roll:
        hl.append((roll["t"], "When an agent wrecks its machine, the Sprite restores the entire computer "
                              "from a checkpoint, and the agent tries again."))
    if cheat:
        hl.append((cheat["t"], "Grandpa judges every dish: hidden tests, sealed test files, and a decision model "
                               "speaking TypeSafe's System One API. Cheaters are disqualified."))
    hl.sort()
    beats += hl
    if gen1:
        beats.append((gen1["t"], "The best universes split again. A bandit, backed by Pinecone memory, "
                                 "decides which relative cooks next."))
    speed = f"{fx(facts['speedup'])} times faster" if facts["speedup"] else "a working fix"
    hid = facts["hidden"]
    beats.append((tw, f"{facts['universes']} universes later, {facts['winner']} wins: {speed}, "
                      f"with {hid[0]} of {hid[1]} hidden tests passing." if hid else f"{facts['winner']} wins."))
    return beats, {**facts, "t_end": t_end, "t_win": tw}


# --------------------------------------------------------------------- voice
def voice(lines: list[str], tts_dir: Path, voice_name: str, tmp: Path) -> list[tuple[Path, float]]:
    from kokoro_onnx import Kokoro
    k = Kokoro(str(tts_dir / "kokoro-v1.0.onnx"), str(tts_dir / "voices-v1.0.bin"))
    out = []
    for i, line in enumerate(lines):
        samples, sr = k.create(line, voice=voice_name, speed=1.07, lang="en-us")
        p = tmp / f"vo{i:02d}.wav"
        sf.write(p, samples, sr)
        out.append((p, len(samples) / sr))
    return out


# ------------------------------------------------------------------- scenes
def card_html(inner: str) -> str:
    fonts = build().split('<style id="fonts">')[1].split("</style>")[0]
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>{fonts}
    body{{margin:0;width:{W}px;height:{H}px;display:grid;place-items:center;color:#FBF1E4;font-family:'Bricolage Grotesque',sans-serif;
      background:radial-gradient(900px 600px at 15% -10%, rgba(245,184,65,.25), transparent 60%),
      radial-gradient(800px 600px at 95% 110%, rgba(255,79,115,.18), transparent 60%),
      radial-gradient(1400px 900px at 50% 40%, #2C0F1B 0%, #190910 75%);}}
    h1{{font:400 150px/1 Caprasimo;margin:0;background:linear-gradient(180deg,#FFD98A,#F5B841 55%,#C9861A);
      -webkit-background-clip:text;background-clip:text;color:transparent;filter:drop-shadow(0 4px 30px rgba(245,184,65,.35))}}
    h2{{font:400 64px/1.1 Caprasimo;margin:0 0 24px}} p{{font-size:38px;line-height:1.4;color:#E6D3C8;margin:18px 0 0}}
    .c{{text-align:center;max-width:1500px}} .mono{{font:500 30px 'JetBrains Mono';color:#FFD98A}}
    table{{margin:34px auto 0;border-collapse:collapse;font-size:34px}} td,th{{padding:12px 34px;border-bottom:1px solid rgba(255,236,214,.15)}}
    th{{color:#C7AFA3;font-weight:600}} .g{{color:#FFD98A;font-weight:800}}
    .pill{{display:inline-block;margin:10px 8px;padding:10px 22px;border-radius:999px;background:rgba(255,236,214,.07);
      box-shadow:inset 0 0 0 1px rgba(255,236,214,.15);font-size:28px}}</style></head><body><div class="c">{inner}</div></body></html>"""


def still(page, html: str, path: Path) -> None:
    page.set_content(html)
    page.wait_for_timeout(300)
    page.screenshot(path=str(path), type="jpeg", quality=92)


def encode_still(img: Path, dur: float, out: Path, fade_in=True, fade_out=True) -> None:
    vf = f"format=yuv420p,loop=-1:1,trim=duration={dur:.3f}"
    if fade_in:
        vf += ",fade=t=in:st=0:d=0.5"
    if fade_out:
        vf += f",fade=t=out:st={max(dur - 0.5, 0):.3f}:d=0.5"
    tmp = out.with_suffix(".part.mp4")
    sh(["ffmpeg", "-y", "-framerate", str(FPS), "-i", str(img), "-vf", vf, *ENC, str(tmp)])
    tmp.rename(out)


def encode_frames(pattern: str, out: Path, dur: float) -> None:
    tmp = out.with_suffix(".part.mp4")
    sh(["ffmpeg", "-y", "-framerate", str(CAP_FPS), "-i", pattern,
        "-vf", f"fps={FPS},format=yuv420p,trim=duration={dur:.3f}", *ENC, str(tmp)])
    tmp.rename(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--events", required=True); ap.add_argument("--summary", required=True)
    ap.add_argument("--bench"); ap.add_argument("--pr", default=""); ap.add_argument("--repo", default="")
    ap.add_argument("--out", default="turducken-demo.mp4")
    ap.add_argument("--tts-dir", default=os.environ.get("TURDUCKEN_TTS", "/home/claude/tts"))
    ap.add_argument("--voice", default="af_heart")
    a = ap.parse_args()

    events = [json.loads(l) for l in Path(a.events).read_text().splitlines() if l.strip()]
    summary = json.loads(Path(a.summary).read_text())
    bench = json.loads(Path(a.bench).read_text()) if a.bench and Path(a.bench).exists() else None
    if bench and any(r.get("offline_llm") for r in bench.get("results", [])):
        print("note: benchmark is from an offline rehearsal, leaving it out of the video")
        bench = None
    beats, f = story(events, summary, bench)
    rehearsal = summary.get("offline_llm") or summary.get("backend") != "sprites"

    intro = ["Coding agents usually try one plan. If it's the wrong plan, you're stuck.",
             "Turducken tries all of them at once. It's an agent that cooks agents, inside agents, inside agents."]
    pr_line = ["And the winning lineage ships itself as a real pull request, with the proof attached."]
    bench_line = []
    if bench:
        res = [r for r in bench["results"]]
        fam = sum(r["score"] for r in res if r["mode"] == "turducken"); solo = sum(r["score"] for r in res if r["mode"] == "solo")
        n = len({r["task"] for r in res})
        bench_line = [f"Across {n} tasks with the same budget, the family scored {fam / n:.2f} on average; "
                      f"a single agent alone scored {solo / n:.2f}."]
    live = {k for k, m in summary.get("routes", {}).items() if m != "offline"}
    LABEL = {"anthropic": "Claude", "ollama": "Ollama", "typesafe": "TypeSafe System One API",
             "pinecone": "Pinecone", "apify": "Apify", "box": "Box", "github": "GitHub"}
    sponsors = ["Fly.io Sprites"] + [LABEL[k] for k in LABEL if k in live]
    spoken = [x.replace("Fly.io", "Fly dot io").replace("TypeSafe System One API", "TypeSafe's System One API")
              for x in sponsors]
    outro = [f"Turducken. Built on {', '.join(spoken[:-1])} and {spoken[-1]}." if len(spoken) > 1
             else "Turducken. Built on Fly dot io Sprites."]
    lines = intro + [b[1] for b in beats] + pr_line + bench_line + outro

    tmp = Path(tempfile.mkdtemp(prefix="tdk-video-"))
    vo = voice(lines, Path(a.tts_dir), a.voice, tmp)
    pad = 0.45
    durs = [d + pad for _, d in vo]

    from playwright.sync_api import sync_playwright
    scenes: list[Path] = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": W, "height": H})

        # 1) title
        img = tmp / "title.jpg"
        still(page, card_html("<h1>Turducken</h1><p>An agent that cooks agents, inside agents, inside agents.</p>"
                              "<p class='mono'>Hacksgiving 2026 · Fly.io Sprites</p>"), img)
        s = tmp / "s00.mp4"; encode_still(img, durs[0] + durs[1], s); scenes.append(s)

        # 2) the dinner, filmed frame by frame
        dash = tmp / "dash.html"
        dash.write_text(build(a.events, None, filming=True))
        page.goto(dash.as_uri())
        page.wait_for_timeout(800)
        k0 = len(intro)
        starts = [bt for bt, _ in beats] + [f["t_end"] + 1.5]
        frame = 0
        fdir = tmp / "frames"; fdir.mkdir()
        for i in range(len(beats)):
            d = durs[k0 + i]
            t0, t1 = starts[i], max(starts[i + 1], starts[i] + 0.1)
            if i == len(beats) - 1:
                t1 = f["t_end"] + 0.5
            page.evaluate("t => window.__caption(t)", lines[k0 + i].replace("Fly dot io", "Fly.io"))
            n = int(d * CAP_FPS)
            for j in range(n):
                t = t0 + (t1 - t0) * (j / max(n - 1, 1))
                page.evaluate("t => window.__seek(t)", t)
                page.screenshot(path=str(fdir / f"f{frame:05d}.jpg"), type="jpeg", quality=92)
                frame += 1
        page.evaluate("() => window.__caption('')")
        total = sum(durs[k0:k0 + len(beats)])
        s = tmp / "s01.mp4"; encode_frames(str(fdir / "f%05d.jpg"), s, total); scenes.append(s)

        # 3) the pull request
        w = summary.get("winner") or {}
        root = summary["root"]
        rows = (f"<tr><th></th><th>Before</th><th>After</th></tr>"
                f"<tr><td>Visible tests</td><td>{root['visible'][0]}/{root['visible'][1]}</td><td class='g'>{w['visible'][0]}/{w['visible'][1]}</td></tr>"
                f"<tr><td>Hidden tests</td><td>{root['hidden'][0]}/{root['hidden'][1]}</td><td class='g'>{w['hidden'][0]}/{w['hidden'][1]}</td></tr>"
                f"<tr><td>Speed</td><td>1×</td><td class='g'>{fx(w['speedup'])}×</td></tr>") if w else ""
        img = tmp / "pr.jpg"
        still(page, card_html(f"<h2>🐙 Pull request opened</h2><p class='mono'>{a.pr.replace('https://', '')}</p>"
                              f"<table>{rows}</table>"), img)
        i_pr = k0 + len(beats)
        s = tmp / "s02.mp4"; encode_still(img, durs[i_pr], s); scenes.append(s)

        # 4) benchmark (live runs only)
        nxt = i_pr + 1
        if bench_line:
            dash.write_text(build(a.events, a.bench, filming=True))
            page.goto(dash.as_uri()); page.wait_for_timeout(600)
            page.evaluate("() => { window.__seek(1e9); window.__tab(true); }")
            page.evaluate("t => window.__caption(t)", bench_line[0].replace("Fly dot io", "Fly.io"))
            img = tmp / "bench.jpg"; page.wait_for_timeout(400)
            page.screenshot(path=str(img), type="jpeg", quality=92)
            s = tmp / "s03.mp4"; encode_still(img, durs[nxt], s); scenes.append(s)
            nxt += 1

        # 5) outro
        pills = "".join(f"<span class='pill'>{x}</span>" for x in sponsors)
        img = tmp / "end.jpg"
        still(page, card_html(f"<h1 style='font-size:120px'>Turducken</h1><p>{pills}</p>"
                              f"<p class='mono'>{a.repo.replace('https://', '')}</p>"
                              + ("<p style='font-size:24px;color:#F5B841'>Shown: an offline rehearsal</p>" if rehearsal else "")), img)
        s = tmp / "s04.mp4"; encode_still(img, durs[nxt], s, fade_out=True); scenes.append(s)
        b.close()

    # narration track laid out to match the scenes
    sr = sf.info(str(vo[0][0])).samplerate
    track = []
    for (wav, d), dd in zip(vo, durs):
        x, _ = sf.read(str(wav))
        track.append(np.concatenate([x, np.zeros(int((dd - d) * sr))]))
    audio = tmp / "voice.wav"; sf.write(audio, np.concatenate(track), sr)

    lst = tmp / "list.txt"
    lst.write_text("".join(f"file '{s}'\n" for s in scenes))
    silent = tmp / "silent.mp4"
    sh(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(silent)])
    out_tmp = Path(a.out).with_suffix(".part.mp4")
    sh(["ffmpeg", "-y", "-i", str(silent), "-i", str(audio), "-map", "0:v", "-map", "1:a",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", str(out_tmp)])
    out_tmp.rename(a.out)
    print(f"wrote {a.out} ({sum(durs):.1f}s)")
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
