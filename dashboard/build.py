"""Builds dashboard/index.html from template.html with the fonts embedded,
so the page looks right even offline or behind a firewall.

    python3 dashboard/build.py                       # live dashboard
    python3 dashboard/build.py --replay runs/primes.jsonl --bench runs/bench.json -o demo.html
"""

import argparse
import base64
import json
from pathlib import Path

HERE = Path(__file__).parent
FACES = [("Caprasimo", 400, "caprasimo-latin-400-normal.woff2"),
         ("Bricolage Grotesque", 400, "bricolage-grotesque-latin-400-normal.woff2"),
         ("Bricolage Grotesque", 600, "bricolage-grotesque-latin-600-normal.woff2"),
         ("Bricolage Grotesque", 800, "bricolage-grotesque-latin-800-normal.woff2"),
         ("JetBrains Mono", 500, "jetbrains-mono-latin-500-normal.woff2")]


THEME = "aurora"


def build(replay: str | None = None, bench: str | None = None, filming: bool = False, theme: str | None = None) -> str:
    css = "".join(
        f"@font-face{{font-family:'{fam}';font-weight:{w};font-style:normal;font-display:swap;"
        f"src:url(data:font/woff2;base64,{base64.b64encode((HERE / 'fonts' / f).read_bytes()).decode()}) format('woff2')}}"
        for fam, w, f in FACES)
    html = (HERE / "template.html").read_text().replace("/*FONTS*/", css).replace("__THEME__", theme or THEME)
    if replay:
        evs = [json.loads(l) for l in Path(replay).read_text().splitlines() if l.strip()]
        b = json.loads(Path(bench).read_text()) if bench and Path(bench).exists() else None
        inject = (f"<script>window.TURDUCKEN_EVENTS={json.dumps(evs, default=str)};"
                  f"window.TURDUCKEN_BENCH={json.dumps(b)};"
                  f"window.TURDUCKEN_FILMING={'true' if filming else 'false'};</script>")
        html = html.replace("<script>\n(() => {", inject + "\n<script>\n(() => {", 1)
    return html


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--replay"); a.add_argument("--bench"); a.add_argument("-o", default=str(HERE / "index.html"))
    x = a.parse_args()
    Path(x.o).write_text(build(x.replay, x.bench))
    print("wrote", x.o)
