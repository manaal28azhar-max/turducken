from .base import Backend, ExecResult, Universe
from .local import LocalBackend


def make_backend(kind: str, **kw) -> Backend:
    if kind == "local":
        return LocalBackend(kw.get("root"))
    if kind == "sprites":
        from .sprites import SpritesBackend
        return SpritesBackend(prefix=kw.get("prefix", "turducken"))
    raise ValueError(kind)


__all__ = ["Backend", "ExecResult", "Universe", "LocalBackend", "make_backend"]
