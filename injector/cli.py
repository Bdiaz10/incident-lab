"""lab: start / check / answer / revert.

Run on the VM with sudo, e.g.  sudo lab start
"""

import argparse
import os
import random
import socket
import sys
import time
from datetime import datetime

from . import state
from .common import (
    EXPECTED_HOSTNAME,
    probe_problems,
    service_problems,
)
from .scenarios import SCENARIOS, get


def guard():
    """Safety rails: root only, and only on the lab VM."""
    if os.geteuid() != 0:
        sys.exit("Run with sudo, e.g.: sudo lab <command>")
    host = socket.gethostname()
    if host != EXPECTED_HOSTNAME:
        sys.exit(f"Refusing to run on host '{host}' (expected '{EXPECTED_HOSTNAME}').")


def print_ticket(scenario):
    print("==== INCIDENT ====")
    print(scenario.symptom())
    print("==================")


def load_active():
    """Return (current, scenario) or exit with a message if nothing is active."""
    current = state.load()
    if current is None:
        sys.exit("No active incident. Run: sudo lab start")
    scenario = get(current["scenario"])
    if scenario is None:
        sys.exit(
            f"State refers to unknown scenario '{current['scenario']}'. "
            "Run: sudo lab revert to clear it."
        )
    return current, scenario


def cmd_start(args):
    guard()
    if state.load() is not None:
        sys.exit(
            "An incident is already active. Run `sudo lab check`, "
            "or `sudo lab revert` to clear it."
        )

    # Preflight: only break a system that is healthy to begin with.
    problems = service_problems() + probe_problems()
    if problems:
        print("Refusing to start: the system isn't healthy to begin with.")
        for p in problems:
            print(f"  - {p}")
        sys.exit(1)

    scenario = random.choice(SCENARIOS)
    current = {
        "scenario": scenario.name,
        "started_at": datetime.now().isoformat(timespec="seconds"),
        "data": {},
    }
    # Save BEFORE injecting so revert can always find its way back.
    state.save(current)
    try:
        scenario.inject(current["data"])
        state.save(current)
        time.sleep(2)
        if not probe_problems():
            raise RuntimeError("the injection didn't produce a visible failure")
    except Exception as exc:  # noqa: BLE001 - roll back on anything
        print(f"Injection failed ({exc}); rolling back.")
        scenario.revert(current["data"])
        state.clear()
        sys.exit(1)

    print_ticket(scenario)
    print("Diagnose and fix it from the command line, then run: sudo lab check")


def cmd_check(args):
    guard()
    current, scenario = load_active()
    print_ticket(scenario)
    problems = scenario.check(current["data"])
    if problems:
        print("FAIL - still broken:")
        for p in problems:
            print(f"  - {p}")
        sys.exit(1)
    print("PASS - the system looks healthy again.")
    print("Run `sudo lab revert` when you're done to clear the incident and see what was injected.")


def cmd_answer(args):
    guard()
    _, scenario = load_active()
    print(scenario.answer)


def cmd_revert(args):
    guard()
    current = state.load()
    if current is None:
        print("Nothing to revert.")
        return
    scenario = get(current["scenario"])
    if scenario is None:
        state.clear()
        print(f"Unknown scenario '{current['scenario']}' in state; state cleared.")
        return

    scenario.revert(current["data"])
    state.clear()
    print(f"Reverted. The incident was: {scenario.title}")
    print(f"Injected: {scenario.injected}")

    problems = service_problems() + probe_problems(retry_seconds=10)
    if problems:
        print("Warning: the system still doesn't look healthy:")
        for p in problems:
            print(f"  - {p}")
        sys.exit(1)
    print("System is healthy.")


def main():
    parser = argparse.ArgumentParser(prog="lab", description="incident-lab fault injector")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("start", help="inject a random fault").set_defaults(func=cmd_start)
    sub.add_parser("check", help="check whether you've fixed it").set_defaults(func=cmd_check)
    sub.add_parser("answer", help="show the answer key for the active incident").set_defaults(func=cmd_answer)
    sub.add_parser("revert", help="undo the fault and reveal what it was").set_defaults(func=cmd_revert)
    args = parser.parse_args()
    args.func(args)