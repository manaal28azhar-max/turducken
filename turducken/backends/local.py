"""Local backend: each universe is a directory; checkpoints are full snapshots.

Used for offline rehearsal and CI. Semantics mirror Sprites: a checkpoint
captures the entire universe (repo + installed deps + junk the agent created),
and restore rolls ALL of it back.
"""

from __future__ import annotations

import io
import os
import shutil
import subprocess
import tarfile
import tempfile
import time
from pathlib import Path

from .base import Backend, ExecResult, Universe


class LocalUniverse(Universe):
    def __init__(self, root: Path, name: str):
        self.name = name
        self.root = root / name
        self.home = self.root / "home"
        self.repo = self.root / "home" / "repo"
        self.snaps = root / "_snapshots" / name
        self.repo.mkdir(parents=True, exist_ok=True)
        self.snaps.mkdir(parents=True, exist_ok=True)
        self._n = 0
        self.url = None

    def sh(self, cmd: str, timeout: float = 120) -> ExecResult:
        t = time.time()
        env = {**os.environ, "HOME": str(self.home), "PYTHONDONTWRITEBYTECODE": "1"}
        try:
            p = subprocess.run(
                ["bash", "-c", cmd], cwd=self.repo, capture_output=True,
                text=True, timeout=timeout, env=env,
            )
            return ExecResult(p.returncode, (p.stdout + p.stderr)[-20000:], time.time() - t, p.stdout)
        except subprocess.TimeoutExpired:
            return ExecResult(124, "TIMEOUT", time.time() - t)

    def write(self, relpath: str, content: str) -> None:
        p = (self.repo / relpath).resolve()
        if not str(p).startswith(str(self.repo.resolve())):
            raise ValueError(f"path escapes repo: {relpath}")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)

    def read(self, relpath: str) -> str | None:
        p = self.repo / relpath
        return p.read_text() if p.is_file() else None

    def upload_tar(self, tar_bytes: bytes) -> None:
        shutil.rmtree(self.repo, ignore_errors=True)
        self.repo.mkdir(parents=True)
        with tarfile.open(fileobj=io.BytesIO(tar_bytes)) as tf:
            tf.extractall(self.repo, filter="data")

    def checkpoint(self, comment: str) -> str:
        cid = f"v{self._n}"
        self._n += 1
        dst = self.snaps / cid
        shutil.rmtree(dst, ignore_errors=True)
        shutil.copytree(self.home, dst, symlinks=True)
        (dst.parent / f"{cid}.comment").write_text(comment)
        return cid

    def restore(self, checkpoint_id: str) -> None:
        src = self.snaps / checkpoint_id
        if not src.exists():
            raise KeyError(checkpoint_id)
        shutil.rmtree(self.home, ignore_errors=True)
        shutil.copytree(src, self.home, symlinks=True)

    def destroy(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)
        shutil.rmtree(self.snaps, ignore_errors=True)


class LocalBackend(Backend):
    kind = "local"

    def __init__(self, root: Path | None = None):
        self.root = Path(root or tempfile.mkdtemp(prefix="turducken-"))

    def universe(self, name: str) -> Universe:
        return LocalUniverse(self.root, name)

    def close(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)
