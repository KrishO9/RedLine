"""Ek Unit case engine. This code decides every next step; voice agents only talk and call the tools below."""
import json, os, random, re, secrets, sqlite3, threading, time
from datetime import datetime
from zoneinfo import ZoneInfo
import eligibility, hospitals, stock, tools

IST = ZoneInfo("Asia/Kolkata")
GROUPS = ["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"]
NAMES = {"SDP": "single donor platelets", "RDP": "random donor platelets"}
ACTIVE = ("booked", "confirmed", "arrived", "accepted", "donated", "unit_ready", "issued")
IN = "('" + "','".join(ACTIVE) + "')"
# What centre staff may do next from each booking state.
NEXT = {"booked": ["arrived", "no_show"], "confirmed": ["arrived", "no_show"], "arrived": ["accepted", "turned_away"],
        "accepted": ["donated", "turned_away"], "donated": ["unit_ready", "unit_failed"], "unit_ready": ["issued"]}
CHANGED = "change of plan"
PACE = {"demo": {"retry": 8, "followup": 15, "recheck": 600, "quiet": False}, "real": {"retry": 900, "followup": None, "recheck": 3600, "quiet": True}}

SCHEMA = f"""
CREATE TABLE IF NOT EXISTS cases(id INTEGER PRIMARY KEY, code TEXT, mode TEXT, blood_group TEXT, component TEXT, units INTEGER DEFAULT 0,
  needed_by REAL, hospital TEXT, hospital_id INTEGER, hospital_check TEXT, contact_name TEXT, contact_phone TEXT, contact_script TEXT, doctor_request TEXT, confirmed INTEGER DEFAULT 0, stock_state TEXT DEFAULT 'none',
  stock_source TEXT, stock_fetched REAL, state TEXT DEFAULT 'new', outcome TEXT, attention TEXT, blocked INTEGER DEFAULT 0, late_risk INTEGER DEFAULT 0, auto_centre INTEGER DEFAULT 0, created REAL,
  contact_dnc INTEGER DEFAULT 0, round INTEGER DEFAULT 1, round_start REAL DEFAULT 0, recheck_at REAL);
CREATE TABLE IF NOT EXISTS people(id INTEGER PRIMARY KEY, kind TEXT, name TEXT, phone TEXT, line TEXT DEFAULT 'sim', script TEXT, area TEXT, km REAL, rank INTEGER,
  blood_group TEXT, sex TEXT, age INTEGER, weight INTEGER, last_whole REAL, last_platelets REAL, opt_in INTEGER DEFAULT 1, dnc INTEGER DEFAULT 0,
  eligible_from REAL, eligible_note TEXT, never INTEGER DEFAULT 0, asked INTEGER DEFAULT 0, came INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS stock(id INTEGER PRIMARY KEY, case_id INTEGER, rank INTEGER, centre TEXT, address TEXT, phone TEXT, component TEXT, units INTEGER, updated REAL);
CREATE TABLE IF NOT EXISTS centre_replies(case_id INTEGER, centre_id INTEGER, available INTEGER, held INTEGER DEFAULT 0, hold_until REAL, hold_state TEXT, replied REAL, PRIMARY KEY(case_id, centre_id));
CREATE TABLE IF NOT EXISTS slots(id INTEGER PRIMARY KEY, case_id INTEGER, centre_id INTEGER, start REAL, call_id INTEGER, UNIQUE(centre_id, start, case_id));
CREATE TABLE IF NOT EXISTS case_donors(case_id INTEGER, donor_id INTEGER, rank INTEGER, state TEXT, why TEXT, note TEXT, checked INTEGER DEFAULT 0, answers TEXT, step_at REAL, PRIMARY KEY(case_id, donor_id));
CREATE TABLE IF NOT EXISTS bookings(id INTEGER PRIMARY KEY, case_id INTEGER, donor_id INTEGER, slot_id INTEGER, code TEXT UNIQUE, state TEXT, note TEXT, created REAL, updated REAL);
CREATE UNIQUE INDEX IF NOT EXISTS one_per_slot ON bookings(slot_id) WHERE state IN {IN};
CREATE UNIQUE INDEX IF NOT EXISTS one_per_donor ON bookings(donor_id) WHERE state IN ('booked','confirmed','arrived','accepted');
CREATE TABLE IF NOT EXISTS calls(id INTEGER PRIMARY KEY, ref TEXT UNIQUE, case_id INTEGER, role TEXT, purpose TEXT, person_id INTEGER, person_name TEXT, phone TEXT, line TEXT,
  script TEXT, booking_id INTEGER, attempt INTEGER, status TEXT, brief TEXT, outcome TEXT, transcript TEXT, summary TEXT, execution_id TEXT, cost REAL, created REAL, not_before REAL, ended REAL);
CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY, case_id INTEGER, kind TEXT, booking_id INTEGER, due REAL, state TEXT DEFAULT 'pending', UNIQUE(kind, booking_id));
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, case_id INTEGER, ts REAL, actor TEXT, text TEXT, data TEXT, call_id INTEGER);
"""

def when(ts): return datetime.fromtimestamp(ts, IST).strftime("%a %d %b, %-I:%M %p") if ts else "unknown"
def parse_time(s):
    for f in ("%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %I:%M %p"):
        try: return datetime.strptime(s.strip(), f).replace(tzinfo=IST).timestamp()
        except ValueError: pass
CLOCK = re.compile(r"\d|[०-९]|\b(one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|noon|midday)\b|एक|दो|तीन|चार|पांच|पाँच|छह|छः|छे|सात|आठ|नौ|दस|ग्यारह|बारह|डेढ़|ढाई|दोपहर", re.I)
def was_said(quote, transcript):
    """True if most words of the quote really appear in what the person said on the call."""
    said = set(re.findall(r"\w+", " ".join(l.split(":", 1)[1] for l in (transcript or "").splitlines() if l.startswith("user:")).lower()))
    q = re.findall(r"\w+", (quote or "").lower())
    return bool(q) and sum(w in said for w in q) / len(q) >= 0.6
ASKED = {"fever, cold or cough": r"fever|cough|बुखार|खांसी|खाँसी", "recent medicines": r"painkiller|aspirin|antibiotic|medicine|दवा|दवाई|पेनकिलर|एंटीबायोटिक",
         "tattoo or surgery": r"tattoo|piercing|surgery|टैटू|सर्जरी|ऑपरेशन", "dengue, malaria or typhoid": r"dengue|malaria|typhoid|डेंगू|मलेरिया|टाइफाइड"}
def not_asked(transcript):
    """Health topics the agent never actually raised on the call."""
    said = "\n".join(l for l in (transcript or "").splitlines() if not l.startswith("user:"))
    return [t for t, r in ASKED.items() if not re.search(r, said, re.I)]
def blank(v):
    v = "" if v is None else str(v).strip()
    return None if v.lower() in ("", "unknown", "none", "null", "n/a") or v.startswith("%(") else v
def norm_group(v):
    v = (blank(v) or "").upper().replace("POSITIVE", "+").replace("NEGATIVE", "-").replace("+VE", "+").replace("-VE", "-").replace("0", "O").replace(" ", "")
    return v if v in GROUPS else None

STAND_DOWN, CLOSED, WARNING = "no longer needed", "search ended", "nothing confirmed yet"
NOTICES = (STAND_DOWN, CLOSED)  # calls that still go out after a case closes
DID = {"stop_for_now": "asked to stop this call", "cancel_request": "family stopped the request", "find_hospital": "hospital looked up in the directory", "choose_hospital": "hospital matched to the directory", "save_unlisted_hospital": "hospital saved, needs checking",
       "save_request": "request details saved", "confirm_request": "request confirmed after read-back", "record_stock": "stock answer saved", "record_hold": "hold saved",
       "offer_slots": "donation times saved", "update_donor_status": "donor status saved", "save_donor_body": "age, weight and last donation saved", "save_donor_today": "health today and medicines saved", "check_eligibility": "eligibility checked against the official rules",
       "get_free_slots": "looked up free times", "book_slot": "time booked", "decline": "said no this time", "do_not_call": "will not be called again", "confirm_coming": "still coming",
       "reschedule": "booking moved", "cancel_booking": "booking cancelled", "get_case_status": "looked up the confirmed status", "acknowledge_update": "understood the update", "ask_human": "passed to a person"}

