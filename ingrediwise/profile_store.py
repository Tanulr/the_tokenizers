"""Demo profiles (eval/data/profiles.json) and user profiles saved in SQLite.

A profile is saved only when confirmed_by_user is true (safety invariant 8). Free-text
onboarding messages are never stored: only the structured Profile."""
from __future__ import annotations

import json

from ingrediwise import config
from ingrediwise.kb.load_kb import connect
from ingrediwise.schemas import Profile

DEMO_FILE = config.ROOT / "eval" / "data" / "profiles.json"


def demo_profiles() -> dict[str, Profile]:
    return {k: Profile.model_validate(v) for k, v in json.loads(DEMO_FILE.read_text()).items()}


def _con():
    con = connect()
    con.execute("CREATE TABLE IF NOT EXISTS profiles (name TEXT PRIMARY KEY, json TEXT)")
    return con


def save_profile(name: str, profile: Profile) -> None:
    if not profile.confirmed_by_user:
        raise ValueError("Profile not saved: the user has not confirmed it.")
    con = _con()
    con.execute("INSERT OR REPLACE INTO profiles VALUES (?,?)", (name, profile.model_dump_json()))
    con.commit()
    con.close()


def saved_profiles() -> dict[str, Profile]:
    con = _con()
    rows = con.execute("SELECT name, json FROM profiles").fetchall()
    con.close()
    return {n: Profile.model_validate_json(j) for n, j in rows}


def all_profiles() -> dict[str, Profile]:
    return {**demo_profiles(), **saved_profiles()}


def get_profile(name: str) -> Profile:
    profiles = all_profiles()
    if name not in profiles:
        raise KeyError(f"Unknown profile {name!r}. Available: {', '.join(profiles)}")
    return profiles[name]
