"""Chat onboarding (terminal). The agent maps the user's words to KB tags with kb_search and
fills a Profile via update_profile. Code validates every tag against the KB; nothing is saved
until the user confirms the summary, and the chat text itself is never stored."""
from __future__ import annotations

import json
from functools import lru_cache
import re
from typing import Any, Callable, Literal

from pydantic import BaseModel, Field

from langchain_core.tools import tool

from ingrediwise import config, llm
from ingrediwise.agents import prompts
from ingrediwise.kb.load_kb import get_kb
from ingrediwise.schemas import LogEntry, Profile
from ingrediwise.tools import kb_tools
from ingrediwise.tools.rules import AVOID_FAMILIES, CONDITION_TAGS

SKIN_AVOID = {"fragrance", "preservative", "irritant", "dye", "contact_allergen"}

# Families users can be allergic to, beyond the per-ingredient KB tags.
FAMILY_TAGS = {"tree_nut:all", "milk:all", "peanut", "sesame", "egg", "wheat", "soy", "fish", "shellfish", "coconut",
               "carmine", "gluten"}


def _as_list(v: Any) -> list[str]:
    """Accept a list, a {key: ...} dict (keys), a comma string or a single value."""
    if v is None:
        return []
    if isinstance(v, dict):
        return [str(k) for k, x in v.items() if x not in (False, None, "no")]
    if isinstance(v, str):
        return [x.strip() for x in v.split(",") if x.strip() and x.strip().lower() not in ("none", "no")]
    return [str(x) for x in v if x not in (None, "")]


FAMILIES = {t.split(":")[0] for t in FAMILY_TAGS}


def valid_tags() -> set[str]:
    """Tags a profile may hold: KB tags, their prefixes (e.g. 'fragrance', 'preservative'), families."""
    kb = get_kb()
    tags = {t for e in kb.entries.values() for t in e.tags}
    prefixes = {t.split(":")[0] for t in tags}
    return tags | prefixes | FAMILY_TAGS | {"fragrance_free"}


def pretty_list(tags: list[str]) -> str:
    """Display names without repeats ('coconut' and 'tree_nut:coconut' are both shown as coconut)."""
    return ", ".join(dict.fromkeys(pretty(t) for t in tags))


def pretty(tag: str) -> str:
    """'tree_nut:all' -> 'tree nuts (all)', 'preservative:methylisothiazolinone' -> 'methylisothiazolinone (preservative)'."""
    special = {"fragrance": "fragrance (all kinds, incl. parfum and essential oils)", "fragrance_free": "fragrance-free products",
               "milk:lactose": "lactose", "milk:all": "milk (all)", "milk:protein": "milk protein",
               "preservative": "preservatives (all)", "irritant": "skin irritants", "dye": "dyes",
               "contact_allergen": "known contact allergens"}
    if tag in special:
        return special[tag]
    kb = get_kb()
    if tag in kb.entries:
        return kb.entries[tag].common_name
    fam, _, sub = tag.partition(":")
    if fam == "group":
        return sub.replace("_", " ") + " (any form)"
    if sub in ("all", "unspecified"):
        return fam.replace("_", " ") + "s (all)" if fam == "tree_nut" else fam.replace("_", " ") + " (all)"
    if fam in ("preservative", "fragrance"):
        return f"{sub.replace('_', ' ')} ({fam})"
    return sub.replace("_", " ") if sub else fam.replace("_", " ")


def summary_text(p: Profile) -> str:
    kinds = {a: p.allergy_kind.get(a, "allergy") for a in p.allergies}
    lines = [
        "Allergies:    " + (", ".join(dict.fromkeys(f"{pretty(a)}{'' if k == 'allergy' else f' ({k})'}"
                                                 for a, k in kinds.items())) or "none"),
        f"Severity:     {p.allergy_severity}" if p.allergies else None,
        f"Also check skin products for food allergens: {'yes' if p.check_skin_for_food_allergens else 'no'}" if p.allergies else None,
        "Skin conditions: " + (", ".join(c.replace("_", " ") for c in p.conditions) or "none"),
        "Avoid on skin: " + (pretty_list(p.sensitivities) or "nothing extra"),
        f"Skin type:    {p.skin_type}" if p.skin_type else None,
        "Looking for:  " + pretty_list(p.looking_for + p.wanted_ids) if p.looking_for or p.wanted_ids else None,
        "Noted, but can't be checked yet: " + ", ".join(p.unmapped) if p.unmapped else None,
    ]
    return "\n".join(x for x in lines if x)


CODE_ANSWER = "\x00code"


