"""Fault scenarios.

Every scenario has the same shape:

    symptom()  the vague ticket text (symptoms only, never the cause)
    inject()   break something; may stash data for revert in `data`
    check()    list of remaining problems; empty list means fixed
    revert()   undo the injection; must be safe to run twice and must not raise
    answer     the answer key, printed only by `lab answer`
    injected   one-line description of what was done, shown by `lab revert`
"""

import re
import shutil

from .common import (
    APP_SERVICE,
    ENV_FILE,
    STATE_DIR,
    probe_problems,
    restart_app,
    start_app,
    systemctl,
)


class Scenario:
    name = ""
    title = ""
    injected = ""
    answer = ""

    def symptom(self):
        raise NotImplementedError

    def inject(self, data):
        raise NotImplementedError

    def revert(self, data):
        raise NotImplementedError

    def check(self, data):
        # Default: the app must answer correctly through nginx. Scenarios where
        # a restart could hide the real fault override this with a root-cause check.
        # Reasons stay at the symptom level so a FAIL never gives away the cause.
        return probe_problems(retry_seconds=6)


class AppDown(Scenario):
    name = "app_down"
    title = "App down (502)"
    injected = f"Stopped {APP_SERVICE}.service"
    answer = """\
VERIFY
  systemctl status incident-lab
  sudo tail -n 20 /var/log/nginx/error.log     # connect() failed (111: Connection refused) to the upstream
  ss -tlnp | grep 8000                         # nothing is listening

FIX
  sudo systemctl start incident-lab
"""

    def symptom(self):
        return "Users are reporting that the site is returning 502 Bad Gateway errors."

    def inject(self, data):
        systemctl("stop", APP_SERVICE)

    def revert(self, data):
        start_app()


class BadPassword(Scenario):
    name = "bad_password"
    title = "Crash loop (bad DB password)"
    injected = "Changed the password in DATABASE_URL in /opt/incident-lab/.env"
    answer = """\
VERIFY
  systemctl status incident-lab                  # "activating (auto-restart)", restart counter climbing
  journalctl -u incident-lab -n 50 --no-pager    # "password authentication failed for user ..."

FIX
  Put the correct DB password back in /opt/incident-lab/.env (sudo nano), then:
  sudo systemctl restart incident-lab
"""

    BACKUP = STATE_DIR / "env.backup"
    WRONG_PASSWORD = "not-the-password"
    # DATABASE_URL=scheme://USER:PASSWORD@host... -> groups: (up to and including "user:") (password) ("@")
    PASSWORD_RE = re.compile(r"(DATABASE_URL\s*=\s*\S*?://[^:/@\s]+:)([^@\s]*)(@)")

    def symptom(self):
        return "Every endpoint is failing, and the app doesn't seem to stay up."

    def inject(self, data):
        if self.BACKUP.exists():
            raise RuntimeError(
                f"a stale backup exists at {self.BACKUP}; restore it to .env or delete it first"
            )
        original = ENV_FILE.read_text()
        broken, count = self.PASSWORD_RE.subn(
            rf"\g<1>{self.WRONG_PASSWORD}\g<3>", original
        )
        if count != 1:
            raise RuntimeError("couldn't find user:password in DATABASE_URL in .env")
        STATE_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
        shutil.copy2(ENV_FILE, self.BACKUP)
        # write_text truncates in place, so the file keeps its owner and mode
        ENV_FILE.write_text(broken)
        restart_app()

    def revert(self, data):
        if not self.BACKUP.exists():
            return
        # Only restore the original if the app is still broken. If the fix was
        # something else (say, changing the role's password in Postgres to match),
        # restoring the old .env would break a working system.
        if probe_problems(retry_seconds=4):
            ENV_FILE.write_text(self.BACKUP.read_text())
            restart_app()
        self.BACKUP.unlink()


class PostgresDown(Scenario):
    name = "postgres_down"
    title = "Postgres down"
    injected = "Stopped postgresql.service"
    answer = """\
VERIFY
  systemctl status postgresql
  ss -tlnp | grep 5432                           # nothing is listening
  journalctl -u incident-lab -n 50 --no-pager    # connection refused on port 5432

FIX
  sudo systemctl start postgresql
  (the app may throw one more error on a stale pooled connection, then recover)
"""

    def symptom(self):
        return "Requests to /users are returning 500 errors, but / still works."

    def inject(self, data):
        systemctl("stop", "postgresql")
        systemctl("stop", "postgresql@*", check=False)  # the actual cluster unit(s)

    def revert(self, data):
        systemctl("start", "postgresql", check=False)


SCENARIOS = [AppDown(), BadPassword(), PostgresDown()]


def get(name):
    for scenario in SCENARIOS:
        if scenario.name == name:
            return scenario
    return None