class Engine:
    def __init__(self, path, pace="demo", clock=time.time, dialer=None, stock_search=stock.search, max_calls=2, directory=None):
        self.directory = directory
        self.db = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self.migrate()
        self.lock, self.now, self.pace, self.dialer, self.stock_search, self.max_calls = threading.RLock(), clock, PACE[pace], dialer, stock_search, max_calls
        self.pace_name = pace

    def migrate(self):
        """Add columns that a newer version introduced, so a saved database keeps working."""
        new = sqlite3.connect(":memory:"); new.executescript(SCHEMA)
        for (t,) in new.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
            have = {r[1] for r in self.db.execute(f"PRAGMA table_info({t})")}
            for _, name, typ, _, default, _ in new.execute(f"PRAGMA table_info({t})"):
                if name not in have: self.db.execute(f"ALTER TABLE {t} ADD COLUMN {name} {typ}" + (f" DEFAULT {default}" if default is not None else ""))

    # --- small database helpers
    def q(self, sql, *a):
        with self.lock: return [dict(r) for r in self.db.execute(sql, a)]
    def one(self, sql, *a): return next(iter(self.q(sql, *a)), None)
    def x(self, sql, *a):
        with self.lock: return self.db.execute(sql, a).lastrowid
    def set(self, table, id, **kw): self.x(f"UPDATE {table} SET {','.join(k + '=?' for k in kw)} WHERE id=?", *kw.values(), id)
    def log(self, case_id, actor, text, data=None, call_id=None):
        self.x("INSERT INTO events(case_id,ts,actor,text,data,call_id) VALUES(?,?,?,?,?,?)", case_id, self.now(), actor, text, json.dumps(data) if data else None, call_id)
    def attention(self, c, text, blocked=False):
        if c["attention"] != text or (blocked and not c["blocked"]):
            self.set("cases", c["id"], attention=text, blocked=int(blocked or c["blocked"])); self.log(c["id"], "system", "Needs a human: " + text)
    def pause(self, c, text):
        """Nothing more to try right now. Tell a person, and try again by itself with growing gaps."""
        at = self.now() + min(self.pace["recheck"] * 2 ** (c["round"] - 1), 8 * 3600)
        self.set("cases", c["id"], recheck_at=at if at < c["needed_by"] else None)
        self.attention(c, text + (f" Trying everything again at {when(at)}." if at < c["needed_by"] else ""), True)

    def new_round(self, c, actor="system"):
        """Search stock again, ask the centres again, and give unreachable donors one more chance."""
        self.set("cases", c["id"], blocked=0, attention=None, recheck_at=None, round=c["round"] + 1, round_start=self.now(), stock_state="none")
        self.x("""UPDATE case_donors SET state='queued' WHERE case_id=? AND state='unreachable' AND
            (SELECT count(*) FROM calls WHERE calls.case_id=case_donors.case_id AND person_id=donor_id AND role='donor')<4""", c["id"])
        self.log(c["id"], actor, f"Starting search round {c['round'] + 1}: stock, centres and donors again")
        if self.one("SELECT 1 FROM case_donors WHERE case_id=?", c["id"]): self.rank_donors(c)

    def person(self, id): return self.one("SELECT * FROM people WHERE id=?", id)

    class _Tx:
        def __init__(s, e): s.e = e
        def __enter__(s): s.e.lock.acquire(); s.outer = s.e.db.in_transaction; s.outer or s.e.db.execute("BEGIN IMMEDIATE")
        def __exit__(s, t, *_):
            try:
                if not s.outer: s.e.db.execute("ROLLBACK" if t else "COMMIT")
            finally: s.e.lock.release()
    def tx(self): return self._Tx(self)

    # --- cases
    def new_case(self, contact_name, contact_phone, mode="sim", script="family", auto_centre=False):
        with self.tx():
            cid = self.x("INSERT INTO cases(mode,contact_name,contact_phone,contact_script,auto_centre,created) VALUES(?,?,?,?,?,?)", mode, contact_name, contact_phone, script, int(auto_centre), self.now())
            self.set("cases", cid, code=f"EK-{100 + cid}")
            self.log(cid, "coordinator", f"Opened a request for {contact_name}")
        return cid

    def facts(self, c):
        bs = self.q("SELECT * FROM bookings WHERE case_id=?", c["id"])
        holds = self.q("SELECT * FROM centre_replies WHERE case_id=? AND hold_state IN ('held','issued')", c["id"])
        n = lambda *s: sum(b["state"] in s for b in bs)
        return {"held": sum(h["held"] for h in holds), "issued": n("issued") + sum(h["held"] for h in holds if h["hold_state"] == "issued"),
                "ready": n("unit_ready", "issued"), "active": n(*ACTIVE), "bookings": bs}

    def live_calls(self, case_id=None, role=None):
        return [k for k in self.q("SELECT * FROM calls WHERE status IN ('queued','dialing','active')")
                if (case_id is None or k["case_id"] == case_id) and (role is None or k["role"] == role)]

    def close(self, c, outcome, why, tell_family=True):
        self.set("cases", c["id"], state="closed", outcome=outcome, attention=None, blocked=0)
        self.x("UPDATE jobs SET state='cancelled' WHERE case_id=? AND state='pending'", c["id"])
        self.x("UPDATE calls SET status='cancelled', ended=? WHERE case_id=? AND status='queued'", self.now(), c["id"])
        self.x("UPDATE case_donors SET state='released' WHERE case_id=? AND state IN ('queued','standby')", c["id"])
        if outcome != "fulfilled":
            for b in self.q("SELECT * FROM bookings WHERE case_id=? AND state IN ('booked','confirmed')", c["id"]):
                self.queue_call(c, "followup_donor", STAND_DOWN, 1, self.person(b["donor_id"]), b["id"])
            if c["confirmed"] and tell_family: self.queue_call({**c, "outcome": outcome}, "followup_family", CLOSED, 1)
            self.x("UPDATE bookings SET state='cancelled', note=?, updated=? WHERE case_id=? AND state IN ('booked','confirmed')", "case " + outcome, self.now(), c["id"])
            self.x("UPDATE centre_replies SET hold_state='released' WHERE case_id=? AND hold_state='held'", c["id"])
        self.log(c["id"], "system", f"Case closed: {why}")

    def advance(self, case_id):
        """Look at the facts and take the next step. Safe to run any number of times."""
        with self.tx():
            c = self.one("SELECT * FROM cases WHERE id=?", case_id)
            if c["state"] == "closed": return
            f, now = self.facts(c), self.now()
            if not c["confirmed"] or self.live_calls(case_id, "intake"):
                if c["contact_dnc"]: return
                n = self.q("SELECT * FROM calls WHERE case_id=? AND role='intake' AND created>=?", case_id, c["round_start"])
                if not self.live_calls(case_id, "intake") and not c["blocked"]:
                    if len(n) < 2: self.queue_call(c, "intake", "take the request", len(n) + 1)
                    else: self.attention(c, "The family call ended twice without a confirmed request.", True)
                return
            if f["issued"] >= c["units"]: return self.close(c, "fulfilled", f"{f['issued']} of {c['units']} unit(s) issued, confirmed by the centre")
            if now > c["needed_by"] and f["ready"] + f["held"] < c["units"]:
                if any(b["state"] in ("arrived", "accepted", "donated") for b in f["bookings"]):
                    return self.attention(c, "The deadline passed while a donation is in progress or being tested. Ask the doctor if the unit is still needed.", True)
                return self.close(c, "expired", "the deadline passed before the units were confirmed")
            for h in self.q("SELECT * FROM centre_replies WHERE case_id=? AND hold_state='held' AND hold_until<?", case_id, now):
                self.x("UPDATE centre_replies SET hold_state='expired' WHERE case_id=? AND centre_id=?", case_id, h["centre_id"])
                self.log(case_id, "system", f"The hold at {self.person(h['centre_id'])['name']} ran out, searching again"); f["held"] -= h["held"]; self.hold_lost(c)
            state = lambda s: c["state"] == s or (self.set("cases", case_id, state=s), c.update(state=s))
            if c["stock_state"] != "done":
                state("checking_stock")
                if c["stock_state"] == "none": self.set("cases", case_id, stock_state="wanted")
                return
            if f["ready"] + f["held"] >= c["units"]:
                state("unit_ready")
                kind = f"ready:{f['ready']}:{f['held']}"
                past = self.q("SELECT * FROM calls WHERE case_id=? AND role='followup_family' AND purpose=?", case_id, kind)
                if not any(k["status"] in ("queued", "dialing", "active") or k["outcome"] == "family informed" for k in past):
                    if len(past) < 2: self.queue_call(c, "followup_family", kind, len(past) + 1)
                    else: self.attention(c, "Could not reach the family to say the unit is ready.")
                return
            hours = (c["needed_by"] - now) / 3600
            if hours < 4 and not c["blocked"]: self.attention(c, "Less than 4 hours left and no unit is confirmed. The hospital should know.")
            if (hours < 4 or c["blocked"]) and not self.one("SELECT 1 FROM calls WHERE case_id=? AND purpose IN (?,?)", case_id, WARNING, CHANGED):
                self.queue_call(c, "followup_family", WARNING, 1)
            if c["blocked"]:
                if c["recheck_at"] and now >= c["recheck_at"]: self.new_round(c)
                return
            if self.live_calls(case_id, "centre"):
                return state("calling_centres") if not f["active"] else None
            if f["active"] + f["held"] < c["units"]:
                called = {k["person_id"]: k for k in self.q("SELECT * FROM calls WHERE case_id=? AND role='centre' AND purpose='stock' AND created>=? ORDER BY id", case_id, c["round_start"])}
                answered = {r["centre_id"] for r in self.q("SELECT centre_id FROM centre_replies WHERE case_id=? AND (replied>=? OR hold_state IN ('held','issued'))", case_id, c["round_start"])}
                for p in self.q("SELECT * FROM people WHERE kind='centre' AND NOT dnc ORDER BY rank"):
                    k = called.get(p["id"])
                    if p["id"] in answered or (k and k["attempt"] >= 2): continue
                    state("calling_centres")
                    return self.queue_call(c, "centre", "stock", (k["attempt"] + 1) if k else 1, p)
            self.find_donors(c, f, state)

    def find_donors(self, c, f, state):
        cid, now = c["id"], self.now()
        if not self.one("SELECT 1 FROM case_donors WHERE case_id=?", cid): self.rank_donors(c)
        need = c["units"] - f["held"] - f["active"]
        if need > 0:
            free = self.free_slots(cid)
            if not free:
                return self.pause(c, "No centre has given a donation time that is still free.")
            if not f["active"]: state("finding_donors")
            hour = datetime.fromtimestamp(now, IST).hour
            if self.pace["quiet"] and not 8 <= hour < 21 and c["needed_by"] - now > 12 * 3600:
                return self.attention(c, "It is night, so donor calls will start at 8 AM. Centres were already checked.")
            if (c["attention"] or "").startswith("It is night"): self.set("cases", cid, attention=None)
            calling = len(self.live_calls(cid, "donor"))
            for d in self.q("SELECT * FROM case_donors WHERE case_id=? AND state IN ('standby','queued') ORDER BY state DESC, rank", cid):
                if calling >= min(need + 1, len(free), self.max_calls): break  # never call more donors than there are times
                p = self.person(d["donor_id"])
                if p["dnc"] or self.one(f"SELECT 1 FROM bookings WHERE donor_id=? AND state IN ('booked','confirmed','arrived','accepted')", p["id"]):
                    self.donor_state(cid, p["id"], "released", "no longer available"); continue
                tries = self.one("SELECT count(*) n FROM calls WHERE case_id=? AND person_id=? AND role='donor' AND outcome IS NULL", cid, p["id"])["n"]
                self.queue_call(c, "donor", "ask to donate", tries + 1, p); calling += 1
                self.donor_state(cid, p["id"], "calling", "")
            if not calling and not self.live_calls(cid): self.pause(c, "No more matching donors to call.")
        best = max((ACTIVE.index(b["state"]) for b in f["bookings"] if b["state"] in ACTIVE), default=-1)
        if best >= 0: state(["booked", "booked", "arrived", "arrived", "testing", "testing", "testing"][best])

    def donor_state(self, cid, did, s, note=None):
        self.x("UPDATE case_donors SET state=?, note=COALESCE(?,note) WHERE case_id=? AND donor_id=?", s, note, cid, did)

    def rank_donors(self, c):
        now, n, skipped = self.now(), 0, []
        ds = self.q("SELECT * FROM people WHERE kind='donor' AND blood_group=?", c["blood_group"])
        ds.sort(key=lambda p: (-(p["came"] + 1) / (p["asked"] + 2), p["km"]))
        for p in ds:
            ago = lambda t: int((now - t) / 86400) if t else 9999
            answers = {"age": p["age"], "weight_kg": p["weight"], "days_since_whole_blood": ago(p["last_whole"]), "days_since_platelets": ago(p["last_platelets"]),
                       "unwell_now": False, "days_since_painkiller": 9999, "days_since_antibiotic": 9999, "months_since_tattoo_or_piercing": 9999,
                       "months_since_surgery_or_tooth_removal": 9999, "major_surgery": False, "recent_infection": "none", "months_since_infection": 9999}
            ok, reasons, _ = eligibility.check(answers, c["component"], p["sex"], now)
            if not p["opt_in"] or p["dnc"]: why, ok = "asked not to be called", False
            elif p["never"] or (p["eligible_from"] and p["eligible_from"] > now): why, ok = p["eligible_note"] or "not eligible yet", False
            elif not ok: why = "; ".join(reasons)
            else: why = f"same group, {p['km']:g} km away, came {p['came']} of {p['asked']} times asked"
            n += ok
            self.x("INSERT OR IGNORE INTO case_donors(case_id,donor_id,rank,state,why) VALUES(?,?,?,?,?)", c["id"], p["id"], n if ok else 999, "queued" if ok else "skipped", why)
        self.log(c["id"], "system", f"Ranked {n} possible {c['blood_group']} donors, left out {len(ds) - n} who cannot donate now")

    def free_slots(self, cid):
        return self.q(f"""SELECT s.*, p.name centre, p.area FROM slots s JOIN people p ON p.id=s.centre_id WHERE s.case_id=? AND s.start>? AND NOT EXISTS
            (SELECT 1 FROM bookings b JOIN slots t ON t.id=b.slot_id WHERE t.centre_id=s.centre_id AND t.start=s.start AND b.state IN {IN}) ORDER BY s.start""", cid, self.now())

    # --- calls
    def queue_call(self, c, role, purpose, attempt, person=None, booking=None):
        line = "sim" if c["mode"] == "sim" else (person["line"] if person else "phone")
        name, phone = (person["name"], person["phone"]) if person else (c["contact_name"] or "Family", c["contact_phone"])
        wait = self.pace["retry"] if attempt > 1 else 0
        script = person["script"] if person else c["contact_script"]
        kid = self.x("""INSERT INTO calls(ref,case_id,role,purpose,person_id,person_name,phone,line,script,booking_id,attempt,status,created,not_before)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,'queued',?,?)""", secrets.token_hex(8), c["id"], role, purpose, person and person["id"], name, phone, line, script, booking, attempt, self.now(), self.now() + wait)
        self.log(c["id"], "system", f"Next step: call {name}" + (f" again (try {attempt})" if attempt > 1 else ""), {"purpose": purpose}, kid)
        return kid

    def brief(self, k):
        """The short briefing one call starts with. Only what this person needs; never raw transcripts."""
        c = self.one("SELECT * FROM cases WHERE id=?", k["case_id"])
        need = f"{c['units']} unit(s) of {c['blood_group']} {NAMES.get(c['component'], 'platelets')}"
        b = {"call_ref": k["ref"], "person_name": k["person_name"], "case_code": c["code"], "already_known": "nothing yet", "timezone": "Asia/Kolkata"}
        prior = k["attempt"] > 1
        if k["role"] == "intake":
            known = {"blood group": c["blood_group"], "component": NAMES.get(c["component"]), "units": c["units"] or None, "needed by": self.say_when(c["needed_by"]) if c["needed_by"] else None, "hospital": c["hospital"]}
            b["goal"] = "Take the platelet request, read it back, and confirm it."
            b["already_known"] = "; ".join(f"{a}: {v}" for a, v in known.items() if v) or "nothing yet"
        elif k["role"] == "centre" and k["purpose"] == "stock":
            b["goal"] = f"Find out if they have {need}, needed by {self.say_when(c['needed_by'])} for {c['hospital']}. If yes, ask them to hold it and until when. Say the exact group, component and number first. If they have none, ask which exact times they can take a platelet donor."
        elif k["role"] == "centre":
            d = self.one("SELECT b.*, p.name FROM bookings b JOIN people p ON p.id=b.donor_id WHERE b.id=?", k["booking_id"])
            b["goal"] = f"Ask for the latest status of donor {d['name'].split()[0]}, booking code {' '.join(d['code'])}. Our last record says: {d['state']}. Record only what they tell you."
        elif k["role"] == "donor":
            cd = self.one("SELECT * FROM case_donors WHERE case_id=? AND donor_id=?", c["id"], k["person_id"])
            b["goal"] = f"Ask if they can donate {NAMES[c['component']]} for a patient who needs {c['blood_group']} by {self.say_when(c['needed_by'])}, check eligibility, then book a time."
            if cd["checked"]: b["already_known"] = "They already passed the eligibility questions on an earlier call. Still say first what is needed, by when, and that it takes around two hours. Then ask only whether anything has changed since."
            elif prior: b["already_known"] = "An earlier call dropped before they finished."
        elif k["role"] == "followup_donor":
            d = self.one("SELECT b.*, s.start, p.name centre, p.area FROM bookings b JOIN slots s ON s.id=b.slot_id JOIN people p ON p.id=s.centre_id WHERE b.id=?", k["booking_id"])
            b["goal"] = "Find out if they are still coming." if k["purpose"] != STAND_DOWN else "Tell them they are no longer needed and should not travel to the centre. Thank them warmly, check they understood, then use acknowledge_update."
            b["already_known"] = f"Booked at {d['centre']}, {d['area']}, {self.say_when(d['start'])}. Code {' '.join(d['code'])}. They should bring photo ID and eat a light meal."
        else:
            b["goal"] = "Tell them this confirmed update and make sure they understood: " + self.family_status(c, k["purpose"])
        return b

    def family_status(self, c, k_purpose=None):
        if c["state"] == "closed" and c["outcome"] != "fulfilled":
            return f"We have stopped searching because {'the needed-by time has passed' if c['outcome'] == 'expired' else 'the request was cancelled'}. We could not confirm a unit. Please speak to the hospital's doctor or blood bank now about the next step."
        sorry = "Plans have changed: the unit we told you about is no longer being held. " if k_purpose == CHANGED else ""
        for h in self.q("SELECT r.*, p.name, p.area FROM centre_replies r JOIN people p ON p.id=r.centre_id WHERE case_id=? AND hold_state='held'", c["id"]):
            return sorry + f"{h['name']}, {h['area']} is holding {h['held']} unit(s) until {self.say_when(h['hold_until'])}. Take the doctor's signed request form and the patient's sample as the hospital instructs. Case {c['code']}."
        r = self.one("SELECT p.name, p.area FROM bookings b JOIN slots s ON s.id=b.slot_id JOIN people p ON p.id=s.centre_id WHERE b.case_id=? AND b.state='unit_ready'", c["id"])
        if r: return f"A donated unit has passed testing and is ready at {r['name']}, {r['area']}. Take the doctor's signed request form. Case {c['code']}."
        f = self.facts(c); n = f["active"]; more = c["units"] - n - f["held"]
        times = [self.say_when(x["start"]) for x in self.q("SELECT s.start FROM bookings b JOIN slots s ON s.id=b.slot_id WHERE b.case_id=? AND b.state IN ('booked','confirmed') ORDER BY s.start", c["id"])]
        return sorry + (f"Not ready yet. {n} of the {c['units']} donor(s) needed {'is' if n == 1 else 'are'} arranged" + (f", with a donation planned for {times[0]}" if times else "") + (f", and we are still looking for {more} more" if more > 0 else "") + ". After a donation, testing usually takes 12 to 24 hours, so nothing is confirmed yet. Please tell the hospital this now." if n else "We are still searching, but nothing is confirmed. Please tell the hospital this now, so the doctor can plan.")

    def start_calls(self):
        """Mark queued calls as dialing, within the limit, then dial outside the lock."""
        go = []
        with self.tx():
            busy = [k for k in self.live_calls() if k["status"] != "queued"]
            for k in self.q("SELECT * FROM calls WHERE status='queued' AND not_before<=? ORDER BY id", self.now()):
                if len(busy) >= self.max_calls: break
                if k["role"] in ("intake", "followup_family") and self.one("SELECT contact_dnc FROM cases WHERE id=?", k["case_id"])["contact_dnc"]:
                    self.set("calls", k["id"], status="cancelled", ended=self.now(), summary="asked not to be called"); continue
                b = self.one("SELECT state FROM bookings WHERE id=?", k["booking_id"])
                if b and k["purpose"] != STAND_DOWN and b["state"] not in (("booked", "confirmed") if k["role"] == "followup_donor" else ("booked", "confirmed", "arrived", "accepted", "donated")):
                    self.set("calls", k["id"], status="cancelled", ended=self.now(), summary="no longer needed"); continue
                if k["person_id"] and self.person(k["person_id"])["dnc"]:
                    self.set("calls", k["id"], status="cancelled", ended=self.now(), summary="asked not to be called")
                    if k["role"] == "donor": self.donor_state(k["case_id"], k["person_id"], "declined", "asked not to be called")
                    continue
                if any(b["phone"] == k["phone"] and b["line"] == k["line"] for b in busy): continue
                brief = self.brief(k)
                self.set("calls", k["id"], status="dialing", brief=json.dumps(brief))
                busy.append(k); go.append((k, brief))
        for k, brief in go:
            try: self.dialer(self, k, brief)
            except Exception as e: self.end_call(k["id"], "failed", summary=f"Could not start the call: {e}")

    def end_call(self, call_id, status, transcript=None, summary=None, cost=None):
        with self.tx():
            k = self.one("SELECT * FROM calls WHERE id=?", call_id)
            if k["status"] not in ("dialing", "active"): return
            self.set("calls", call_id, status=status, transcript=transcript, summary=summary, cost=cost, ended=self.now())
            c = self.one("SELECT * FROM cases WHERE id=?", k["case_id"])
            self.log(c["id"], "call", f"Call with {k['person_name']} ended: {k['outcome'] or status.replace('-', ' ')}", None, call_id)
            if k["role"] == "centre" and transcript: self.audit(c, k, transcript)
            if k["role"] == "donor" and k["line"] == "phone" and transcript and self.one("SELECT 1 FROM events WHERE call_id=? AND data LIKE '%\"tool\": \"check_eligibility\"%'", k["id"]):
                miss = not_asked(transcript)
                if miss:
                    self.x("UPDATE case_donors SET checked=0 WHERE case_id=? AND donor_id=?", c["id"], k["person_id"])
                    self.attention(c, f"{k['person_name']} was not asked about: {', '.join(miss)}. Ask before they travel.")
            if k["outcome"]: return
            if c["state"] == "closed":
                if k["purpose"] in NOTICES and k["attempt"] < 2: self.queue_call(c, k["role"], k["purpose"], 2, k["person_id"] and self.person(k["person_id"]), k["booking_id"])
                elif k["purpose"] in NOTICES: self.log(c["id"], "system", f"Needs a human: could not tell {k['person_name']} that the search ended"); self.set("cases", c["id"], attention=f"Could not tell {k['person_name']} that the search ended. Please contact them.")
                return
            if k["role"] == "donor":
                again = k["attempt"] < 2
                self.donor_state(c["id"], k["person_id"], "queued" if again else "unreachable", None if again else "no clear answer after 2 calls")
            elif k["role"] == "followup_donor":
                b = self.one("SELECT * FROM bookings WHERE id=?", k["booking_id"])
                if b["state"] not in ("booked", "confirmed"): return
                if k["attempt"] < 2: self.queue_call(c, "followup_donor", k["purpose"], 2, self.person(k["person_id"]), b["id"])
                else: self.drop(b, "no answer to 2 follow-up calls", "unreachable")
            elif k["role"] == "centre" and k["purpose"] == "status":
                if k["attempt"] < 2: self.queue_call(c, "centre", "status", 2, self.person(k["person_id"]), k["booking_id"])
                else: self.attention(c, f"{k['person_name']} has not given a donor's status.")

    def audit(self, c, k, transcript):
        """After a centre call, compare what the agent saved with what staff actually said. Undo anything they never said."""
        for ev in self.q("SELECT data FROM events WHERE call_id=? AND actor='agent' ORDER BY id", k["id"]):
            d = json.loads(ev["data"]); quote = d["sent"].get("they_said")
            if quote is None or not d["answer"]["ok"] or was_said(quote, transcript): continue
            if d["tool"] == "offer_slots": self.x("DELETE FROM slots WHERE call_id=? AND id NOT IN (SELECT slot_id FROM bookings)", k["id"])
            if d["tool"] == "record_hold": self.x("UPDATE centre_replies SET hold_state='released' WHERE case_id=? AND centre_id=? AND hold_state='held'", c["id"], k["person_id"])
            self.attention(c, f"{k['person_name']}: the agent saved '{d['tool'].replace('_', ' ')}' but the transcript does not show staff saying it. Please check with the centre.")

    # --- bookings
    def drop(self, b, why, donor="dropped", state="cancelled"):
        self.set("bookings", b["id"], state=state, note=why, updated=self.now())
        self.x("UPDATE jobs SET state='cancelled' WHERE booking_id=? AND state='pending'", b["id"])
        self.donor_state(b["case_id"], b["donor_id"], donor, why)
        self.log(b["case_id"], "system", f"{self.person(b['donor_id'])['name']} is out ({why}). The place is free again and the next donor will be called")

    def schedule(self, b, start):
        soon = self.pace["followup"]
        for kind, due in (("followup", self.now() + soon if soon else max(self.now(), start - 3600)), ("status", start + 900)):
            self.x("INSERT INTO jobs(case_id,kind,booking_id,due) VALUES(?,?,?,?) ON CONFLICT(kind,booking_id) DO UPDATE SET due=excluded.due, state='pending'", b["case_id"], kind, b["id"], due)

    def run_jobs(self):
        with self.tx():
            for j in self.q("SELECT * FROM jobs WHERE state='pending' AND due<=?", self.now()):
                self.set("jobs", j["id"], state="done")
                b = self.one("SELECT b.*, s.centre_id FROM bookings b JOIN slots s ON s.id=b.slot_id WHERE b.id=?", j["booking_id"])
                c = self.one("SELECT * FROM cases WHERE id=?", j["case_id"])
                if c["state"] == "closed": continue
                if j["kind"] == "followup" and b["state"] == "booked": self.queue_call(c, "followup_donor", "are you coming", 1, self.person(b["donor_id"]), b["id"])
                if j["kind"] == "status" and b["state"] in NEXT and b["state"] != "unit_ready": self.queue_call(c, "centre", "status", 1, self.person(b["centre_id"]), b["id"])

    def centre_update(self, code, status, actor):
        """Every donation fact comes through here: from the centre page or from a call with the centre."""
        with self.tx():
            b = self.one("SELECT b.*, s.centre_id FROM bookings b JOIN slots s ON s.id=b.slot_id WHERE code=?", re.sub(r"\D", "", str(code)))
            if not b: return {"ok": False, "say": "That code is not on our list. Please check the four digits."}
            c, p = self.one("SELECT * FROM cases WHERE id=?", b["case_id"]), self.person(b["donor_id"])
            if c["state"] == "closed": return {"ok": False, "say": "That request is already closed."}
            if b["state"] == status: return {"ok": True, "say": "Already recorded, thank you."}
            path, s = [], b["state"]
            # On a call the centre may report "donated" directly; record the steps in between too.
            chain = ["booked", "arrived", "accepted", "donated", "unit_ready", "issued"]
            at = "booked" if s == "confirmed" else s
            if status in chain and at in chain and chain.index(status) > chain.index(at): path = chain[chain.index(at) + 1: chain.index(status) + 1]
            elif status in NEXT.get(s, []) or (status == "turned_away" and s in ("booked", "confirmed")): path = [status]
            if not path: return {"ok": False, "say": f"Our record says {s.replace('_', ' ')}, so it cannot change to {status.replace('_', ' ')}. I will ask our coordinator to check."}
            if status in ("no_show", "turned_away", "unit_failed"):
                why = {"no_show": "did not arrive", "turned_away": "turned away by the centre", "unit_failed": "the unit could not be used"}[status]
                self.log(c["id"], actor, f"{p['name']}: {why}")
                self.drop(b, why, status, status)
                if status != "unit_failed" and b["donor_id"]: self.x("UPDATE people SET asked=asked+1 WHERE id=?", p["id"])
            else:
                self.set("bookings", b["id"], state=status, updated=self.now())
                self.log(c["id"], actor, f"{p['name']}: " + ", ".join(x.replace("_", " ") for x in path))
                if "arrived" in path: self.x("UPDATE jobs SET state='cancelled' WHERE booking_id=? AND kind='followup' AND state='pending'", b["id"])
                if "donated" in path:
                    col = "last_platelets" if c["component"] == "SDP" else "last_whole"
                    self.x(f"UPDATE people SET {col}=?, asked=asked+1, came=came+1 WHERE id=?", self.now(), p["id"]); self.donor_state(c["id"], p["id"], "donated")
                    # Testing takes 12 to 24 hours, so ask the centre again after 12.
                    self.x("INSERT INTO jobs(case_id,kind,booking_id,due) VALUES(?,'status',?,?) ON CONFLICT(kind,booking_id) DO UPDATE SET due=excluded.due, state='pending'", c["id"], b["id"], self.now() + 12 * 3600)
            return {"ok": True, "say": "Recorded, thank you."}

    def hold_lost(self, c):
        """If the family was already told a unit is waiting, they must hear that it is not."""
        self.x("UPDATE calls SET status='cancelled', ended=? WHERE case_id=? AND status='queued' AND purpose LIKE 'ready:%'", self.now(), c["id"])
        if self.one("SELECT 1 FROM calls WHERE case_id=? AND purpose LIKE 'ready:%' AND status NOT IN ('cancelled','failed','no-answer','busy')", c["id"]): self.queue_call(c, "followup_family", CHANGED, 1)
        self.x("UPDATE calls SET purpose='earlier '||purpose WHERE case_id=? AND purpose LIKE 'ready:%'", c["id"])

    def release_hold(self, case_id, centre_id, actor):
        with self.tx():
            n = self.db.execute("UPDATE centre_replies SET hold_state='released' WHERE case_id=? AND centre_id=? AND hold_state='held'", (case_id, centre_id)).rowcount
            if n: self.log(case_id, actor, f"{self.person(centre_id)['name']} can no longer hold the unit(s)"); self.hold_lost(self.one("SELECT * FROM cases WHERE id=?", case_id))
            return {"ok": bool(n), "say": "Recorded." if n else "There is no active hold."}

    def issue_hold(self, case_id, centre_id, actor):
        with self.tx():
            n = self.db.execute("UPDATE centre_replies SET hold_state='issued' WHERE case_id=? AND centre_id=? AND hold_state='held'", (case_id, centre_id)).rowcount
            if n: self.log(case_id, actor, f"{self.person(centre_id)['name']} issued the held unit(s)")
            return {"ok": bool(n), "say": "Recorded." if n else "There is no active hold."}

    # --- tools called by the voice agents
    def tool(self, name, args):
        with self.tx():
            k = self.one("SELECT * FROM calls WHERE ref=?", str(args.get("call_ref", "")))
            if not k or k["status"] not in ("dialing", "active"): return {"ok": False, "say": "This call is no longer active. Say a short goodbye."}
            if name not in tools.for_role(k["role"]): return {"ok": False, "say": "That action is not available on this call."}
            if k["status"] == "dialing": self.set("calls", k["id"], status="active")
            c = self.one("SELECT * FROM cases WHERE id=?", k["case_id"])
            if c["state"] == "closed" and not (k["purpose"] in NOTICES and name in ("get_case_status", "acknowledge_update", "do_not_call", "cancel_request", "ask_human")):
                return {"ok": False, "say": "This request has just been closed. Thank them and say goodbye."}
            a = {}
            for p, (typ, _) in tools.TOOLS[name][3].items():
                v = args.get(p)
                if typ == "integer":
                    m = re.fullmatch(r"\s*(-?\d+)(\.\d+)?\s*", str(v))
                    if not m or int(m[1]) < 0: return {"ok": False, "say": f"Please ask again for: {p.replace('_', ' ')}."}
                    v = int(m[1])
                elif typ == "boolean": v = str(v).strip().lower() in ("true", "yes", "1")
                else: v = str(v if v is not None else "").strip()[:200]
                a[p] = v
            if "they_said" in a and not blank(a["they_said"]): return {"ok": False, "say": "Nothing was saved. Ask this question first and wait for the answer, then use their own words."}
            r = getattr(self, "t_" + name)(c, k, a)
            self.log(c["id"], "agent", f"{k['person_name']}: " + (DID[name] if r["ok"] else f"could not {name.replace('_', ' ')}. {r['say']}"), {"tool": name, "sent": a, "answer": r}, k["id"])
            return r

    def outcome(self, k, text): self.set("calls", k["id"], outcome=text)

    def t_save_request(self, c, k, a):
        new, bad = {}, []
        g = norm_group(a["blood_group"])
        if g: new["blood_group"] = g
        elif blank(a["blood_group"]): bad.append("the blood group, including positive or negative")
        comp = a["component"].upper()
        if comp in NAMES: new["component"] = comp
        if 0 < a["units"] <= 10: new["units"] = a["units"]
        elif a["units"] > 10: bad.append("the number of units, because more than 10 is unusual")
        if blank(a["needed_by"]):
            t = parse_time(a["needed_by"])
            if t and self.now() < t < self.now() + 14 * 86400: new["needed_by"] = t
            else: bad.append("the date and time it is needed by")
        if blank(a["contact_name"]): new["contact_name"] = blank(a["contact_name"])
        if a["has_doctor_request"].lower() in ("yes", "no"): new["doctor_request"] = a["has_doctor_request"].lower()
        if any(c[x] != v for x, v in new.items()): new["confirmed"] = 0; self.outcome(k, None)
        if new: self.set("cases", c["id"], **new); c.update(new)
        ask = self.missing(c)
        if bad: return {"ok": False, "say": "Please ask again for " + " and ".join(bad) + "."}
        if ask: return {"ok": True, "still_needed": ask, "say": "Ask for: " + ask[0]}
        return {"ok": True, "still_needed": [], "say": "Read this back and ask if every detail is right: " + self.readback(c)}

    def t_find_hospital(self, c, k, a):
        name, area = blank(a["name"]) or "", blank(a["area"]) or ""
        found = self.directory.search(name, area) if self.directory else []
        tries = self.one("SELECT count(*) n FROM events WHERE call_id=? AND data LIKE '%\"tool\": \"find_hospital\"%'", k["id"])["n"]
        if name and not area and tries == 0 and not (found and found[0]["exact"]): return {"ok": False, "say": "Ask which area the hospital is in, then search again with the name and the area."}
        if len(found) > 1 and not found[0]["exact"]:
            return {"ok": True, "hospitals": found, "say": f"The name was not clear. Ask which one it is: {found[0]['name']}, or {found[1]['name']}? When they pick one, use choose_hospital."}
        if found:
            return {"ok": True, "hospitals": found, "say": f"Ask if it is {found[0]['name']}, " + (f"about {max(1, round(found[0]['km_from_area']))} km from {area}." if "km_from_area" in found[0] else f"in {found[0]['area']}.") + (" If not, offer the next one." if len(found) > 1 else "") + " When they agree, use choose_hospital."}
        if not name: return {"ok": False, "say": "Ask for the hospital's name."}
        if tries >= 1: return {"ok": False, "say": "Do not ask for the name again. Use save_unlisted_hospital now with your best hearing of the name and area, and say a person will check the spelling."}
        return {"ok": False, "say": "It is not in our directory. Ask them to repeat the full name and the area, and search once more. If it is still not found, use save_unlisted_hospital."}

    def set_hospital(self, c, k, text, hid, check):
        if c["hospital"] != text: self.outcome(k, None); self.set("cases", c["id"], confirmed=0)
        self.set("cases", c["id"], hospital=text, hospital_id=hid, hospital_check=check); c.update(hospital=text)
        ask = self.missing(c)
        return {"ok": True, "still_needed": ask, "say": "Ask for: " + ask[0] if ask else "Read this back and ask if every detail is right: " + self.readback(c)}

    def t_choose_hospital(self, c, k, a):
        h = self.directory.get(a["hospital_id"]) if self.directory else None
        if not h: return {"ok": False, "say": "Use find_hospital first and pick from its results."}
        last = self.one("SELECT data FROM events WHERE call_id=? AND data LIKE '%\"tool\": \"find_hospital\"%' ORDER BY id DESC", k["id"])
        said = blank(json.loads(last["data"])["sent"]["area"]) if last else None
        near = f"near {said}" if said and self.directory.area(said) else h["area"]
        return self.set_hospital(c, k, f"{h['name']}, {near}", h["id"], "found")

    def t_save_unlisted_hospital(self, c, k, a):
        tried = self.one("SELECT count(*) n FROM events WHERE call_id=? AND data LIKE '%\"tool\": \"find_hospital\"%'", k["id"])["n"]
        if not tried: return {"ok": False, "say": "Use find_hospital first."}
        if not [w for w in hospitals.words(a["name"]) if w not in hospitals.COMMON | set(hospitals.words(a["area"]))]: return {"ok": False, "say": "Ask for the hospital's name, not only its area."}
        self.attention(c, f"Check that this hospital exists: {a['name']}, {a['area']}. It is not in the directory.")
        return self.set_hospital(c, k, f"{a['name']}, {a['area']}", None, "unlisted")

    def missing(self, c):
        m = []
        if not c["blood_group"]: m.append("the patient's blood group")
        if not c["component"]: m.append("whether the request form says single donor platelets (SDP) or random donor platelets (RDP). If they do not know, ask them to check the form or the ward nurse")
        if not c["units"]: m.append("how many units")
        if not c["needed_by"]: m.append("by what date and time")
        if not c["hospital"]: m.append("which hospital and area, then use find_hospital")
        if c["contact_name"] in (None, "", "Family"): m.append("the caller's first name")
        if c["doctor_request"] != "yes": m.append("whether the doctor has signed a blood request form. Without it a blood centre cannot issue blood")
        return m
    def readback(self, c): return f"{c['units']} unit(s) of {c['blood_group']} {NAMES[c['component']]}, at {c['hospital']}, needed by {self.say_when(c['needed_by'])}."

    def t_confirm_request(self, c, k, a):
        m = self.missing(c)
        if m: return {"ok": False, "still_needed": m, "say": "Not complete yet. Ask for: " + m[0]}
        self.set("cases", c["id"], confirmed=1); self.outcome(k, "request confirmed")
        return {"ok": True, "say": f"Saved as case {c['code']}. Say in two short sentences: we will check blood centres first, then donors, and call back only with confirmed news; meanwhile keep asking the hospital too. Then say goodbye."}

    def reply(self, c, k, **kw):
        self.x("INSERT OR IGNORE INTO centre_replies(case_id,centre_id) VALUES(?,?)", c["id"], k["person_id"])
        kw["replied"] = self.now()
        self.x(f"UPDATE centre_replies SET {','.join(x + '=?' for x in kw)} WHERE case_id=? AND centre_id=?", *kw.values(), c["id"], k["person_id"])

    def t_record_stock(self, c, k, a):
        if k["purpose"] != "stock": return {"ok": False, "say": "This call is only about a donor's status."}
        self.reply(c, k, available=a["units_available"]); k["outcome"] or self.outcome(k, f"{a['units_available']} unit(s) available")
        if a["units_available"]: return {"ok": True, "say": f"Ask them to hold {min(a['units_available'], c['units'])} unit(s), and until what time."}
        return {"ok": True, "say": "Ask what times today or tomorrow they can take a platelet donor."}

    def t_record_hold(self, c, k, a):
        r = self.one("SELECT * FROM centre_replies WHERE case_id=? AND centre_id=?", c["id"], k["person_id"])
        t = parse_time(a["hold_until"])
        if not r or not r["available"]: return {"ok": False, "say": "First confirm how many units they have."}
        if not 0 < a["units"] <= r["available"]: return {"ok": False, "say": f"They said {r['available']} available. Check how many they will hold."}
        if not t or t <= self.now(): return {"ok": False, "say": "Ask until what date and time they will hold it."}
        n = min(a["units"], c["units"])
        self.reply(c, k, held=n, hold_until=t, hold_state="held"); self.outcome(k, f"holding {n} unit(s) until {when(t)}")
        return {"ok": True, "say": f"Confirm: {n} unit(s) held until {self.say_when(t)} for case {c['code']}. Thank them."}

    def t_offer_slots(self, c, k, a):
        r = self.one("SELECT available FROM centre_replies WHERE case_id=? AND centre_id=? AND replied>=?", c["id"], k["person_id"], k["created"])
        if not r or r["available"] is None: return {"ok": False, "say": f"First say exactly what is needed, {c['units']} unit(s) of {c['blood_group']} {NAMES[c['component']]}, and ask if they have it. Then use record_stock."}
        if not CLOCK.search(a["they_said"]): return {"ok": False, "say": "They have not given a clock time yet. Ask which exact times, for example eleven or two o'clock."}
        good, bad = [], []
        for s in re.split(r"[,;]", a["times"]):
            if not s.strip(): continue
            t = parse_time(s)
            (good if t and self.now() < t < c["needed_by"] else bad).append(t or s)
        if good: self.x("DELETE FROM slots WHERE call_id=? AND id NOT IN (SELECT slot_id FROM bookings)", k["id"])
        for t in good: self.x("INSERT OR IGNORE INTO slots(case_id,centre_id,start,call_id) VALUES(?,?,?,?)", c["id"], k["person_id"], t, k["id"])
        self.reply(c, k)
        if not good: return {"ok": False, "say": f"Those times do not work. We need times from now until {self.say_when(c['needed_by'])}, with the date."}
        self.outcome(k, f"offered {len(good)} donation time(s)")
        if min(good) + 12 * 3600 > c["needed_by"]:
            self.set("cases", c["id"], late_risk=1)
            self.attention(c, "Testing takes about 12 to 24 hours, so a new donation may be too late. Keep looking for tested stock.")
        return {"ok": True, "saved": [self.say_when(t) for t in good], "say": "Read the saved times back and ask if they are right. If they correct you, use offer_slots again with all the right times. Say goodbye only after they say yes."}

    def t_update_donor_status(self, c, k, a):
        b = self.one("SELECT b.*, s.centre_id FROM bookings b JOIN slots s ON s.id=b.slot_id WHERE b.code=?", re.sub(r"\D", "", a["code"]))
        if not b or b["case_id"] != c["id"] or b["centre_id"] != k["person_id"]: return {"ok": False, "say": "That code does not match this centre. Check the four digits."}
        status = a["status"].lower().replace(" ", "_")
        if status not in ("arrived", "accepted", "turned_away", "no_show", "donated", "unit_ready", "unit_failed", "issued"): return {"ok": False, "say": "Ask again what happened to the donor."}
        r = self.centre_update(b["code"], status, f"{k['person_name']} (by phone)")
        if r["ok"]: self.outcome(k, "status: " + status.replace("_", " "))
        return r

    STEPS = ["save_donor_body", "save_donor_today", "check_eligibility"]
    NEXT_ASK = ["Now ask: do you have any fever, cold or cough today, and have you taken any painkiller or antibiotic in the last two weeks? Wait for the answer, then use save_donor_today.",
                "Now ask: in the last year, any tattoo, piercing, surgery or tooth removal, or dengue, malaria or typhoid? Wait for the answer, then use check_eligibility."]
    def health_step(self, c, k, a, n):
        """The three health steps must happen in order on this call, with time for a real question and answer in between. Returns (error, all answers)."""
        cd = self.one("SELECT * FROM case_donors WHERE case_id=? AND donor_id=?", c["id"], k["person_id"]); got = json.loads(cd["answers"] or "{}")
        if got.get("call") != k["id"]: got = {"call": k["id"], "step": -1}
        if n > got["step"] + 1: return {"ok": False, "say": "Nothing was saved, because some health questions were not asked yet. " + (self.NEXT_ASK[got["step"]] if got["step"] >= 0 else "Ask their age, their weight, and when they last gave blood or platelets. Then use save_donor_body.")}, None
        if n and k["line"] == "phone" and self.now() - (cd["step_at"] or 0) < 4: return {"ok": False, "say": "Nothing was saved: you have not asked this yet. " + self.NEXT_ASK[n - 1]}, None
        got.update(a); got["step"] = max(n, got["step"])
        self.x("UPDATE case_donors SET answers=?, step_at=? WHERE case_id=? AND donor_id=?", json.dumps(got), self.now(), c["id"], k["person_id"])
        return None, got
    def t_save_donor_body(self, c, k, a):
        err, _ = self.health_step(c, k, a, 0); return err or {"ok": True, "say": self.NEXT_ASK[0]}
    def t_save_donor_today(self, c, k, a):
        err, _ = self.health_step(c, k, a, 1); return err or {"ok": True, "say": self.NEXT_ASK[1]}
    def t_check_eligibility(self, c, k, a):
        p = self.person(k["person_id"])
        err, a = self.health_step(c, k, a, 2)
        if err: return err
        ok, reasons, until = eligibility.check(a, c["component"], p["sex"], self.now())
        if ok:
            self.x("UPDATE case_donors SET checked=1 WHERE case_id=? AND donor_id=?", c["id"], p["id"])
            return {"ok": True, "eligible": True, "say": "They can go ahead; the centre makes the final decision. Now use get_free_slots and offer a time."}
        self.x("UPDATE case_donors SET checked=0 WHERE case_id=? AND donor_id=?", c["id"], p["id"])
        self.donor_state(c["id"], p["id"], "ineligible", "; ".join(reasons)); self.outcome(k, "not eligible now: " + reasons[0])
        self.set("people", p["id"], never=int(until is None), eligible_from=until, eligible_note="; ".join(reasons))
        tail = f" They may be able to donate after {datetime.fromtimestamp(until, IST).strftime('%d %B %Y')}." if until else ""
        return {"ok": True, "eligible": False, "reason": reasons[0], "say": f"Kindly explain they cannot donate this time: {reasons[0]}.{tail} Thank them warmly and say goodbye."}

    def say_when(self, ts):
        if not ts: return "unknown"
        days = (datetime.fromtimestamp(ts, IST).date() - datetime.fromtimestamp(self.now(), IST).date()).days
        return {0: "today, ", 1: "tomorrow, "}.get(days, "") + when(ts)
    def slot_list(self, c): return [{"slot_id": s["id"], "centre": f"{s['centre']}, {s['area']}", "time": self.say_when(s["start"])} for s in self.free_slots(c["id"])]
    def t_get_free_slots(self, c, k, a):
        s = self.slot_list(c)[:4]
        if not s and k["role"] == "donor":
            self.donor_state(c["id"], k["person_id"], "standby", "willing, waiting for a free time"); self.outcome(k, "willing, waiting for a free time")
        return {"ok": bool(s), "slots": s, "say": ("Offer at most two times, and ask which works." if len(s) > 1 else "There is only this one time. Ask if it works for them; do not ask which.") if s else "No times are free right now. Say we will call back if one opens, thank them and say goodbye."}

    def t_book_slot(self, c, k, a):
        p = self.person(k["person_id"])
        cd = self.one("SELECT * FROM case_donors WHERE case_id=? AND donor_id=?", c["id"], p["id"])
        mine = self.one(f"SELECT * FROM bookings WHERE case_id=? AND donor_id=? AND state IN {IN}", c["id"], p["id"])
        if mine: return {"ok": True, "code": mine["code"], "say": f"Already booked. Their code is {' '.join(mine['code'])}."}
        if not cd["checked"]: return {"ok": False, "say": "Ask the eligibility questions and use check_eligibility first."}
        f = self.facts(c)
        if f["active"] + f["held"] >= c["units"]:
            self.donor_state(c["id"], p["id"], "standby", "willing, kept as backup"); self.outcome(k, "willing, kept as backup")
            return {"ok": False, "backup": True, "say": "Someone has just taken this place. Thank them, say they are our backup and we will call only if needed. Do not ask them to travel."}
        s = next((s for s in self.free_slots(c["id"]) if s["id"] == a["slot_id"]), None)
        if not s: return {"ok": False, "slots": self.slot_list(c)[:4], "say": "That time is gone. Offer one of these instead."}
        code = next(x for x in iter(lambda: f"{random.randint(1000, 9999)}", None) if not self.one("SELECT 1 FROM bookings WHERE code=?", x))
        try: bid = self.x("INSERT INTO bookings(case_id,donor_id,slot_id,code,state,created,updated) VALUES(?,?,?,?,'booked',?,?)", c["id"], p["id"], s["id"], code, self.now(), self.now())
        except sqlite3.IntegrityError: return {"ok": False, "say": "That did not save. Use get_free_slots and offer another time."}
        self.donor_state(c["id"], p["id"], "booked", ""); self.outcome(k, f"booked {when(s['start'])}")
        self.schedule({"id": bid, "case_id": c["id"]}, s["start"])
        return {"ok": True, "code": code, "say": f"Booked at {s['centre']}, {s['area']}, {self.say_when(s['start'])}. Their code is {' '.join(code)}; say it slowly, twice. Ask them to bring photo ID and eat a light meal before. Never pay or accept money."}

    def t_decline(self, c, k, a):
        if self.one(f"SELECT 1 FROM bookings WHERE case_id=? AND donor_id=? AND state IN {IN}", c["id"], k["person_id"]): return self.t_cancel_booking(c, {**k, "booking_id": None}, a)
        self.donor_state(c["id"], k["person_id"], "declined", a["reason"]); self.outcome(k, "declined")
        return {"ok": True, "say": "Thank them without any pressure and say goodbye."}

    def t_cancel_request(self, c, k, a):
        self.outcome(k, "family stopped the request")
        if c["state"] != "closed": self.close(c, "cancelled", "the family said the platelets are no longer needed", tell_family=False)
        return {"ok": True, "say": "Say the search has been stopped and anyone coming will be told. Be gentle, do not ask why, and say goodbye."}

    def t_stop_for_now(self, c, k, a):
        self.outcome(k, "asked to stop this call"); who = k["person_name"]
        if k["role"] == "donor": self.donor_state(c["id"], k["person_id"], "declined", "asked to stop the call")
        elif k["role"] == "centre": self.reply(c, k); self.attention(c, f"{who} stopped the call before answering.")
        else: self.attention(c, f"{who} asked to stop the call. Check with them before calling again.", k["role"] == "intake")
        return {"ok": True, "say": "Say that is fine, what they told us is saved, and goodbye."}

    def t_do_not_call(self, c, k, a):
        if k["role"] in ("intake", "followup_family"):
            self.outcome(k, "wrong number or asked not to be called")
            self.set("cases", c["id"], contact_dnc=1); self.attention(c, "The family's number is wrong or they asked us not to call. Check the number.", not c["confirmed"])
            return {"ok": True, "say": "Apologise once, confirm we will not call again, and say goodbye."}
        if k["role"] == "centre":
            self.x("UPDATE people SET dnc=1 WHERE id=?", k["person_id"]); self.reply(c, k); self.outcome(k, "wrong number or asked not to be called")
            self.attention(c, f"{k['person_name']}'s number is wrong or they asked us not to call. Check the number.")
            return {"ok": True, "say": "Apologise once, confirm we will not call again, and say goodbye."}
        self.x("UPDATE people SET dnc=1 WHERE id=?", k["person_id"])
        b = self.one(f"SELECT * FROM bookings WHERE case_id=? AND donor_id=? AND state IN ('booked','confirmed')", c["id"], k["person_id"])
        if b: self.drop(b, "asked not to be called")
        self.donor_state(c["id"], k["person_id"], "declined", "asked not to be called"); self.outcome(k, "asked not to be called again")
        return {"ok": True, "say": "Apologise once, confirm we will not call again, and say goodbye."}

    def booking(self, k): return self.one("SELECT * FROM bookings WHERE id=?", k["booking_id"])
    def t_confirm_coming(self, c, k, a):
        b = self.booking(k)
        if b["state"] not in ("booked", "confirmed"): return {"ok": False, "say": "This booking has changed. Say our coordinator will call back."}
        self.set("bookings", b["id"], state="confirmed", updated=self.now()); self.outcome(k, "still coming")
        return {"ok": True, "say": "Thank them and repeat the time, place and code."}

    def t_reschedule(self, c, k, a):
        b = self.booking(k); s = next((s for s in self.free_slots(c["id"]) if s["id"] == a["slot_id"]), None)
        if b["state"] not in ("booked", "confirmed") or not s: return {"ok": False, "slots": self.slot_list(c)[:4], "say": "That time is not free. Offer another."}
        if self.one("SELECT count(*) n FROM calls WHERE booking_id=? AND outcome LIKE 'moved%'", b["id"])["n"] >= 2:
            return {"ok": False, "say": "This booking has already moved twice. Ask if they can make the current time. If not, use cancel_booking."}
        self.set("bookings", b["id"], slot_id=s["id"], state="booked", updated=self.now()); self.schedule(b, s["start"]); self.outcome(k, f"moved to {when(s['start'])}")
        return {"ok": True, "say": f"Moved to {self.say_when(s['start'])} at {s['centre']}. The code stays {' '.join(b['code'])}."}

    def t_cancel_booking(self, c, k, a):
        b = self.booking(k) if k["booking_id"] else self.one("SELECT * FROM bookings WHERE case_id=? AND donor_id=? AND state IN ('booked','confirmed')", c["id"], k["person_id"])
        if not b or b["state"] not in ("booked", "confirmed"): return {"ok": False, "say": "There is no open booking to cancel."}
        self.drop(b, "cannot come: " + a["reason"]); self.x("UPDATE people SET asked=asked+1 WHERE id=?", b["donor_id"]); self.outcome(k, "cannot come")
        return {"ok": True, "say": "Say that is completely fine, thank them for telling us, and say goodbye."}

    def t_get_case_status(self, c, k, a): return {"ok": True, "say": self.family_status(c, k["purpose"])}
    def t_acknowledge_update(self, c, k, a):
        if k["role"] == "followup_donor" and k["purpose"] != STAND_DOWN: return {"ok": False, "say": "Find out if they are still coming."}
        self.outcome(k, "family informed" if k["role"] == "followup_family" else "told not to travel"); return {"ok": True, "say": "Say goodbye kindly."}
    def t_ask_human(self, c, k, a):
        self.attention(c, f"{k['person_name']}: {a['reason']}")
        return {"ok": True, "say": "Say a human coordinator has been told. For a medical emergency they must speak to the hospital now."}

    # --- background work
    def refresh_stock(self):
        for c in self.q("SELECT * FROM cases WHERE stock_state='wanted' AND state!='closed'"):
            try:
                rows, fetched, source = self.stock_search(c["component"], self.now()); hits = stock.rank(rows, c["blood_group"], self.now()); err = None
            except Exception as e: hits, fetched, source, err = [], None, "unavailable", e
            with self.tx():
                self.x("DELETE FROM stock WHERE case_id=?", c["id"])
                for i, h in enumerate(hits[:12]):
                    self.x("INSERT INTO stock(case_id,rank,centre,address,phone,component,units,updated) VALUES(?,?,?,?,?,?,?,?)", c["id"], i + 1, h["centre"], h["address"], h["phone"], h["component"], h["units"], h["updated"])
                self.set("cases", c["id"], stock_state="done", stock_source=source, stock_fetched=fetched)
                self.log(c["id"], "system", f"Government stock search failed ({err}); calling centres anyway" if err else
                    f"Government stock list ({source}): {len(hits)} Bengaluru listing(s) with {c['blood_group']} updated in the last 48 hours")

    def tick(self):
        self.run_jobs()
        for c in self.q("SELECT id FROM cases WHERE state!='closed'"): self.advance(c["id"])
        self.refresh_stock()
        self.start_calls()
