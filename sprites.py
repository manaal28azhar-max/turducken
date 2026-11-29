"""Fly.io Sprites backend. Every universe is a real, hardware-isolated Sprite.

* `checkpoint()` snapshots the whole Sprite filesystem (~300 ms, copy-on-write).
* `restore()` rolls the entire machine back — deps, caches, everything the
  agent broke — not just the git tree.
"""

from __future__ import annotations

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
            so = (r.stdout or b"").decode(errors="replace")
            se = (r.stderr or b"").decode(errors="replace")
            # the login shell's .bashrc prints harmless warnings on stderr; drop them
            se = "\n".join(l for l in se.splitlines() if "line editing not enabled" not in l)
            return ExecResult(r.returncode, (so + se)[-20000:], time.time() - t, so)
        except Exception as e:  # network blips, timeouts
            return ExecResult(125, f"EXEC ERROR: {e}", time.time() - t)

    def write(self, relpath: str, content: str) -> None:
        if relpath.startswith("/") or ".." in relpath.split("/"):
            raise ValueError(f"path escapes repo: {relpath}")
        fs = self.sprite.filesystem("/")
        (fs / f"{REPO_DIR}/{relpath}").write_bytes(content.encode(), mkdir_parents=True)

    def read(self, relpath: str) -> str | None:
        r = self.sh(f"test -f '{relpath}' && cat '{relpath}'", timeout=30)
        return r.stdout if r.ok else None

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

        self.local = None          # overflow kitchen when the account's Sprite quota is full
        self.full = False
        self.max = int(os.environ.get("TURDUCKEN_MAX_SPRITES", "0") or 0)
        self.made = 0
        self._sweep()

    def _sweep(self) -> None:
        """Delete Sprites left behind by earlier dinners that crashed (never the kitchen)."""
        try:
            for sp in self.client.list_all_sprites():
                n = getattr(sp, "name", "") or ""
                if n.startswith("tdk-") and not n.startswith(self.prefix + "-"):
                    try:
                        self.client.delete_sprite(n)
                    except Exception:
                        pass
        except Exception:
            pass

    def _overflow(self, name: str) -> Universe:
        from .local import LocalBackend
        if self.local is None:
            self.local = LocalBackend()
        u = self.local.universe(name)
        u.kind = "kitchen"
        return u

    def universe(self, name: str) -> Universe:
        # The Mother-in-Law only runs a test harness; she sits in the kitchen Sprite
        # so every paid-for Sprite goes to a relative's universe.
        if name == "mil" or self.full or (self.max and self.made >= self.max):
            return self._overflow(name)
        try:
            u = SpriteUniverse(self.client, f"{self.prefix}-{name}", labels=["turducken"])
            u.kind = "sprite"
            self.made += 1
            return u
        except Exception as e:
            if "402" in str(e) or "trial" in str(e).lower() or "limit" in str(e).lower():
                self.full = True
                return self._overflow(name)
            raise

    def close(self) -> None:
        if self.local is not None:
            self.local.close()
        try:
            self.client.close()
        except Exception:
            pass