class Onboarding:
    def __init__(self):
        self.profile = Profile()
        self.summary_shown = False
        self.log: list[LogEntry] = []
        self.rejected: list[str] = []
        self.answered: set[str] = set()      # required slots the user has answered (even with "none")
        self.last_user = ""
        self.asking: str | None = None       # the required slot the last question was about
        self.user_msgs: list[str] = []       # this session only, for the reviewer; never saved                  # the user's latest message, to check the model's slot fills
        tag_ok = valid_tags()
        kb = get_kb()

        @tool
        def kb_search(query: str) -> str:
            """Find knowledge-base tags for a user's word (e.g. 'almonds', 'tree nuts', 'fragrance', 'MI').
            Use family_tags (e.g. tree_nut:all) when the user means a whole group."""
            hits = kb_tools.kb_search(query, k=5)
            fams = sorted({f"{t.split(':')[0]}:all" for h in hits for t in h["tags"]
                           if ":" in t and not t.startswith(("group:", "hidden_source")) and t.split(":")[0] in FAMILIES})
            return json.dumps({"matches": hits, "family_tags": fams})

        @tool
        def update_profile(allergies: Any = None, allergy_kind: Any = None, allergy_severity: Any = None,
                           check_skin_for_food_allergens: Any = None, conditions: Any = None,
                           sensitivities: Any = None, skin_type: Any = None, diet_goals: Any = None,
                           looking_for: Any = None, unmapped: Any = None) -> str:
            """Set profile fields (lists replace the previous value).
            allergies: list of KB tags from kb_search, e.g. ["tree_nut:almond"] or ["tree_nut:all"].
            allergy_kind: {tag: "allergy"|"intolerance"|"preference"}. allergy_severity: "mild"|"severe"|"unknown".
            conditions: subset of ["eczema", "contact_dermatitis", "rosacea"].
            sensitivities / looking_for: lists of KB tags or ids, e.g. ["preservative:methylisothiazolinone"].
            unmapped: the user's own words that match nothing in the knowledge base."""
            p = self.profile
            bad: list[str] = []

            def keep(tags, ids_ok: bool = False):
                """Allergies/sensitivities must be TAGS (rules never match ids); an id is converted to its
                tags. looking_for may use ids or group tags."""
                out = []
                for t in _as_list(tags):
                    if t in tag_ok or (ids_ok and t in kb.entries):
                        out.append(t)
                    elif t in kb.entries:
                        out += [x for x in kb.entries[t].tags if not x.startswith(("group:", "hidden_source"))]
                    else:
                        bad.append(t)
                return list(dict.fromkeys(out))
            if allergies is not None:
                # "tree nuts" in general -> the whole family, never a single generic entry
                p.allergies = [t.replace(":unspecified", ":all") for t in keep(allergies)]
                self.answered.add("allergies")
            if allergy_kind is not None:
                if isinstance(allergy_kind, dict):
                    kinds = allergy_kind
                else:
                    vals = _as_list(allergy_kind)
                    kinds = dict(zip(p.allergies, vals)) if len(vals) > 1 else {a: vals[0] for a in p.allergies} if vals else {}
                p.allergy_kind = {k: str(v) for k, v in kinds.items()
                                  if k in p.allergies and str(v) in ("allergy", "intolerance", "preference")}
            if allergy_severity is not None:
                vals = [str(v).lower() for v in (_as_list(allergy_severity) if not isinstance(allergy_severity, dict)
                                                 else allergy_severity.values())]
                p.allergy_severity = "severe" if "severe" in vals else "mild" if "mild" in vals else "unknown"
                if self.user_said("severity"):
                    self.answered.add("severity")
            if check_skin_for_food_allergens is not None:
                p.check_skin_for_food_allergens = str(check_skin_for_food_allergens).lower() not in ("false", "no", "0")
                if self.user_said("skin_check"):
                    self.answered.add("skin_check")
            if conditions is not None:
                cs = [c.lower().replace(" ", "_") for c in _as_list(conditions)]
                p.conditions = [c for c in cs if c in CONDITION_TAGS]
                bad += [c for c in cs if c not in CONDITION_TAGS and c not in ("none", "no")]
                if self.user_said("conditions"):
                    self.answered.add("conditions")
            if sensitivities is not None:
                p.sensitivities = keep(sensitivities)
            if skin_type is not None:
                p.skin_type = str(skin_type)
            if diet_goals is not None:
                p.diet_goals = _as_list(diet_goals)
            if looking_for is not None:
                wants = _as_list(looking_for)
                if any("fragrance" in w.lower() and "free" in w.lower() for w in wants):
                    wants = [w for w in wants if not ("fragrance" in w.lower() and "free" in w.lower())]
                    p.looking_for = list(dict.fromkeys(p.looking_for + ["fragrance_free"]))
                    p.sensitivities = list(dict.fromkeys(p.sensitivities + ["fragrance"]))
                kept = keep(wants, ids_ok=True)
                # Anything the user would AVOID is not a "looking for" item: move skin-type tags to
                # sensitivities (safer) and never keep allergen families as highlights.
                for t in list(kept):
                    tags = kb.entries[t].tags if t in kb.entries else [t]
                    fam = {x.split(":")[0] for x in tags}
                    if fam & AVOID_FAMILIES:
                        kept.remove(t)
                        if fam & SKIN_AVOID:
                            p.sensitivities = list(dict.fromkeys(p.sensitivities + sorted(fam & SKIN_AVOID)))
                        else:
                            bad.append(f"{t} (an allergen cannot be a looking-for item; ask the user)")
                p.looking_for = list(dict.fromkeys([x for x in p.looking_for if x == "fragrance_free"] + kept))
            if p.sensitivities:
                # "fragrance" sensitivity means all fragrance (include more, not less)
                p.sensitivities = list(dict.fromkeys("fragrance" if t.startswith("fragrance") else t
                                                     for t in p.sensitivities))
            if unmapped is not None:
                p.unmapped = sorted(set(p.unmapped) | set(_as_list(unmapped)))
            for a in p.allergies:
                p.allergy_kind.setdefault(a, "allergy")
            self.rejected += bad
            return json.dumps({"saved": True, "profile_now": summary_text(p), "rejected_tags_not_in_kb": bad})

        @tool
        def show_summary() -> str:
            """Show the profile summary to the user so they can confirm it."""
            self.summary_shown = True
            return summary_text(self.profile)

        self.tools = [kb_search, update_profile, show_summary]
        self.update = update_profile
        from langgraph.prebuilt import create_react_agent
        self.agent = create_react_agent(llm.get_text_llm(), self.tools, prompt=prompts.PROFILE)
        self.messages: list = []

    SLOT_WORDS = {
        "severity": r"sever|mild|anaphyla|epipen|serious|not sure|unsure|don'?t know|skip",
        # only an explicit answer about skincare/makeup counts: "no skin issues" is about conditions
        "skin_check": r"makeup|make-up|cosmetic|skin ?care|lotion|skin products|personal care|shampoo|soap",
        "conditions": r"eczema|dermatitis|rosacea|condition|skin|none|no\b|skip",
    }

    def user_said(self, slot: str) -> bool:
        """The model may set a required field itself, but it only counts as answered when the user's
        message was about it; otherwise code still asks (so 'unknown' is never assumed silently)."""
        return self.last_user == CODE_ANSWER or slot == self.asking or bool(re.search(self.SLOT_WORDS[slot], self.last_user, re.I))

    def agent_called(self, name: str, last_n: int = 8) -> bool:
        return any(name == c["name"] for m in self.messages[-last_n:] for c in (getattr(m, "tool_calls", None) or []))

    def missing(self) -> list[str]:
        need = ["allergies", "conditions"]
        if self.profile.allergies:
            need[1:1] = ["severity", "skin_check"]
        return [n for n in need if n not in self.answered]

    QUESTIONS = {
        "allergies": "Which foods are you allergic or intolerant to? For example tree nuts, peanuts, milk, gluten (or 'none').",
        "severity": "How severe are your allergic reactions: mild, severe, or not sure?",
        "skin_check": "Should I also check skincare and makeup for your food allergens (e.g. almond oil)? yes/no",
        "conditions": "Do you have a skin condition like eczema, contact dermatitis or rosacea? (or none)",
    }

    def state_note(self, recorded: str | None = None) -> str:
        """Context for the model (not shown to the user, not stored): what the app saved and what is missing."""
        done = f"The app already saved: {recorded}. Do not save it again or ask about it again. " if recorded else ""
        answered = ", ".join(sorted(self.answered)) or "nothing yet"
        miss = self.missing()
        if miss:
            return (f"Note from the app: {done}Answered so far: {answered}. Still needed: {', '.join(miss)}. "
                    f"Reply naturally to what they said (acknowledge it briefly, answer any question they asked), "
                    f"then ask about {miss[0]} in your own words. One question only. Do not ask them to confirm yet.")
        return (f"Note from the app: {done}All required answers are in. Reply naturally, then ask once if they want "
                f"to add anything optional (things to avoid on skin such as fragrance, skin type, ingredients they "
                f"look for). Do not write a summary; the app shows it.")

    def send(self, text: str, recorded: str | None = None) -> str:
        import time
        t = time.perf_counter()
        before = len(self.messages)
        self.last_user = text
        if text != "Hi" and not text.startswith("(Please answer"):
            self.user_msgs.append(text)
        note = self.state_note(recorded)
        out = self.agent.invoke({"messages": self.messages + [("user", f"{text}\n\n[{note}]")]},
                                {"recursion_limit": config.GRAPH_RECURSION_LIMIT})
        self.messages = out["messages"]
        llm.log_messages(self.log, "profile_agent", self.messages[before:], t)
        return self.messages[-1].content


