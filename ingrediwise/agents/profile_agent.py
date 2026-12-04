"""Chat onboarding (terminal). The agent maps the user's words to KB tags with kb_search and
fills a Profile via update_profile. Code validates every tag against the KB; nothing is saved
until the user confirms the summary, and the chat text itself is never stored."""
from __future__ import annotations

import json
import re
from typing import Any, Callable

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
        "Allergies:    " + (", ".join(f"{pretty(a)}{'' if k == 'allergy' else f' ({k})'}" for a, k in kinds.items()) or "none"),
        f"Severity:     {p.allergy_severity}" if p.allergies else None,
        f"Also check skin products for food allergens: {'yes' if p.check_skin_for_food_allergens else 'no'}" if p.allergies else None,
        "Skin conditions: " + (", ".join(c.replace("_", " ") for c in p.conditions) or "none"),
        "Avoid on skin: " + (", ".join(pretty(s) for s in p.sensitivities) or "nothing extra"),
        f"Skin type:    {p.skin_type}" if p.skin_type else None,
        "Looking for:  " + ", ".join(pretty(x) for x in p.looking_for) if p.looking_for else None,
        "Couldn't map (kept in your words): " + ", ".join(p.unmapped) if p.unmapped else None,
    ]
    return "\n".join(x for x in lines if x)


class Onboarding:
    def __init__(self):
        self.profile = Profile()
        self.summary_shown = False
        self.log: list[LogEntry] = []
        self.rejected: list[str] = []
        self.answered: set[str] = set()      # required slots the user has answered (even with "none")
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
                self.answered.add("severity")
            if check_skin_for_food_allergens is not None:
                p.check_skin_for_food_allergens = str(check_skin_for_food_allergens).lower() not in ("false", "no", "0")
                self.answered.add("skin_check")
            if conditions is not None:
                cs = [c.lower().replace(" ", "_") for c in _as_list(conditions)]
                p.conditions = [c for c in cs if c in CONDITION_TAGS]
                bad += [c for c in cs if c not in CONDITION_TAGS and c not in ("none", "no")]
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

    def agent_called(self, name: str, last_n: int = 8) -> bool:
        return any(name == c["name"] for m in self.messages[-last_n:] for c in (getattr(m, "tool_calls", None) or []))

    def missing(self) -> list[str]:
        need = ["allergies", "conditions"]
        if self.profile.allergies:
            need[1:1] = ["severity", "skin_check"]
        return [n for n in need if n not in self.answered]

    QUESTIONS = {
        "allergies": "Do you have any food allergies or intolerances? (or none)",
        "severity": "How severe are your allergic reactions: mild, severe, or not sure?",
        "skin_check": "Should I also check skincare and makeup for your food allergens (e.g. almond oil)? yes/no",
        "conditions": "Do you have a skin condition like eczema, contact dermatitis or rosacea? (or none)",
    }

    def state_note(self) -> str:
        """Context for the model (not shown to the user, not stored): what is still missing."""
        miss = self.missing()
        if miss:
            return (f"Note from the app: still missing {', '.join(miss)}. Save what the user just said, answer any "
                    f"question they asked, then ask ONE question about {miss[0]}. Do not ask them to confirm yet.")
        return ("Note from the app: required answers are complete. Answer any question, offer the optional "
                "questions once (sensitivities, skin type, ingredients they look for), then call show_summary.")

    def send(self, text: str) -> str:
        import time
        t = time.perf_counter()
        before = len(self.messages)
        note = self.state_note()
        out = self.agent.invoke({"messages": self.messages + [("user", f"{text}\n\n[{note}]")]},
                                {"recursion_limit": config.GRAPH_RECURSION_LIMIT})
        self.messages = out["messages"]
        llm.log_messages(self.log, "profile_agent", self.messages[before:], t)
        return self.messages[-1].content


FRAGRANCE_FREE_RE = re.compile(
    # tolerant of typos such as "fragnance" / "fragrence"
    r"\b(fr\w{3,6}nce[- ]?free|non[- ]?fr\w{3,6}nce|no (?:added )?(?:fr\w{3,6}nce|perfume|scent)s?|unscented|"
    r"without (?:fr\w{3,6}nce|perfume|scent)|avoid (?:fr\w{3,6}nce|perfume|scent)s?|scent[- ]?free|perfume[- ]?free)", re.I)
CLAIMS_UPDATE_RE = re.compile(r"\b(updated|added|saved|set up|noted|changed)\b", re.I)


def chat(ask: Callable[[str], str], say: Callable[[str], None]) -> Profile | None:
    """Terminal loop. Returns the confirmed profile, or None if the user quits.

    Code keeps the conversation honest: it asks the next required question if the model forgets,
    applies clear fragrance-free requests itself, says so when the model claims a change that did
    not happen, shows the summary once required answers are in, and saves only after 'yes'."""
    ob = Onboarding()
    say(ob.send("Hi! I'd like to set up my profile."))
    while True:
        msg = ask("you> ").strip()
        if not msg:
            continue
        low = msg.lower().strip(" .!")
        if low in {"quit", "exit", ":q"}:
            return None
        if ob.summary_shown and low in {"yes", "y", "confirm", "looks good", "correct", "save"}:
            ob.profile.confirmed_by_user = True
            return ob.profile
        if low in {"summary", "done", "show summary"}:
            if ob.missing():
                say(f"Almost there. {ob.QUESTIONS[ob.missing()[0]]}")
                continue
        else:
            before = ob.profile.model_dump_json()
            if FRAGRANCE_FREE_RE.search(msg):   # unambiguous request: apply it in code, tell the model
                ob.update.invoke({"looking_for": ["fragrance-free"]})
            reply = ob.send(msg)
            changed = ob.profile.model_dump_json() != before
            if not changed and CLAIMS_UPDATE_RE.search(reply) and not ob.missing() and ob.summary_shown:
                reply += ("\n(Note: nothing in your profile actually changed. Could you say the change another way, "
                          "e.g. 'add fragrance to things I avoid'?)")
            say(reply)
            if ob.missing():
                if "?" not in reply:            # the model forgot to ask: code asks the next question
                    say(ob.QUESTIONS[ob.missing()[0]])
                continue
            if ob.summary_shown and not changed:
                continue
        ob.summary_shown = True
        say("\nHere's your profile:\n" + summary_text(ob.profile) +
            "\n\nType 'yes' to save it, or tell me what to change (you can also add things to avoid on skin, "
            "your skin type, or ingredients you look for).")
