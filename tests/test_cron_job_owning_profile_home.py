"""Cron jobs without a ``profile`` field run in the profile whose jobs.json holds them.

``hermes -p NAME cron create`` stores jobs in profiles/NAME/cron/jobs.json without a
``profile`` field. When such a job ran inside the WebUI process (an agent's ``cronjob run``
from a chat in that profile), the scheduler wrapper pinned it to the default home, so its
script was looked up in the default profile's scripts folder and the run failed with
"Script not found".
"""
import json

import api.profiles as _profiles_mod


def _write_jobs(home, *ids):
    cron = home / "cron"
    cron.mkdir(parents=True, exist_ok=True)
    (cron / "jobs.json").write_text(json.dumps({"jobs": [{"id": i} for i in ids]}), encoding="utf-8")


def _setup(tmp_path, monkeypatch):
    base = tmp_path / "hermes"
    named = base / "profiles" / "moex"
    named.mkdir(parents=True)
    monkeypatch.setattr(_profiles_mod, "_DEFAULT_HERMES_HOME", base)
    monkeypatch.setattr(_profiles_mod, "_is_isolated_profile_mode", lambda: False)
    monkeypatch.setattr(_profiles_mod, "get_active_hermes_home", lambda: base)
    return base, named


def test_job_without_profile_runs_in_owning_named_profile(tmp_path, monkeypatch):
    base, named = _setup(tmp_path, monkeypatch)
    _write_jobs(base, "defaultjob")
    _write_jobs(named, "moexjob")
    assert _profiles_mod._home_for_scheduled_cron_job({"id": "moexjob"}) == named.resolve()
    assert _profiles_mod._home_for_scheduled_cron_job({"id": "defaultjob"}) == base


def test_unknown_or_ambiguous_job_falls_back_to_active_home(tmp_path, monkeypatch):
    base, named = _setup(tmp_path, monkeypatch)
    _write_jobs(base, "dup")
    _write_jobs(named, "dup")
    assert _profiles_mod._home_for_scheduled_cron_job({"id": "dup"}) == base
    assert _profiles_mod._home_for_scheduled_cron_job({"id": "missing"}) == base
    assert _profiles_mod._home_for_scheduled_cron_job({}) == base


def test_explicit_profile_field_still_wins(tmp_path, monkeypatch):
    base, named = _setup(tmp_path, monkeypatch)
    _write_jobs(named, "pinned")
    assert _profiles_mod._home_for_scheduled_cron_job({"id": "pinned", "profile": "default"}) == base
