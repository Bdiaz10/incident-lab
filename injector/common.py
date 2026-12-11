"""Shared constants and helpers for the incident injector."""

import http.client
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

# --- Safety: the injector refuses to run anywhere else ---
EXPECTED_HOSTNAME = "incident-lab"

# --- Where things live on the VM ---
APP_SERVICE = "incident-lab"
APP_DIR = Path("/opt/incident-lab")
ENV_FILE = APP_DIR / ".env"
STATE_DIR = Path("/var/lib/incident-injector")  # outside the repo, so it never gets committed

# --- Health probes go through nginx, the same path a real client takes ---
BASE_URL = "http://127.0.0.1"
PROBE_PATHS = ["/", "/users"]
REQUIRED_SERVICES = [APP_SERVICE, "nginx", "postgresql"]


def run(cmd, timeout=30):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


def systemctl(*args, check=True):
    """Run systemctl. With check=True, a failure raises (used by inject);
    with check=False it is ignored (used by revert, which must never blow up)."""
    result = run(["systemctl", *args])
    if check and result.returncode != 0:
        raise RuntimeError(f"systemctl {' '.join(args)} failed: {result.stderr.strip()}")
    return result


def start_app():
    systemctl("reset-failed", APP_SERVICE, check=False)
    systemctl("start", APP_SERVICE, check=False)


def restart_app():
    systemctl("reset-failed", APP_SERVICE, check=False)
    systemctl("restart", APP_SERVICE, check=False)


def service_active(name):
    return run(["systemctl", "is-active", "--quiet", name]).returncode == 0


def service_problems():
    return [
        f"{svc}.service is not running"
        for svc in REQUIRED_SERVICES
        if not service_active(svc)
    ]


def http_status(url, timeout=3):
    """Return the HTTP status code, or None if there was no response at all."""
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return resp.status
    except urllib.error.HTTPError as exc:
        return exc.code
    except (urllib.error.URLError, http.client.HTTPException, OSError):
        return None


def probe_problems(retry_seconds=0):
    """Black-box check: does the app answer correctly through nginx?

    Returns a list of symptom strings (empty list == healthy). With
    retry_seconds > 0 it keeps retrying, which gives a freshly restarted
    service time to come up.
    """
    deadline = time.monotonic() + retry_seconds
    while True:
        problems = []
        for path in PROBE_PATHS:
            status = http_status(BASE_URL + path)
            if status != 200:
                problems.append(f"GET {path} -> {status if status else 'no response'}")
        if not problems or time.monotonic() >= deadline:
            return problems
        time.sleep(1)