"""Turn a real intake call into a permanent test. Removes the caller's name. Usage: save_call.py CALL_ID short-name"""
import json, os, sqlite3, sys
HERE = os.path.dirname(os.path.abspath(__file__))
def save(call_id, name, db=os.path.join(HERE, "data", "ek.db"), expect=None, why="Check this file: 'expect' is what the case should hold after the call."):
    d = sqlite3.connect(db); d.row_factory = sqlite3.Row; k = d.execute("SELECT * FROM calls WHERE id=?", (call_id,)).fetchone()
    if k["role"] != "intake": sys.exit("Only intake calls can be replayed for now.")
    tools = []
    for r in d.execute("SELECT data FROM events WHERE call_id=? AND actor='agent' ORDER BY id", (call_id,)):
        x = json.loads(r["data"]); s = x["sent"]
        if s.get("contact_name", "unknown").lower() != "unknown": s["contact_name"] = "Asha"
        tools.append({"tool": x["tool"], "sent": s})
    c = d.execute("SELECT * FROM cases WHERE id=?", (k["case_id"],)).fetchone()
    out = {"why": why, "at": k["created"], "tools": tools, "expect": expect or {x: c[x] for x in ("blood_group", "component", "units", "confirmed")}}
    path = os.path.join(HERE, "tests", "real_calls", name + ".json"); json.dump(out, open(path, "w"), indent=1, ensure_ascii=False); print("Saved", path)
if __name__ == "__main__": save(int(sys.argv[1]), sys.argv[2])
