"""A Universe is one whole computer that one relative cooks in.

On Fly.io it is a Sprite. Locally (tests / offline rehearsals) it is a directory
with filesystem snapshots standing in for Sprite checkpoints.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


REPO_DIR = "/work/repo"  # where the repo lives inside every universe


@dataclass
class ExecResult:
    code: int
    out: str              # stdout + stderr (for humans and test parsing)
    seconds: float
    stdout: str = ""      # stdout only (for file contents, diffs, file lists)

    @property
    def ok(self) -> bool:
        return self.code == 0


class Universe(ABC):
    name: str
    url: str | None = None

    @abstractmethod
    def sh(self, cmd: str, timeout: float = 120) -> ExecResult:
        """Run a shell command with cwd = the repo."""

    @abstractmethod
    def write(self, relpath: str, content: str) -> None: ...

    @abstractmethod
    def read(self, relpath: str) -> str | None: ...

    @abstractmethod
    def upload_tar(self, tar_bytes: bytes) -> None:
        """Replace the repo with the contents of a tar archive."""

    @abstractmethod
    def checkpoint(self, comment: str) -> str:
        """Snapshot the WHOLE machine state. Returns checkpoint id."""

    @abstractmethod
    def restore(self, checkpoint_id: str) -> None:
        """Roll the whole machine back to a checkpoint."""

    @abstractmethod
    def destroy(self) -> None: ...


class Backend(ABC):
    kind: str

    @abstractmethod
    def universe(self, name: str) -> Universe: ...

    def close(self) -> None:
        pass
