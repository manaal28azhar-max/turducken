"""Loading a task (a repo + goal + tests + hidden tests + benchmark)."""

from __future__ import annotations

import io
import json
import tarfile
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Task:
    root: Path
    name: str
    title: str
    goal: str
    kind: str
    setup_cmd: str
    test_cmd: str
    hidden_test_cmd: str
    bench_cmd: str
    protected: list[str]
    speedup_target: float
    edit_files: list[str]
    research_query: str
    github_repo: str = ""      # owner/name to open the PR against (optional)
    github_base: str = "main"
    github_dir: str = ""       # folder inside the repo that holds this task's code
    entry: str = ""            # "module:function" (or class) the Mother-in-Law attacks
    mode: str = "call"         # call | class_ops
    oracle: bool = False       # is the ORIGINAL code correct (just slow)? then it is the truth
    fuzz: str = ""             # python source defining gen(rng, n) -> list of argument lists
    rehearsal: list[dict] = field(default_factory=list)

    @classmethod
    def load(cls, path: str | Path) -> "Task":
        root = Path(path).resolve()
        m = json.loads((root / "task.json").read_text())
        reh = [json.loads(p.read_text()) for p in sorted((root / "rehearsal").glob("*.json"))] \
            if (root / "rehearsal").exists() else []
        return cls(root=root, rehearsal=reh, **{k: m[k] for k in (
            "name", "title", "goal", "kind", "setup_cmd", "test_cmd", "hidden_test_cmd", "bench_cmd",
            "protected", "speedup_target", "edit_files", "research_query")},
            github_repo=m.get("github_repo", ""), github_base=m.get("github_base", "main"),
            github_dir=m.get("github_dir", ""), entry=m.get("entry", ""), mode=m.get("mode", "call"),
            oracle=bool(m.get("oracle", False)), fuzz=m.get("fuzz", ""))

    @property
    def repo_dir(self) -> Path:
        return self.root / "repo"

    @property
    def docs(self) -> str:
        p = self.root / "docs.md"
        return p.read_text() if p.exists() else ""

    def repo_files(self) -> dict[str, str]:
        out = {}
        for p in sorted(self.repo_dir.rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts and ".pytest_cache" not in p.parts:
                out[str(p.relative_to(self.repo_dir))] = p.read_text()
        return out

    def hidden_files(self) -> dict[str, str]:
        d = self.root / "hidden"
        return {f"_hidden/{p.name}": p.read_text() for p in sorted(d.glob("*.py"))} if d.exists() else {}

    def tarball(self) -> bytes:
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w") as tf:
            for rel, content in self.repo_files().items():
                data = content.encode()
                info = tarfile.TarInfo(rel)
                info.size = len(data)
                tf.addfile(info, io.BytesIO(data))
        return buf.getvalue()

    def is_protected(self, rel: str) -> bool:
        return any(rel == p or rel.startswith(p) for p in self.protected)

    def describe(self) -> str:
        return f"[{self.kind}] {self.title}. {self.goal}"