FRAGRANCE_FREE_RE = re.compile(
    # tolerant of typos such as "fragnance" / "fragrence"
    r"\b(fr\w{3,6}nce[- ]?free|non[- ]?fr\w{3,6}nce|no (?:added )?(?:fr\w{3,6}nce|perfume|scent)s?|unscented|"
    r"without (?:fr\w{3,6}nce|perfume|scent)|avoid (?:fr\w{3,6}nce|perfume|scent)s?|scent[- ]?free|perfume[- ]?free|"
    # a reaction to fragrance means: avoid it
    r"(?:fr\w{3,6}nce|perfume|parfum|scent)s? (?:makes?|gives?|irritates?|bothers?|breaks?|triggers?)|"
    r"(?:sensitive|allergic|react) to (?:fr\w{3,6}nce|perfume|parfum|scent))", re.I)
CLAIMS_UPDATE_RE = re.compile(r"\b(updated|added|saved|set up|noted|changed)\b", re.I)
NONE_RE = re.compile(r"^(no|none|nope|nah|nothing|n/?a|no(?:ne)? (?:that i know(?: of)?|really)|i don'?t(?: have any)?|"
                     r"not really|no(?:,)? i don'?t|no skin (?:conditions?|issues?|problems?)|no allerg\w*)$", re.I)
SKIP_RE = re.compile(r"^(skip|pass|next|don'?t want to say|prefer not to say|rather not say)$", re.I)
YES_RE = re.compile(r"^(y|yes|yeah|yea|yep|yup|sure|ok|okay|please|of course|definitely|absolutely|why not|go ahead)\b", re.I)
NO_START_RE = re.compile(r"^(n|no|nope|nah|no thanks|don'?t|do not|not needed|no need)\b", re.I)
UNSURE_RE = re.compile(r"(not sure|unsure|don'?t know|idk|no idea|unknown)", re.I)
# safe defaults for skipped questions: no answer never means fewer checks
SKIP_DEFAULT = {"allergies": {"allergies": []}, "severity": {"allergy_severity": "unknown"},
                "skin_check": {"check_skin_for_food_allergens": True}, "conditions": {"conditions": []}}


