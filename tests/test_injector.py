"""Minimal injector tests: only the things that could cause damage.
Real fault injection is verified by running each scenario once on the VM."""

import pytest

from injector import cli, scenarios

ENV = (
    "DATABASE_URL=postgresql://incident_user:s3cret@localhost:5432/incident_lab\n"
    "LOG_LEVEL=INFO\n"
)


@pytest.fixture
def bad_password(tmp_path, monkeypatch):
    """BadPassword wired to a temp .env, with restarts skipped instead of run."""
    env_file = tmp_path / ".env"
    env_file.write_text(ENV)
    monkeypatch.setattr(scenarios, "ENV_FILE", env_file)
    monkeypatch.setattr(scenarios, "STATE_DIR", tmp_path)
    monkeypatch.setattr(scenarios.BadPassword, "BACKUP", tmp_path / "env.backup")
    monkeypatch.setattr(scenarios, "restart_app", lambda: None)
    return scenarios.BadPassword(), env_file


# ---------- revert must never lose or re-break your .env ----------

def test_revert_restores_env_when_still_broken(bad_password, monkeypatch):
    scenario, env_file = bad_password
    monkeypatch.setattr(scenarios, "probe_problems", lambda retry_seconds=0: ["GET / -> 502"])
    scenario.inject({})

    scenario.revert({})

    assert env_file.read_text() == ENV
    assert not scenario.BACKUP.exists()


def test_revert_keeps_a_different_fix(bad_password, monkeypatch):
    """If the app is healthy again (fixed some other way), revert must not re-break it."""
    scenario, env_file = bad_password
    monkeypatch.setattr(scenarios, "probe_problems", lambda retry_seconds=0: [])
    scenario.inject({})
    broken = env_file.read_text()

    scenario.revert({})

    assert env_file.read_text() == broken
    assert not scenario.BACKUP.exists()


def test_revert_twice_is_safe(bad_password, monkeypatch):
    scenario, env_file = bad_password
    monkeypatch.setattr(scenarios, "probe_problems", lambda retry_seconds=0: ["down"])
    scenario.inject({})

    scenario.revert({})
    scenario.revert({})  # no backup left: must be a no-op, not an error

    assert env_file.read_text() == ENV


# ---------- safety rail ----------

def test_guard_refuses_wrong_host(monkeypatch):
    monkeypatch.setattr(cli.os, "geteuid", lambda: 0)
    monkeypatch.setattr(cli.socket, "gethostname", lambda: "my-laptop")
    with pytest.raises(SystemExit):
        cli.guard()


# ---------- reminder: new scenarios need an answer key ----------

def test_every_scenario_is_complete():
    names = [s.name for s in scenarios.SCENARIOS]
    assert len(names) == len(set(names))
    for s in scenarios.SCENARIOS:
        assert s.title and s.injected and s.symptom()
        assert "VERIFY" in s.answer and "FIX" in s.answer