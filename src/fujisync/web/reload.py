"""Detect source changes after startup (Python won't pick them up until a restart)."""
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent.parent
_WATCHED = [p for p in PACKAGE.rglob("*") if p.suffix in (".py", ".html", ".css", ".js")]
_STARTED = {p: p.stat().st_mtime for p in _WATCHED}


def code_changed():
    return any(not p.exists() or p.stat().st_mtime != m for p, m in _STARTED.items())