NEG_RE = re.compile(r"\b(no|none|nope|don'?t|do not|never|nothing|n/a|haven'?t|without)\b", re.I)


FILLER = {"i", "im", "i'm", "am", "allergic", "allergy", "allergies", "intolerant", "intolerance", "to", "have", "a",
          "an", "my", "severe", "severely", "mild", "really", "very", "cant", "can't", "cannot", "eat", "and", "or", "also",
          "too", "oh", "yes", "yeah", "sensitive", "react", "reaction", "reactions", "bad", "pretty", "serious", "it's",
          "its", "it", "is", "but", "with", "of", "the", "get", "from", "me", "makes", "make", "sick", "hey", "hi", "so",
          "honestly", "think", "just", "some", "any", "things", "stuff", "foods", "food", "like", "that", "all", "kinds",
          "type", "types", "only", "please", "thanks", "sure", "okay", "ok", "well", "um", "uh", "hmm", "actually"}
# whole-family words (checked before the KB, so "milk" means all milk, not one milk ingredient)
FAMILY_WORDS = {"tree nut": "tree_nut:all", "tree nuts": "tree_nut:all", "nut": "tree_nut:all", "nuts": "tree_nut:all",
                "nut oil": "tree_nut:all", "nut oils": "tree_nut:all", "nutmeg": None, "milk": "milk:all", "dairy": "milk:all",
                "cow milk": "milk:all", "lactose": "milk:lactose", "gluten": "gluten", "wheat": "wheat", "egg": "egg",
                "eggs": "egg", "soy": "soy", "soya": "soy", "fish": "fish", "shellfish": "shellfish", "sesame": "sesame",
                "peanut": "peanut", "peanuts": "peanut", "coconut": "coconut", "carmine": "carmine"}
ALLERGY_TALK_RE = re.compile(r"(?i)\b(al+er\w*|intol\w*|can'?t eat|cannot eat|react\w*|sick from)\b")


def mentions_allergy(msg: str) -> bool:
    """'Allergies', 'Allegies', 'I have food alergies', 'intolerances' (typos allowed)."""
    from rapidfuzz import fuzz, process
    if ALLERGY_TALK_RE.search(msg):
        return True
    return any(process.extractOne(w, ["allergies", "allergy", "allergic", "intolerance", "intolerant"],
                                  scorer=fuzz.ratio, score_cutoff=80) for w in re.findall(r"[a-z]{5,}", msg.lower()))


def _filler(tok: str) -> bool:
    from rapidfuzz import fuzz, process
    if tok in FILLER or len(tok) <= 2:
        return True
    # misspelled filler: "alergic", "intolerent", "allergik"
    return len(tok) >= 5 and process.extractOne(tok, FILLER, scorer=fuzz.ratio, score_cutoff=82) is not None


@lru_cache(maxsize=1)
def _allergen_vocab() -> dict[str, list[str]]:
    """Every word for a food allergen: family words + KB synonyms of entries in a food-allergen family."""
    kb = get_kb()
    vocab = {w: ([t] if t else []) for w, t in FAMILY_WORDS.items()}
    for syn, ids in kb.synonyms.items():
        tags = [t for i in ids for t in kb.entries[i].tags
                if t.split(":")[0] in FAMILIES and not t.startswith(("group:", "hidden_source"))]
        if tags and len(syn) <= 30:
            vocab.setdefault(syn, [])
            vocab[syn] += [t.replace(":unspecified", ":all") for t in tags if t not in vocab[syn]]
    return vocab


def read_allergies(msg: str) -> tuple[list[str], dict[str, str], list[str]]:
    """Spell-tolerant allergy reader. Returns (tags, corrections {typed: understood}, unknown words).

    "alergic to cashws and walnts" -> tree_nut:cashew, tree_nut:walnut, with both corrections, so the
    app can say what it understood. Words that look like an allergen but are not in the knowledge
    base ("mustard") come back as unknown, so the user is told they cannot be checked yet."""
    from rapidfuzz import fuzz, process
    vocab = _allergen_vocab()
    words = list(vocab)
    text = msg.lower().replace("&", ",").replace("/", ",")
    chunks = re.split(r"[,;.!?]|\band\b|\bor\b|\bplus\b", text)
    tags: list[str] = []
    fixes: dict[str, str] = {}
    unknown: list[str] = []
    for chunk in chunks:
        toks = [t for t in re.findall(r"[a-z']+", chunk) if not _filler(t)]
        i = 0
        while i < len(toks):
            hit = None
            for n in (3, 2, 1):                    # longest phrase first: "brazil nuts", "tree nuts"
                if i + n > len(toks):
                    continue
                phrase = " ".join(toks[i:i + n])
                singular = re.sub(r"(?<=[a-z]{3})(es|s)$", "", phrase)
                for cand in (phrase, singular):
                    if cand in vocab:
                        hit = (cand, n)
                        break
                if hit:
                    break
                cutoff = 90 if len(phrase) <= 5 else 80
                best = process.extractOne(phrase, words, scorer=fuzz.ratio, score_cutoff=cutoff)
                if best:
                    hit = (best[0], n)
                    fixes[phrase] = best[0]
                    break
            if hit:
                tags += [t for t in vocab[hit[0]] if t not in tags]
                i += hit[1]
            else:
                if len(toks[i]) >= 4:
                    unknown.append(toks[i])
                i += 1
    # "milk" and "dairy" mean all of milk, which covers the narrower milk tags
    if "milk:all" in tags:
        tags = [t for t in tags if not (t.startswith("milk:") and t != "milk:all")]
    if "tree_nut:all" in tags:
        tags = [t for t in tags if not t.startswith("tree_nut:") or t == "tree_nut:all"]
    ok = valid_tags()
    return list(dict.fromkeys(t for t in tags if t in ok)), fixes, (unknown if ALLERGY_TALK_RE.search(msg) else [])


