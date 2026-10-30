"""Which OS we're on, and the external tools each OS needs."""
import shutil
import sys

LINUX, MACOS, WINDOWS = "linux", "macos", "windows"

if sys.platform.startswith("linux"):
    OS = LINUX
elif sys.platform == "darwin":
    OS = MACOS
elif sys.platform in ("win32", "cygwin"):
    OS = WINDOWS
else:
    OS = sys.platform


def require_tool(name, hint=""):
    """Path to an external command, or exit with a readable message instead of FileNotFoundError."""
    path = shutil.which(name)
    if not path:
        raise SystemExit(f"'{name}' not found; fujisync needs it on {OS}. {hint}".strip())
    return path
