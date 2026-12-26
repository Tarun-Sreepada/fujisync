"""Console output shared by the CLI and web jobs (the web job captures stdout)."""
import sys
import time

VERBOSE = False


def say(*parts):
    print(*parts, flush=True)


def progress(text):
    """Single updating status line ('\\r'); the web log replaces its last line with it."""
    sys.stdout.write(f"\r{text}   ")
    sys.stdout.flush()


def end_progress():
    sys.stdout.write("\n")
    sys.stdout.flush()


def debug(*parts):
    if VERBOSE:
        print(time.strftime("%H:%M:%S") + f".{time.time() % 1 * 10:.0f}"[:2], "[debug]", *parts, file=sys.stderr, flush=True)


def human_size(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f}{unit}" if unit == "B" else f"{n:.1f}{unit}"
        n /= 1024
    return f"{n:.1f}TB"