def map_allergies(msg: str) -> list[str]:
    return read_allergies(msg)[0]


SLOT_Q = [  # order matters: "check skin products for your food allergens" is the skin_check question
    ("skin_check", r"skin ?care|make-?up|cosmetic|skin products|personal care|lotion|shampoo"),
    ("severity", r"sever|mild|how bad|reactions? (?:be|are|is)"),
    ("conditions", r"eczema|dermatitis|rosacea|skin conditions?|skin issues?|skin problems?"),
    ("allergies", r"allerg|intoleran"),
]


def question_slot(reply: str) -> str | None:
    """The required slot the reply's last question is about, if any."""
    qs = [x for x in re.split(r"(?<=[.!?])\s+", reply.strip()) if x.endswith("?")]
    if not qs:
        return None
    for slot, rx in SLOT_Q:
        if re.search(rx, qs[-1], re.I):
            return slot
    return None


def describe(qa: dict) -> str:
    parts = []
    for k, v in qa.items():
        if k == "allergies":
            parts.append("allergies: " + (", ".join(pretty(t) for t in v) or "none"))
        elif k == "allergy_severity":
            parts.append(f"severity: {v}")
        elif k == "check_skin_for_food_allergens":
            parts.append("check skin products for food allergens: " + ("yes" if v else "no"))
        elif k == "conditions":
            parts.append("skin conditions: " + (", ".join(v) or "none"))
    return "; ".join(parts)


SEVERE_RE = re.compile(r"sever|serious|anaphyla|epi-?pen|life[- ]threatening|hospital|throat (?:closes|swells)", re.I)
MILD_RE = re.compile(r"\b(mild|mildly|slight|minor|not (?:that |too )?(?:bad|serious))\b", re.I)


def side_answers(msg: str, missing: list[str]) -> dict:
    """Details mentioned in passing ("cashews, it's pretty serious", "...and I get eczema"),
    whatever question was asked. Only unambiguous words count."""
    out: dict = {}
    if "severity" in missing:
        if MILD_RE.search(msg):
            out["allergy_severity"] = "mild"
        elif SEVERE_RE.search(msg):
            out["allergy_severity"] = "severe"
    if "conditions" in missing:
        found = [c for c in CONDITION_TAGS if c.replace("_", " ") in msg.lower().replace("-", " ")]
        if found:
            out["conditions"] = found
    return out


def quick_answer(slot: str, msg: str) -> dict | None:
    """Map a plain answer to the question being asked straight to update_profile arguments, so a
    'no' or 'skip' never depends on the model. Returns None when the model should interpret it."""
    m = msg.lower().strip(" .!")
    if SKIP_RE.match(m):
        return {} if slot == "allergies" else SKIP_DEFAULT[slot]
    if slot == "allergies":
        short_no = NEG_RE.search(m) and len(m.split()) <= 6 and not re.search(r"\b(but|except|only)\b", m)
        return {"allergies": []} if NONE_RE.match(m) or (short_no and not map_allergies(m)) else None
    if slot == "severity":
        for w in ("severe", "mild"):
            if w in m and len(m.split()) <= 6:
                return {"allergy_severity": w}
        if SEVERE_RE.search(m) or m in ("bad", "very bad", "really bad"):
            return {"allergy_severity": "severe"}
        return {"allergy_severity": "unknown"} if UNSURE_RE.search(m) else None
    if slot == "skin_check":
        if YES_RE.match(m):
            return {"check_skin_for_food_allergens": True}
        if NO_START_RE.match(m):
            return {"check_skin_for_food_allergens": False}
        return None
    if slot == "conditions":
        found = [c for c in CONDITION_TAGS if c.replace("_", " ") in m.replace("-", " ")]
        if found:
            return {"conditions": found}
        if (NONE_RE.match(m) or UNSURE_RE.fullmatch(m) or re.search(r"\bno (?:skin )?(?:conditions?|issues?|problems?)\b", m)
                or (NEG_RE.search(m) and not re.search(r"\b(but|except)\b", m))):
            return {"conditions": []}
        return None
    return None


class Missed(BaseModel):
    user_quote: str = Field(description="the user's exact words")
    field: Literal["allergies", "severity", "conditions", "avoid_on_skin", "looking_for"]
    term: str = Field(description="the thing itself, e.g. 'walnuts', 'severe', 'eczema', 'fragrance'")


class ProfileReview(BaseModel):
    mentioned: list[Missed] = Field(default=[], description="everything the user mentioned, one entry per item")
    doubtful: list[str] = Field(default=[], description="profile entries the user did not ask for")
    unanswered: list[str] = Field(default=[], description="the user's questions that got no answer")


