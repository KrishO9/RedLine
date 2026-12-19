"""Scores real calls from Bolna's own logs: stray sounds, repeats, fillers, reply time, language flips, cost.
Usage: call_report.py            every real call in the current database
       call_report.py FILE ...   saved logs. Full logs are kept in data/logs (private)."""
import difflib, json, os, re, sqlite3, sys
from datetime import datetime
HERE = os.path.dirname(os.path.abspath(__file__))
SHORT_OK = {"thanks", "sorry", "stop", "today", "tomorrow", "wait", "right", "correct", "आज", "कल", "रुको", "yes", "no", "yeah", "yep", "ok", "okay", "sure", "bye", "hi", "hello", "haan", "ha", "han", "nahi", "ji", "one", "two", "three", "हाँ", "हां", "जी", "नहीं", "ना", "बाय", "ठीक", "सही", "एक", "दो"}

def sentences(text): return [s.strip() for s in re.split(r"(?<=[.?!।])\s+", text) if len(s.split()) >= 4]

def score(log):
    t = lambda x: datetime.fromisoformat(x["created_at"][:26]).timestamp()
    heard = [x for x in log if x["component"] == "transcriber" and x["type"] == "response" and (x["data"] or "").strip()]
    said = [x for x in log if x["component"] == "synthesizer" and x["type"] == "response" and (x["data"] or "").strip()]
    stray = [x["data"] for x in heard if len(w := re.findall(r"\w[\w\u0900-\u097F]*", x["data"].lower())) < 2 and not set(w) & SHORT_OK and not re.search(r"\d{2}", x["data"])]
    waits = []
    for i, x in enumerate(heard):
        end = t(heard[i + 1]) if i + 1 < len(heard) else float("inf")
        nxt = next((t(y) for y in said if t(x) < t(y) < end), None)
        if nxt: waits.append(nxt - t(x))
    seen, repeats = [], []
    for s in sentences(" ".join(x["data"].strip() for x in said)):
        if any(difflib.SequenceMatcher(None, s.lower(), o.lower()).ratio() > 0.88 for o in seen): repeats.append(s)
        seen.append(s)
    fill = sum(x["data"].strip() in ("Got it.", "जी।", "Okay.") for x in said)
    flips = [x["data"] for x in log if x["component"] == "llm_language_switch" and str(x["data"]).startswith("switched")]
    waits.sort()
    return {"heard": len(heard), "stray": stray, "repeats": repeats, "fillers": fill, "flips": [f.split(" (")[0] for f in flips],
            "wait_typical": round(waits[len(waits) // 2], 2) if waits else None, "wait_worst": round(waits[-1], 2) if waits else None}

def show(name, d):
    ex, s = d["exec"], score(d["log"]["data"])
    print(f"\n{name}: {ex.get('conversation_duration') or 0:.0f} s, cost {ex.get('total_cost') or 0}, ended by {(ex.get('telephony_data') or {}).get('hangup_by')}")
    print(f"  stray sounds {len(s['stray'])} of {s['heard']} {s['stray'] or ''}\n  reply starts after {s['wait_typical']} s, worst {s['wait_worst']} s | fillers {s['fillers']} | language {s['flips'] or 'no change'}")
    for r in s["repeats"]: print("  repeated:", r)

if __name__ == "__main__":
    if len(sys.argv) > 1:
        for f in sys.argv[1:]: show(os.path.basename(f), json.load(open(f)))
    else:
        import bolna
        os.makedirs(os.path.join(HERE, "data", "logs"), exist_ok=True)
        for i, role, x in sqlite3.connect(os.path.join(HERE, "data", "ek.db")).execute("SELECT id, role, execution_id FROM calls WHERE execution_id IS NOT NULL AND ended IS NOT NULL ORDER BY id"):
            p = os.path.join(HERE, "data", "logs", x + ".json")
            if not os.path.exists(p):
                d = {"role": role, "exec": bolna.api("GET", "/executions/" + x)[1], "log": bolna.api("GET", f"/executions/{x}/log")[1]}
                if not isinstance(d["log"], dict) or not d["log"].get("data"): print(f"\n{i} {role}: no log yet"); continue
                json.dump(d, open(p, "w"), ensure_ascii=False)
            show(f"{i} {role}", json.load(open(p)))
