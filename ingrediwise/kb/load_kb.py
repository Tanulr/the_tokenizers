"""Build the SQLite KB tables from kb/seed_ingredients.json and load them into memory.

Run directly to rebuild:  python -m ingrediwise.kb.load_kb
"""
from __future__ import annotations

import json
import re
import sqlite3
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache

from ingrediwise import config


def norm(s: str) -> str:
    """Lowercase, strip accents/percentages/punctuation so label spellings compare equal."""
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b\d+(\.\d+)?\s*%", " ", s)
    s = re.sub(r"\b(organic|certified organic|non-gmo|and/or|contains less than 2% of|less than 2% of)\b", " ", s)
    s = s.replace("*", " ").replace("†", " ")
    s = re.sub(r"[^a-z0-9&/,\- ]", " ", s)
    s = s.replace("-", " ")
    return re.sub(r"\s+", " ", s).strip(" ,")


# Too generic to match inside a longer name ("Cashew Butter", "Shea Butter"): exact match only.
EXACT_ONLY = {"butter"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS kb_entries (
  id TEXT PRIMARY KEY, common_name TEXT, inci_name TEXT, tags TEXT, evidence_strength TEXT,
  source_url TEXT, verified INTEGER, synonyms TEXT);
CREATE TABLE IF NOT EXISTS kb_synonyms (synonym TEXT, id TEXT REFERENCES kb_entries(id));
CREATE INDEX IF NOT EXISTS kb_syn_idx ON kb_synonyms(synonym);
CREATE TABLE IF NOT EXISTS kb_meta (key TEXT PRIMARY KEY, value TEXT);
"""


def connect() -> sqlite3.Connection:
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(config.DB_PATH)


def build_db(con: sqlite3.Connection | None = None) -> int:
    seed = json.loads(config.KB_SEED.read_text())
    con = con or connect()
    con.executescript(SCHEMA)
    con.execute("DELETE FROM kb_synonyms")
    con.execute("DELETE FROM kb_entries")
    for e in seed["entries"]:
        con.execute(
            "INSERT INTO kb_entries VALUES (?,?,?,?,?,?,?,?)",
            (e["id"], e["common_name"], e.get("inci_name"), json.dumps(e["tags"]), e["evidence_strength"],
             e["source_url"], int(bool(e.get("verified"))), json.dumps(e["synonyms"])),
        )
        names = {e["common_name"], *(e["synonyms"]), *([e["inci_name"]] if e.get("inci_name") else [])}
        for s in names:
            con.execute("INSERT INTO kb_synonyms VALUES (?,?)", (norm(s), e["id"]))
    con.execute("INSERT OR REPLACE INTO kb_meta VALUES ('seed_mtime', ?)", (str(config.KB_SEED.stat().st_mtime),))
    con.commit()
    return len(seed["entries"])


def _ensure_db(con: sqlite3.Connection) -> None:
    con.executescript(SCHEMA)
    row = con.execute("SELECT value FROM kb_meta WHERE key='seed_mtime'").fetchone()
    if row is None or float(row[0]) != config.KB_SEED.stat().st_mtime:
        build_db(con)


@dataclass
class Entry:
    id: str
    common_name: str
    inci_name: str | None
    tags: list[str]
    evidence_strength: str
    source_url: str
    verified: bool
    synonyms: list[str]

    @property
    def usable(self) -> bool:
        """May this entry drive rules? (safety invariant 6)"""
        return self.verified or config.TRUST_UNVERIFIED


@dataclass
class KB:
    entries: dict[str, Entry]
    synonyms: dict[str, list[str]] = field(default_factory=dict)   # norm(synonym) -> [ids]

    def __post_init__(self):
        # Longest first, so "sweet almond oil" wins over "almond" and "cocoa butter" over "butter".
        self.phrases = sorted(self.synonyms, key=len, reverse=True)
        self.phrase_res = [(p, re.compile(rf"(?<![a-z0-9]){re.escape(p)}(?![a-z0-9])")) for p in self.phrases
                           if len(p) >= 4 and p not in EXACT_ONLY]
        self.choices = list(self.synonyms)
        self.source_urls = sorted({e.source_url for e in self.entries.values()})

    def get(self, entry_id: str) -> Entry | None:
        return self.entries.get(entry_id)

    def ids_for(self, synonym_norm: str) -> list[str]:
        return self.synonyms.get(synonym_norm, [])


@lru_cache(maxsize=1)
def get_kb() -> KB:
    con = connect()
    _ensure_db(con)
    entries = {}
    for row in con.execute("SELECT id, common_name, inci_name, tags, evidence_strength, source_url, verified, synonyms FROM kb_entries"):
        entries[row[0]] = Entry(row[0], row[1], row[2], json.loads(row[3]), row[4], row[5], bool(row[6]), json.loads(row[7]))
    syn: dict[str, list[str]] = {}
    for s, i in con.execute("SELECT synonym, id FROM kb_synonyms ORDER BY id"):
        if i not in syn.setdefault(s, []):
            syn[s].append(i)
    con.close()
    return KB(entries, syn)


def unverified_count() -> int:
    return sum(not e.verified for e in get_kb().entries.values())


def write_review() -> int:
    """Regenerate kb/REVIEW.md from the seed; a ticked box means verified: true in the JSON."""
    seed = json.loads(config.KB_SEED.read_text())["entries"]
    lines = ["# KB review checklist", "",
             "Every entry in `seed_ingredients.json` was drafted by an AI assistant and starts as `verified: false`.",
             "Only `verified: true` entries drive rules (unless `IW_TRUST_UNVERIFIED=1`). For each row: check the",
             "synonyms and tags against the source, fix anything wrong in the JSON, set `verified` to `true`, then",
             "run `python -m ingrediwise.kb.load_kb` to rebuild the database and this file.", "",
             "Pay special attention to argan, shea, coconut and kukui (classification varies, tagged `contested`),",
             "coconut-derived surfactants, and fuzzy look-alikes (nutmeg, witch hazel, water chestnut).", "",
             f"**{sum(e.get('verified', False) for e in seed)} / {len(seed)} verified.**", "",
             "| ✓ | id | tags | evidence | synonyms | source |", "|---|---|---|---|---|---|"]
    for e in seed:
        lines.append(f"| {'[x]' if e.get('verified') else '[ ]'} | `{e['id']}` | {', '.join(e['tags']) or '—'} | "
                     f"{e['evidence_strength']} | {'; '.join(e['synonyms'])} | {e['source_url']} |")
    (config.KB_SEED.parent / "REVIEW.md").write_text("\n".join(lines) + "\n")
    return len(seed)


if __name__ == "__main__":
    n = build_db()
    write_review()
    print(f"Built {n} KB entries into {config.DB_PATH} and regenerated kb/REVIEW.md")
