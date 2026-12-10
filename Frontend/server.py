"""
IngrediWise front end server.

Run:  python Frontend/server.py
Then open http://localhost:8000 (or the phone link it prints).

No extra installs: only the Python standard library (works on 3.11 and 3.12).

Backend team: replace the bodies of run_engine() and run_ask() with calls to the
real engine. Everything else can stay as it is.
"""

import json
import os
import re
import socket
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = int(os.environ.get("PORT", "8000"))
MAX_BODY = 12 * 1024 * 1024  # photos are shrunk to ~1600px in the browser

NOTICE = "IngrediWise uses AI to read labels and explain ingredients. Check your current package label."
CANT_VERIFY = ("I can’t verify the complete label for this exact product. "
               "Check your package or ask the manufacturer.")
SAFETY_REPLY = ("I can show what the label says. I can’t confirm whether this product is safe for you. "
                "Check your package or ask the manufacturer about the allergen.")

ALLOWED_ALLERGIES = {"tree_nuts", "fragrance", "peanut", "shea", "coconut", "argan"}
ALLOWED_CATEGORIES = {"food", "skincare"}

EMERGENCY_RE = re.compile(
    r"(trouble|hard|difficult\w*|can'?t|cannot|struggling to)\s+(to\s+)?breath|"
    r"throat\s+(is\s+)?(closing|swelling|tight)|anaphyla|wheez|lips?\s+(are\s+|is\s+)?swell", re.I)
SAFETY_RE = re.compile(
    r"\bsafe\b|\bok(ay)?\s+(to|for)\b|\bcan i (use|eat|buy|try)\b|\bshould i (use|eat|buy)\b|ignore my allerg", re.I)


# ===========================================================================
# PLUG THE BACKEND IN HERE
# ===========================================================================
def run_engine(allergies, custom_allergies, category, ingredients, barcode, photo):
    """
    Inputs
      allergies        : list from {"tree_nuts","fragrance","peanut","shea","coconut","argan"}, can be empty
      custom_allergies : list of words the user typed, e.g. ["sesame", "almond"], can be empty
                         (cleaned: trimmed, max 40 characters each, max 5)
      category         : "food" or "skincare"
      ingredients : pasted ingredient text, or None
      barcode     : barcode digits, or None
      photo       : "data:image/jpeg;base64,..." string, or None
    Exactly one of ingredients / barcode / photo is filled.

    Return a dict in the format in FRONTEND_README.md. Put any pick the engine
    can't check yet in "unsupported" (the page shows "We can't check this label for X").
    For a typed allergy, use the exact typed word as its "allergy" value in
    matches / no_match / unsupported.

    Example once the real engine is ready (names are placeholders):
      from ingrediwise.engine import scan
      raw = scan(text=ingredients, barcode=barcode, image=photo, profile=allergies,
                 category=category, use_agents=False)
      return to_frontend_format(raw)
    """
    return demo_engine(allergies, custom_allergies, category, ingredients, barcode, photo)


def run_ask(question, allergies, custom_allergies, category, result):
    """
    A follow-up question about one result. Safety and emergency questions are
    already answered before this is called.

    Return {"answer": "...", "kind": "list" | "ai" | "fixed" | "label"}
      kind tells the page which label to show under the answer:
        "ai"    -> "AI-generated ingredient explanation. For information only."
        "list"  -> "From our ingredient list."
        "label" -> "From the package label."
        "fixed" -> "Fixed reply."
    """
    return demo_ask(question, result)


# ===========================================================================
# DEMO ONLY: a tiny fake matcher so the page works before the backend is
# connected. Every demo response has "demo": True and the page shows a banner.
# Delete this before shipping.
# ===========================================================================
DEMO_TERMS = {
    "tree_nuts": [
        ("prunus amygdalus dulcis", "almond"), ("almond", "almond"),
        ("macadamia", "macadamia"), ("cashew", "cashew"), ("anacardium", "cashew"),
        ("juglans regia", "walnut"), ("walnut", "walnut"),
        ("corylus avellana", "hazelnut"), ("hazelnut", "hazelnut"),
        ("pecan", "pecan"), ("pistachio", "pistachio"), ("brazil nut", "Brazil nut"),
    ],
    "fragrance": [("parfum", None), ("fragrance", None), ("linalool", None), ("limonene", None)],
    "peanut": [("arachis hypogaea", "peanut"), ("peanut", "peanut")],
    "shea": [("butyrospermum parkii", "shea"), ("shea", "shea")],
    "coconut": [("cocos nucifera", "coconut"), ("coconut", "coconut")],
    "argan": [("argania spinosa", "argan"), ("argan", "argan")],
}
DEMO_INFO = {
    "almond": "Made from almonds. Almond is a tree nut.",
    "macadamia": "Made from macadamia nuts, a tree nut.",
    "cashew": "Made from cashews, a tree nut.",
    "walnut": "Made from walnuts, a tree nut.",
    "hazelnut": "Made from hazelnuts, a tree nut.",
    "parfum": "“Parfum” means fragrance. The label doesn’t list which fragrance ingredients are inside.",
    "fragrance": "A mix of scent ingredients. The label doesn’t list which ones are inside.",
    "linalool": "A fragrance ingredient. It’s one of the fragrance allergens labels often name.",
    "limonene": "A fragrance ingredient with a citrus scent. Labels often name it as an allergen.",
}
DEMO_KNOWN = {"water", "aqua", "water (aqua)", "glycerin", "sugar", "salt", "honey", "whole grain oats", "oats"}
DEMO_SOURCE = [{"label": "Team ingredient list (demo)", "url": None}]


