"""Fly.io Sprites backend. Every universe is a real, hardware-isolated Sprite.

* `checkpoint()` snapshots the whole Sprite filesystem (~300 ms, copy-on-write).
* `restore()` rolls the entire machine back — deps, caches, everything the
  agent broke — not just the git tree.
"""

from __future__ import annotations

import base64
import os
import re
import time

from .base import REPO_DIR, Backend, ExecResult, Universe

try:
    from sprites import SpritesClient  # pip install sprites-py
except ImportError:  # pragma: no cover
    SpritesClient = None


_CKPT_RE = re.compile(r"\b(v\d+)\b")


class SpriteUniverse(Universe):
    def __init__(self, client, name: str, labels: list[str]):
        self.name = name
        try:
            self.sprite = client.get_sprite(name)
        except Exception:
            self.sprite = client.create_sprite(name, labels=labels, wait_for_capacity=True)
        self.url = getattr(self.sprite, "url", None)
        self._wait_ready()
        self.sh(f"mkdir -p {REPO_DIR}", timeout=60)

    def _wait_ready(self, tries: int = 30) -> None:
        for i in range(tries):
            try:
                r = self.sprite.run("true", capture_output=True, timeout=30)
                if r.returncode == 0:
                    return
            except Exception:
                pass
            time.sleep(min(1 + i, 5))
        raise RuntimeError(f"sprite {self.name} never became ready")

    def sh(self, cmd: str, timeout: float = 120) -> ExecResult:
        t = time.time()
        full = f"mkdir -p {REPO_DIR} && cd {REPO_DIR} && {cmd}"
        try:
            r = self.sprite.run("bash", "-lc", full, capture_output=True, timeout=timeout)
            out = (r.stdout or b"").decode(errors="replace") + (r.stderr or b"").decode(errors="replace")
            return ExecResult(r.returncode, out[-20000:], time.time() - t)
        except Exception as e:  # network blips, timeouts
            return ExecResult(125, f"EXEC ERROR: {e}", time.time() - t)

    def write(self, relpath: str, content: str) -> None:
        if relpath.startswith("/") or ".." in relpath.split("/"):
            raise ValueError(f"path escapes repo: {relpath}")
        b64 = base64.b64encode(content.encode()).decode()
        # chunk to stay well under any command-length limits
        self.sh(f"mkdir -p \"$(dirname '{relpath}')\" && : > '{relpath}'", timeout=30)
        for i in range(0, len(b64), 60000):
            self.sh(f"printf %s '{b64[i:i+60000]}' >> '{relpath}.b64'", timeout=30)
        r = self.sh(f"base64 -d '{relpath}.b64' > '{relpath}' && rm -f '{relpath}.b64'", timeout=30)
        if not r.ok:
            raise RuntimeError(f"write failed: {r.out}")

    def read(self, relpath: str) -> str | None:
        r = self.sh(f"test -f '{relpath}' && cat '{relpath}'", timeout=30)
        return r.out if r.ok else None

    def upload_tar(self, tar_bytes: bytes) -> None:
        fs = self.sprite.filesystem("/")
        (fs / "/tmp/repo.tar").write_bytes(tar_bytes)
        r = self.sh(f"cd / && rm -rf {REPO_DIR} && mkdir -p {REPO_DIR} && tar -xf /tmp/repo.tar -C {REPO_DIR}", timeout=120)
        if not r.ok:
            raise RuntimeError(f"upload failed: {r.out}")

    def checkpoint(self, comment: str) -> str:
        before = {c.id for c in self.sprite.list_checkpoints()}
        cid = None
        for msg in self.sprite.create_checkpoint(comment):
            m = _CKPT_RE.search(msg.data or "")
            if m and msg.type in ("complete", "info"):
                cid = m.group(1)
        if not cid:
            after = [c for c in self.sprite.list_checkpoints() if c.id not in before]
            cid = after[-1].id if after else None
        if not cid:
            raise RuntimeError("checkpoint id not reported")
        return cid

    def restore(self, checkpoint_id: str) -> None:
        for msg in self.sprite.restore_checkpoint(checkpoint_id):
            if msg.type == "error":
                raise RuntimeError(msg.error or msg.data)
        self._wait_ready()  # restore restarts the environment

    def destroy(self) -> None:
        try:
            self.sprite.destroy()
        except Exception:
            pass


class SpritesBackend(Backend):
    kind = "sprites"

    def __init__(self, token: str | None = None, prefix: str = "turducken"):
        if SpritesClient is None:
            raise RuntimeError("pip install sprites-py")
        token = token or os.environ.get("SPRITES_TOKEN") or os.environ.get("SPRITE_TOKEN")
        if not token:
            raise RuntimeError("Set SPRITES_TOKEN (create one at sprites.dev/account)")
        self.client = SpritesClient(token=token)
        self.prefix = prefix

    def universe(self, name: str) -> Universe:
        return SpriteUniverse(self.client, f"{self.prefix}-{name}", labels=["turducken"])

    def close(self) -> None:
        try:
            self.client.close()
        except Exception:
            pass
