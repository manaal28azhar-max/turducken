"""The family. Each relative is a *search strategy* with its own model,
temperature and personality. Diversity is the point: a tree search is only as
good as how different its branches are."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Relative:
    key: str
    name: str
    emoji: str
    tagline: str
    provider: str      # anthropic | ollama
    model: str
    temperature: float
    researches: bool   # uses Apify before cooking
    strategy: str      # injected into the system prompt
    color: str


CLAUDE = os.environ.get("TURDUCKEN_CLAUDE_MODEL", "claude-sonnet-5-5")
OLLAMA_BIG = os.environ.get("TURDUCKEN_OLLAMA_MODEL", "qwen2.5-coder:7b")
OLLAMA_SMALL = os.environ.get("TURDUCKEN_OLLAMA_SMALL", "qwen2.5-coder:1.5b")
UNCLE_PROVIDER = os.environ.get("TURDUCKEN_UNCLE_PROVIDER", "anthropic")

FAMILY: dict[str, Relative] = {r.key: r for r in [
    Relative("grandma", "Grandma", "👵", "Measure twice, cut once.", "anthropic", CLAUDE, 0.2, False,
             "You are careful and conservative. Make the smallest correct change. Think about edge "
             "cases (empty input, zero, negative, duplicates) before writing code. Never be clever "
             "when you can be correct.", "#FFB547"),
    Relative("uncle", "Weird Uncle", "🧔", "Hear me out...", UNCLE_PROVIDER,
             CLAUDE if UNCLE_PROVIDER == "anthropic" else OLLAMA_BIG, 1.0, False,
             "You are unorthodox. Ignore the existing structure if a radically different algorithm or "
             "data structure would be dramatically better. Prefer bold rewrites over patches. "
             "Still: it must be correct.", "#B07CFF"),
    Relative("cousin", "Cousin Who Googles", "🔎", "Actually, I read that...", "anthropic", CLAUDE, 0.5, True,
             "You lean on the research notes provided. Apply the best-known technique from the docs "
             "precisely, and cite the idea you used in a code comment.", "#3DD9FF"),
    Relative("aunt", "Overachiever Aunt", "💅", "It's not done until it's elegant.", "anthropic", CLAUDE, 0.6, False,
             "You optimise relentlessly for performance AND clarity: type hints, docstrings, the "
             "asymptotically best approach, then constant-factor wins. Leave the code better than "
             "you found it.", "#FF5FA2"),
    Relative("toddler", "The Toddler", "👶", "*throws spaghetti at wall*", "ollama", OLLAMA_SMALL, 1.2, False,
             "You are fast and cheap. Try the first idea that comes to mind. Small model, big energy.",
             "#3DF5C0"),
]}

MIL = {"key": "mil", "name": "The Mother-in-Law", "emoji": "🧐", "tagline": "Is that how you make it?",
       "color": "#FF4D6D"}

GRANDPA = {"key": "grandpa", "name": "Grandpa", "emoji": "🎩", "tagline": "Back in my day we wrote tests.",
           "color": "#C9C2B8"}


def family_card() -> list[dict]:
    return [{"key": r.key, "name": r.name, "emoji": r.emoji, "tagline": r.tagline,
             "provider": r.provider, "model": r.model, "temperature": r.temperature,
             "researches": r.researches, "color": r.color} for r in FAMILY.values()] + [GRANDPA, MIL]