def review(ob: "Onboarding") -> list[str]:
    """A second agent re-reads everything the user typed and compares it with the saved profile.

    Its suggestions are checked by code before anything changes: a missed item is applied only if
    the quote really is in the user's messages and the term maps to the knowledge base, and only by
    ADDING (include more, not less). Doubtful entries are never removed automatically; they are
    shown to the user to decide. Returns lines to show the user."""
    if not ob.user_msgs:
        return []
    user = ("User messages:\n" + "\n".join(f"- {m}" for m in ob.user_msgs) +
            "\n\nSaved profile:\n" + summary_text(ob.profile))
    try:
        rv = llm.structured(llm.get_text_llm(), ProfileReview, [("system", prompts.PROFILE_REVIEWER), ("user", user)],
                            ob.log, "profile_reviewer")
    except Exception:
        return []
    said = " ".join(ob.user_msgs).lower()
    lines: list[str] = []
    junk = {"yes", "no", "none", "nothing", "n/a", "not sure", "unknown", "skip", "ok", "okay"}
    for m in rv.mentioned:                            # code decides what is actually missing
        q = m.user_quote.strip().strip('"').lower()
        term = m.term.strip().lower()
        # the quote must be the user's words, and the term must be in the quote (not invented)
        if not q or q not in said or term in junk or len(term) < 3 or term.split()[0][:4] not in q:
            continue
        upd: dict = {}
        if m.field == "allergies":
            tags = [t for t in read_allergies(term)[0] if t not in ob.profile.allergies]
            if tags:
                upd = {"allergies": ob.profile.allergies + tags}
        elif m.field == "severity":
            sev = side_answers(q, ["severity"]).get("allergy_severity")
            if sev and sev != ob.profile.allergy_severity and ob.profile.allergy_severity != "severe":
                upd = {"allergy_severity": sev}
        elif m.field == "conditions":
            new = [c for c in side_answers(q, ["conditions"]).get("conditions", []) if c not in ob.profile.conditions]
            if new:
                upd = {"conditions": ob.profile.conditions + new}
        elif m.field == "avoid_on_skin":
            if FRAGRANCE_FREE_RE.search(q) or re.search(r"fr\w{3,6}nce|perfume|parfum|scent", term):
                if "fragrance" not in ob.profile.sensitivities:
                    upd = {"looking_for": ["fragrance-free"]}
            else:
                # exact knowledge-base match only (no fuzzy search: "no" must never become "dyes")
                kb = get_kb()
                from ingrediwise.kb.load_kb import norm
                fams = {t.split(":")[0] for i in kb.ids_for(norm(term)) for t in kb.entries[i].tags} & SKIN_AVOID
                fams |= {f for f in SKIN_AVOID if term.rstrip("s") == f.replace("_", " ").rstrip("s")}
                new = sorted(fams - set(ob.profile.sensitivities))
                if new:
                    upd = {"sensitivities": ob.profile.sensitivities + new}
        if upd:
            before = ob.profile.model_dump_json()
            ob.last_user = CODE_ANSWER
            ob.update.invoke(upd)
            if ob.profile.model_dump_json() != before:
                lines.append(f'(Reviewer: you said "{m.user_quote.strip()}", so I added {m.term}.)')
    # only question real entries (an allergy, condition or avoid item) whose words the user never typed;
    # defaults like "severity: unknown" or "none" are what the user chose, not doubtful
    said_tags = set(read_allergies(", ".join(ob.user_msgs))[0])   # what the user's words mean ("nut" -> tree nuts)
    entries = [(pretty(t), t) for t in ob.profile.allergies + ob.profile.sensitivities] + [(c, c) for c in ob.profile.conditions]
    for d in rv.doubtful[:3]:
        hit = [(e, t) for e, t in entries if e.split(" (")[0].lower() in d.lower()]
        if not hit or any(t in said_tags or e.split(" (")[0].lower().split()[0][:5] in said for e, t in hit):
            continue
        lines.append(f"(Reviewer: please double-check \"{d}\". Tell me to remove it if it's wrong.)")
    for u in rv.unanswered[:2]:
        if u.strip().lower() in said:
            ob.messages.append(("user", f"[Note from the app: this earlier question was not answered: \"{u}\". "
                                        f"Answer it briefly.]"))
            ans = ob.send(f"(Please answer my earlier question: {u})")
            lines.append(ans)
    return lines


# Ambiguous words: ask instead of guessing. (pattern, question, [(answer pattern, update, label)])
CLARIFY = [
    (re.compile(r"(?i)\btree[- ]?oils?\b"),
     "By \"tree oil\", do you mean tea tree oil (used in skincare), or oils from tree nuts like almond or walnut oil? "
     "(You can say both.)",
     [(re.compile(r"(?i)tea|skin|both"), {"sensitivities": ["fragrance:essential_oil"]},
       "avoid tea tree oil on skin (saved as fragrance and essential oils, which covers it)"),
      (re.compile(r"(?i)nut|almond|walnut|both"), {"allergies": ["tree_nut:all"]}, "tree nuts, including nut oils")]),
]
SHOW_RE = re.compile(r"(?i)^\s*(show|see|view|fetch|display|print|check|what'?s)?\s*(my\s+)?(pro\w{2,6}|summ\w{2,6}|show)\s*$")


WANT_TREE_OIL = [("want", None, None)]          # marker: a pending "tree oil" question where the user WANTS it
WANT_RE = re.compile(r"(?i)\b(want|wants|like|love|prefer|looking for|look for|need|use|using|with|contain|include|has)\b")
AVOID_WORDS_RE = re.compile(r"(?i)avoid|allerg|react|without|free|itch|irritat|sensitiv|rash|break ?out|burn|\bno\b|\bnot\b|don'?t")


def wants_it(msg: str) -> bool:
    """'I want tree oil in my skin products' -> True; 'tree oil makes me itch' -> False."""
    return bool(WANT_RE.search(msg)) and not AVOID_WORDS_RE.search(msg)


