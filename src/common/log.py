import sys


def report_error(task, exc):
    """Keep credentials and raw driver or provider messages out of CLI output."""
    print(task, "failed:", type(exc).__name__, getattr(exc, "sqlstate", None),
          getattr(exc, "code", None), file=sys.stderr)