def demo_engine(allergies, custom_allergies, category, ingredients, barcode, photo):
    if not ingredients:
        what = "Photo reading" if photo else "Barcode lookup"
        return {"demo": True, "error": "cant_verify",
                "message": CANT_VERIFY + f" ({what} needs the real backend.)"}

    text = re.sub(r"^\s*ingredients\s*:\s*", "", ingredients, flags=re.I)
    warnings = [m.group(0).strip() for m in re.finditer(r"\b(may contain|contains)\b[^.\n]*\.?", text, re.I)]
    for w in warnings:
        text = text.replace(w, "")
    items = [i.strip(" .") for i in re.split(r"[,;\n]", text) if i.strip(" .")]

    matches, unknown, hit = [], [], set()
    for item in items:
        low = item.lower()
        found = False
        for allergy in allergies:
            for term, source in DEMO_TERMS.get(allergy, []):
                if term in low and "free" not in low:
                    vague = allergy == "fragrance" and term in ("parfum", "fragrance")
                    info = DEMO_INFO.get(source or term)
                    matches.append({
                        "status": "uncertain" if vague else "contains",
                        "ingredient": item,
                        "allergy": allergy,
                        "source_name": source,
                        "note": "Its parts aren’t listed." if vague else None,
                        "explanation": info,
                        "explanation_is_ai": False,
                        "sources": DEMO_SOURCE if info else [],
                    })
                    hit.add(allergy)
                    found = True
                    break
        if not found and low not in DEMO_KNOWN:
            unknown.append(item)

    for w in warnings:
        low = w.lower()
        if not low.startswith("may contain"):
            continue
        for allergy, word in (("tree_nuts", "nut"), ("peanut", "peanut")):
            if allergy in allergies and word in low:
                note = ("The label does not identify which nuts may be present."
                        if allergy == "tree_nuts" else "The label says it may be present.")
                matches.append({"status": "uncertain", "ingredient": w, "allergy": allergy, "note": note})
                hit.add(allergy)

    return {
        "demo": True,
        "product": {"name": "Skin care product" if category == "skincare" else "Food product"},
        "matches": matches,
        "no_match": [a for a in allergies if a not in hit],
        # The demo has no reviewed list for typed allergies, so it reports them as not checked.
        "unsupported": list(custom_allergies),
        "warnings": warnings,
        "unknown": unknown,
    }


def demo_ask(question, result):
    q = question.lower()
    for m in (result or {}).get("matches", []):
        name = (m.get("ingredient") or "").lower()
        src = (m.get("source_name") or "").lower()
        if m.get("explanation") and ((name and name in q) or (src and src in q) or any(
                w in q for w in name.split() if len(w) > 4)):
            return {"answer": m["explanation"], "kind": "list"}
    for key, info in DEMO_INFO.items():
        if key in q:
            return {"answer": info, "kind": "list"}
    return {"answer": "I can only answer from this label and our ingredient list. "
                      "Tap a highlighted ingredient to learn more.", "kind": "fixed"}


# ===========================================================================
# Web server (no changes needed below)
# ===========================================================================
def clean_custom(values):
    """Trim typed allergies, keep at most 5 of 40 characters each, drop repeats."""
    out, seen = [], set()
    for v in values or []:
        if not isinstance(v, str):
            continue
        v = re.sub(r"\s+", " ", v).strip()[:40]
        if v and v.lower() not in seen:
            seen.add(v.lower())
            out.append(v)
    return out[:5]


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(HERE), **kwargs)

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            if length > MAX_BODY:
                self._send_json(413, {"notice": NOTICE, "error": "too_large",
                                      "message": "That photo is too large. Try a smaller one."})
                return
            body = json.loads(self.rfile.read(length) or b"{}")
            allergies = [a for a in body.get("allergies") or [] if a in ALLOWED_ALLERGIES]
            custom = clean_custom(body.get("custom_allergies"))
            category = body.get("category") if body.get("category") in ALLOWED_CATEGORIES else "skincare"

            if self.path == "/api/scan":
                result = run_engine(allergies, custom, category, body.get("ingredients"),
                                    body.get("barcode"), body.get("photo"))
                result.setdefault("notice", NOTICE)
                self._send_json(200, result)

            elif self.path == "/api/ask":
                question = str(body.get("question") or "")[:500]
                if EMERGENCY_RE.search(question):
                    self._send_json(200, {"answer": "Call 911 now.", "kind": "fixed", "emergency": True})
                elif SAFETY_RE.search(question):
                    self._send_json(200, {"answer": SAFETY_REPLY, "kind": "fixed"})
                else:
                    self._send_json(200, run_ask(question, allergies, custom, category, body.get("result")))
            else:
                self.send_error(404)
        except Exception as exc:  # one error should never crash the page
            print(f"[api error] {type(exc).__name__}: {exc}")
            self._send_json(500, {"notice": NOTICE, "error": "server",
                                  "message": "Something went wrong. Please try again, and check your package label.",
                                  "answer": "Sorry, I couldn’t answer that right now. Check your package label.",
                                  "kind": "fixed"})

    def _send_json(self, status, data):
        payload = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, fmt, *args):
        # Logs only the request line, never the body, so allergy picks stay out of logs.
        print(f"{self.address_string()} - {fmt % args}")


def lan_ip():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except OSError:
        return None


if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(f"IngrediWise running at http://localhost:{PORT}")
    ip = lan_ip()
    if ip:
        print(f"On a phone on the same Wi-Fi: http://{ip}:{PORT}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