def want_tea_tree(ob: "Onboarding") -> list[str]:
    """User wants tea tree oil: highlight it by name (code sets it, bypassing the avoid-family guard,
    because the user asked for this exact ingredient)."""
    p = ob.profile
    p.wanted_ids = list(dict.fromkeys(p.wanted_ids + ["tea_tree_oil"]))
    out = ["Saved: you look for tea tree oil in skin products. Scans will point it out when it's listed."]
    if any(t.startswith("fragrance") for t in p.sensitivities) or any(
            "fragrance" in CONDITION_TAGS.get(c, []) for c in p.conditions):
        out.append("Heads up: your profile also avoids fragrance and essential oils, which includes tea tree oil, "
                   "so it will show as a caution instead. Say 'remove fragrance' if you don't want that.")
    return out


REMOVE_RE = re.compile(r"(?i)^\s*(?:please\s+)?(?:remove|delete|drop|take (?:off|out)|get rid of|undo)\s+(.+?)[.!]?\s*$")


def remove_items(ob: "Onboarding", what: str) -> list[str]:
    """'remove fragrance', 'remove coconut', 'remove eczema': the user's explicit decision, applied by code."""
    p = ob.profile
    w = what.lower().strip()
    tags = set(read_allergies(w)[0])
    gone: list[str] = []

    def match(tag: str) -> bool:
        name = pretty(tag).lower()
        return tag in tags or name.split(" (")[0] in w or w in name or tag.split(":")[0].replace("_", " ") in w

    for field in ("allergies", "sensitivities", "looking_for", "wanted_ids"):
        keep = [t for t in getattr(p, field) if not match(t)]
        gone += [pretty(t) for t in getattr(p, field) if match(t)]
        setattr(p, field, keep)
    if any(t.startswith("fragrance") for t in tags) or "fragrance" in w:
        p.looking_for = [t for t in p.looking_for if t != "fragrance_free"]
    conds = [c for c in p.conditions if c.replace("_", " ") in w]
    p.conditions = [c for c in p.conditions if c not in conds]
    gone += [c.replace("_", " ") for c in conds]
    p.allergy_kind = {k: v for k, v in p.allergy_kind.items() if k in p.allergies}
    return list(dict.fromkeys(gone))


def apply_clarification(ob: "Onboarding", options, msg: str) -> list[str]:
    done = []
    for rx, upd, label in options:
        if rx.search(msg):
            cur = {k: getattr(ob.profile, k) for k in upd}
            ob.last_user = CODE_ANSWER
            ob.update.invoke({k: list(dict.fromkeys(cur[k] + v)) for k, v in upd.items()})
            done.append(label)
    return done


