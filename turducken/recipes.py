"""📜 Recipe cards: every relative's strategy evolves across dinners.

After each dinner, each relative's card is rewritten from what actually happened to
them: what won, what got them disqualified, which of the Mother-in-Law's inputs broke
them. Cards are stored with the dinner's record in Pinecone and retrieved by task
similarity at the next dinner, where they are added to that relative's prompt.

The family's strategies are therefore *learned*, not hand-written, and you can watch
a card go from v1 to v2 to v3.
"""

from __future__ import annotations

import json
import re

from .relatives import FAMILY

UPDATE_PROMPT = """You are writing short "recipe cards" for AI coding agents at a family dinner. Each
relative has a fixed personality, plus a card of LEARNED rules that is updated after every dinner.

Task they just cooked: {task}

What happened to each relative this dinner:
{evidence}

Current cards:
{cards}

Rewrite each relative's card: at most 2 short imperative sentences (under 35 words total),
keeping lessons that still matter and adding the new ones. Be concrete (name the input or
technique). Reply with ONLY a JSON object mapping relative key to card text, keys: {keys}."""


class RecipeBook:
    def __init__(self, kitchen):
        self.k = kitchen
        self.cards: dict[str, dict] = {}

    def load(self, memory_hits: list[dict]) -> dict[str, dict]:
        for h in memory_hits:
            r = h.get("recipes")
            if isinstance(r, dict) and r:
                self.cards = {k: v for k, v in r.items() if k in FAMILY and isinstance(v, dict)}
                break
        return self.cards

    def card_text(self, key: str) -> str:
        c = self.cards.get(key)
        return f"YOUR RECIPE CARD (learned at past dinners, v{c['version']}): {c['text']}" if c else ""

    def _evidence(self, nodes: dict, mil) -> dict[str, str]:
        ev: dict[str, list[str]] = {k: [] for k in FAMILY}
        for n in nodes.values():
            if n.relative not in ev or not n.verdict:
                continue
            v = n.verdict
            if v.cheater:
                ev[n.relative].append(f"DISQUALIFIED ({v.cheat_how})")
            elif n.broken:
                ev[n.relative].append(f"tried '{n.note[:60]}' but the Mother-in-Law broke it "
                                      f"({v.adversary[0]} inputs)")
            elif n.status == "winner":
                ev[n.relative].append(f"WON with '{n.note[:60]}' ({v.speedup}x)")
            elif v.vis_rate == 1 and v.hid_rate < 1:
                ev[n.relative].append(f"'{n.note[:50]}' passed visible tests but failed hidden ones")
            elif v.score:
                ev[n.relative].append(f"'{n.note[:50]}' scored {v.score:.2f}")
        letters = mil.letters(4) if mil else ""
        out = {k: "; ".join(v[:4]) or "did not cook" for k, v in ev.items()}
        if letters:
            out["_letters"] = letters
        return out

    def update(self, task, nodes: dict, mil, offline: bool) -> dict[str, dict]:
        ev = self._evidence(nodes, mil)
        new: dict[str, str] = {}
        if not offline:
            llm = self.k.llm
            prov = next((p for p in ("anthropic", "ollama", "openrouter") if llm.available(p)), None)
            if prov:
                from .relatives import CLAUDE, OLLAMA_BIG
                prompt = UPDATE_PROMPT.format(
                    task=task.describe()[:600],
                    evidence="\n".join(f"- {k}: {v}" for k, v in ev.items() if k != "_letters")
                    + (f"\n\n{ev['_letters']}" if "_letters" in ev else ""),
                    cards="\n".join(f"- {k}: {self.cards.get(k, {}).get('text', '(empty)')}" for k in FAMILY),
                    keys=", ".join(FAMILY))
                try:
                    text = llm.chat(prov, CLAUDE if prov == "anthropic" else OLLAMA_BIG,
                                    "You maintain concise strategy notes. Output JSON only.", prompt, max_tokens=900)
                    m = re.search(r"\{.*\}", text, re.S)
                    new = {k: str(v)[:240] for k, v in json.loads(m.group(0)).items() if k in FAMILY} if m else {}
                except Exception:
                    new = {}
        if not new:  # offline: a transparent rule-based rewrite
            for k, e in ev.items():
                if k == "_letters" or e == "did not cook":
                    continue
                rules = []
                if "DISQUALIFIED" in e:
                    rules.append("Never touch the tests or special-case inputs; Grandpa always notices.")
                if "broke it" in e and mil and mil.tests:
                    t = next((t for t in mil.tests.values() if t.broke), None)
                    if t:
                        from .adversary import short
                        rules.append(f"Before finishing, check odd inputs like {short(t.args, task.mode)[:50]}.")
                if "passed visible tests but failed hidden" in e:
                    rules.append("Visible tests are not enough: test edge cases and large inputs yourself.")
                if "WON" in e:
                    rules.append("Keep doing what won: " + e.split("WON with ")[1].split("'")[1][:60].rstrip(".") + ".")
                if rules:
                    new[k] = " ".join(rules[:2])
        out = {}
        for k, text in new.items():
            old = self.cards.get(k)
            changed = not old or old.get("text") != text
            out[k] = {"text": text, "version": (old["version"] + (1 if changed else 0)) if old else 1,
                      "changed": changed, "before": old.get("text") if old else None}
        for k, old in self.cards.items():  # keep cards that weren't rewritten
            out.setdefault(k, {**old, "changed": False})
        self.cards = {k: {"text": v["text"], "version": v["version"]} for k, v in out.items()}
        return out
