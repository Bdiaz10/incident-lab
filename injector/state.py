"""Tracks the one active incident in a small JSON file."""

import json
import os

from .common import STATE_DIR

STATE_FILE = STATE_DIR / "state.json"


def load():
    """Return the active incident dict, or None if nothing is active."""
    try:
        return json.loads(STATE_FILE.read_text())
    except FileNotFoundError:
        return None


def save(current):
    STATE_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = STATE_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(current, indent=2))
    os.chmod(tmp, 0o600)
    os.replace(tmp, STATE_FILE)  # atomic: never leaves a half-written file


def clear():
    STATE_FILE.unlink(missing_ok=True)