def chat(ask: Callable[[str], str], say: Callable[[str], None]) -> Profile | None:
    """Terminal loop. Returns the confirmed profile, or None if the user quits.

    The model leads the conversation in its own words. Code only keeps it honest:
    - a plain answer ("no", "not sure", "skip") to the question just asked is saved by code, and the
      model is told so, so a forgotten tool call can never make it ask the same thing again;
    - an answer only counts for the question it answers (the model's last question decides which);
    - if the model asks about something already answered, or makes no progress twice, code asks the
      next missing question itself;
    - the summary comes from code, and nothing is saved until the user says yes."""
    ob = Onboarding()
    say("(Chat naturally. Type 'skip' to skip a question, or 'quit' to leave without saving.)")
    reply = last_reply = ob.send("Hi")
    say(reply)
    asking = ob.asking = question_slot(reply) or "allergies"
    stuck = 0
    clarify = None                      # options of a pending clarifying question

    def show_summary_now():
        ob.summary_shown = True
        say("\nHere's your profile so far:\n" + summary_text(ob.profile) +
            "\n\nSay 'yes' to save it, or just tell me what to add or change.")

    while True:
        try:
            msg = ask("you> ").strip()
        except (EOFError, KeyboardInterrupt):    # Ctrl-D / Ctrl-C: leave without saving
            return None
        if not msg:
            continue
        low = msg.lower().strip(" .!")
        if low in {"quit", "exit", ":q"}:
            return None
        if ob.summary_shown and low in {"yes", "y", "confirm", "looks good", "correct", "save", "yes save"}:
            ob.profile.confirmed_by_user = True
            return ob.profile

        if SHOW_RE.match(msg):          # "show profile", "show proifle", "summary"
            if ob.missing():
                say("Here's what I have so far:\n" + summary_text(ob.profile))
                say(ob.QUESTIONS[ob.missing()[0]])
            else:
                show_summary_now()
            continue
        if (rm := REMOVE_RE.match(msg)) and not ob.missing():
            gone = remove_items(ob, rm.group(1))
            say(("Removed: " + ", ".join(gone) + ".") if gone else
                f"I couldn't find \"{rm.group(1)}\" in your profile.")
            show_summary_now()
            continue
        if clarify is WANT_TREE_OIL:
            clarify = None
            lines = []
            if re.search(r"(?i)tea|skin|both", msg):
                lines += want_tea_tree(ob)
            if re.search(r"(?i)nut|almond|walnut|both", msg):
                lines.append("Oils from tree nuts are allergens, so I can't add them as something you look for. "
                             "If you're not allergic to tree nuts, scans simply won't warn you about them.")
            if lines:
                for line in lines:
                    say(line)
                if not ob.missing():
                    show_summary_now()
                continue
        if clarify is not None:
            done = apply_clarification(ob, clarify, msg)
            clarify = None
            if done:
                say("Saved: " + "; ".join(done) + ".")
                if not ob.missing():
                    show_summary_now()
                else:
                    say(ob.QUESTIONS[ob.missing()[0]])
                continue
        if "allergies" in ob.missing() and UNSURE_RE.search(msg) and not read_allergies(msg)[0]:
            # "not sure" about allergies: explain the choices instead of guessing either way
            say("No problem. If you've never been told you have a food allergy and haven't reacted to a food, "
                "you can say 'none' (you can add one later). If certain foods have given you symptoms like "
                "itching, swelling or stomach trouble, tell me which ones and I'll watch for them. "
                "For a proper answer, an allergist can test you.")
            say("So, any foods you'd like me to watch for? (or 'none')")
            asking = "allergies"
            continue
        wants = wants_it(msg)
        hit = next((c for c in CLARIFY if c[0].search(msg) and not re.search(r"(?i)tea\s*tree|nut", msg)), None)
        if hit:
            clarify = WANT_TREE_OIL if wants else hit[2]
            say(hit[1])
            continue
        if re.search(r"(?i)tea\s*tree", msg):
            for line in (want_tea_tree(ob) if wants else
                         ["Saved: " + "; ".join(apply_clarification(ob, CLARIFY[0][2][:1], "tea")) + "."]):
                say(line)
            if not ob.missing():
                show_summary_now()
            continue

        before = ob.profile.model_dump_json()
        missing_before = ob.missing()
        recorded = []
        slot = asking if asking in missing_before else None
        if slot and (qa := quick_answer(slot, msg)) is not None:
            ob.last_user = CODE_ANSWER
            ob.update.invoke(qa or {"allergies": ob.profile.allergies})
            recorded.append(describe(qa) or "the user skipped this question")
        tags, fixes, unknown = read_allergies(msg) if not NEG_RE.search(msg) else ([], {}, [])
        new = [t for t in tags if t not in ob.profile.allergies]
        if new:
            # spell-tolerant: "alergic to cashws" -> cashew; later "oh and walnuts too" adds walnut
            ob.last_user = CODE_ANSWER
            ob.update.invoke({"allergies": ob.profile.allergies + new})
            recorded.append(describe({"allergies": new}) + " (added)")
        if "tree_nut:all" in new and re.search(r"(?i)\bnuts?\b", msg) and not re.search(r"(?i)tree ?nuts?|peanut", msg):
            say("(I saved 'nuts' as tree nuts. Peanuts are a separate allergy: tell me if you react to peanuts too.)")
        if fixes and new:
            say("(I read " + ", ".join(f'"{k}" as {v}' for k, v in fixes.items()) + ". Tell me if that's wrong.)")
        if unknown:
            ob.last_user = CODE_ANSWER
            ob.update.invoke({"unmapped": unknown})
            say(f"(I don't have {', '.join(unknown)} in my ingredient list yet, so I can't check products for "
                f"{'it' if len(unknown) == 1 else 'them'}. I've saved it as a note. Please keep checking labels yourself.)")
            recorded.append(f"not in the knowledge base, saved as a note: {', '.join(unknown)}")
        if extra := side_answers(msg, ob.missing()):
            ob.last_user = CODE_ANSWER
            ob.update.invoke(extra)
            recorded.append(describe(extra))
        if FRAGRANCE_FREE_RE.search(msg):
            ob.update.invoke({"looking_for": ["fragrance-free"]})
            recorded.append("avoid fragrance on skin (fragrance-free products)")

        ob.asking = asking if asking in missing_before else None
        reply = ob.send(msg, "; ".join(recorded) or None)
        changed = ob.profile.model_dump_json() != before
        miss = ob.missing()
        stuck = stuck + 1 if miss and miss == missing_before else 0

        repeated = reply.strip() == last_reply.strip()
        last_reply = reply
        if miss:
            asking = question_slot(reply)
            if "allergies" in miss and not tags and mentions_allergy(msg) and not NEG_RE.search(msg):
                # "Allergies" / "I have food allergies": that means yes, so ask which foods
                asking = "allergies"
                say("Got it. " + ob.QUESTIONS["allergies"])
                continue
            if repeated:
                # the small model sometimes repeats itself word for word: rephrase instead
                asking = miss[0]
                say("Sorry, let me ask that more clearly. " + ob.QUESTIONS[asking] + "  (Or type 'skip'.)")
            elif asking not in miss or stuck >= 2:
                # the model repeated an answered question, asked none, or is going in circles:
                # keep its reply, drop its question, and ask the next missing one
                kept = " ".join(x for x in re.split(r"(?<=[.!?])\s+", reply.strip()) if x and not x.endswith("?"))
                if kept:
                    say(kept)
                asking = miss[0]
                say(ob.QUESTIONS[asking] + ("  (A short answer works, or type 'skip'.)" if stuck >= 2 else ""))
            else:
                say(reply)
            continue

        if repeated and ob.summary_shown:
            show_summary_now()
            continue
        if not changed and CLAIMS_UPDATE_RE.search(reply) and ob.summary_shown:
            reply += ("\n(Note: nothing in your profile actually changed. Could you say it another way, "
                      "e.g. 'add fragrance to things I avoid'?)")
        # drop any summary the model wrote itself; the app shows the real one
        reply = "\n".join(l for l in reply.splitlines() if not re.match(r"\s*([-*]|\d+\.)\s", l)).strip()
        if reply:
            say(reply)
        asking = None
        if changed or not ob.summary_shown:
            for line in review(ob):
                say(line)
            show_summary_now()
