"""Scripted people for free testing. They use the same tools, through the same checks, as the real voice agents."""
import threading, time
from engine import ACTIVE, IST
from datetime import datetime, timedelta

iso = lambda t: datetime.fromtimestamp(t, IST).strftime("%Y-%m-%d %H:%M")
FIT = dict(age=29, weight_kg=68, days_since_whole_blood=9999, days_since_platelets=9999, unwell_now=False, days_since_painkiller=9999, days_since_antibiotic=9999,
           months_since_tattoo_or_piercing=9999, months_since_surgery_or_tooth_removal=9999, major_surgery=False, recent_infection="none", months_since_infection=9999)

TODAY = ("unwell_now", "days_since_painkiller", "days_since_antibiotic")
BODY = ("age", "weight_kg", "days_since_whole_blood", "days_since_platelets")
def screen(use, **over):
    """The three health steps, in order. `use` calls one tool."""
    a = {**FIT, **over}; r = None
    for name, keys in (("save_donor_body", BODY), ("save_donor_today", TODAY), ("check_eligibility", [x for x in FIT if x not in BODY + TODAY])):
        r = use(name, they_said="I am 29, 68 kilos, and no to the rest.", **{x: a[x] for x in keys})
        if not r["ok"]: break
    return r

def play(e, k, pause):
    lines = []
    def say(who, text): lines.append(f"{who}: {text}"); pause()
    def use(tool_name, **a):
        r = e.tool(tool_name, {"call_ref": k["ref"], **a}); pause(); lines.append(f"assistant: {r['say']}"); return r
    script, role = k["script"] or "ok", k["role"]
    pause()
    if script == "noanswer": return e.end_call(k["id"], "no-answer")
    say("assistant", f"Hello, I am Asha, an AI assistant from RedLine. Am I speaking with {k['person_name']}?")
    if role == "intake":
        base = dict(blood_group="O positive", component="unknown", units=1, needed_by=iso(e.now() + 36 * 3600), contact_name="Ravi" if k["person_name"] == "Family" else k["person_name"], has_doctor_request="yes")
        say("user", "We need O positive platelets, one unit, by tomorrow night. She is at Sakra, in Bellandur."); use("save_request", **base)
        r = use("find_hospital", name="Sakra", area="Bellandur")
        if r["ok"]: say("user", "Yes, that one."); use("choose_hospital", hospital_id=r["hospitals"][0]["hospital_id"])
        else: use("save_unlisted_hospital", name="Sakra", area="Bellandur")
        say("user", "The nurse says the form has SDP written on it."); use("save_request", **{**base, "component": "SDP"})
        say("user", "Yes, everything is correct."); use("confirm_request")
    elif role == "centre" and k["purpose"] == "stock":
        c = e.one("SELECT * FROM cases WHERE id=?", k["case_id"])
        if script == "hold":
            say("user", "Yes, we have two units."); use("record_stock", units_available=2, they_said="Yes, we have two units.")
            say("user", "We can keep one until tonight."); use("record_hold", they_said="We can keep one until tonight.", units=1, hold_until=iso(e.now() + 8 * 3600))
        else:
            say("user", "Sorry, nothing in that group right now."); use("record_stock", units_available=0, they_said="Sorry, nothing in that group right now.")
            if script == "slots":
                first = datetime.fromtimestamp(e.now() + 2 * 3600, IST)
                times = []
                while len(times) < 3 and first.timestamp() < c["needed_by"]:
                    first = first.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
                    if 10 <= first.hour < 17 and first.timestamp() < c["needed_by"]: times.append(first.timestamp())
                say("user", "A donor can come at " + ", ".join(datetime.fromtimestamp(t, IST).strftime("%A %-I %p") for t in times) + "."); use("offer_slots", they_said=lines[-1][6:], times=", ".join(map(iso, times)))
    elif role == "centre":
        b = e.one("SELECT * FROM bookings WHERE id=?", k["booking_id"]); s = "unit_ready" if b["state"] == "donated" else "donated"
        say("user", f"That donor's status is: {s.replace('_', ' ')}."); use("update_donor_status", code=b["code"], status=s, they_said=lines[-1][6:])
    elif role == "donor":
        if script == "declines": say("user", "I am travelling, sorry."); use("decline", reason="travelling")
        else:
            cd = e.one("SELECT checked FROM case_donors WHERE case_id=? AND donor_id=?", k["case_id"], k["person_id"])
            if not cd["checked"]:
                tattoo = script == "tattoo"
                say("user", "I am 29, 68 kilos. " + ("I got a tattoo three months ago." if tattoo else "No illness, medicines, tattoos or surgery."))
                if not screen(use, months_since_tattoo_or_piercing=3 if tattoo else 9999)["eligible"]: return e.end_call(k["id"], "completed", "\n".join(lines))
            r = use("get_free_slots")
            if r["ok"]: say("user", "The first one works."); use("book_slot", slot_id=r["slots"][0]["slot_id"])
    elif role == "followup_donor":
        if "no longer" in k["purpose"]: say("user", "Okay, thanks for telling me."); use("acknowledge_update")
        elif script == "dropout": say("user", "Something came up at work, I cannot come."); use("cancel_booking", reason="work")
        else: say("user", "Yes, I am coming."); use("confirm_coming")
    elif role == "followup_family":
        use("get_case_status"); say("user", "Understood, thank you."); use("acknowledge_update")
    e.end_call(k["id"], "completed", "\n".join(lines))

def dial(e, k, brief, delay=1.2):
    e.set("calls", k["id"], status="active")
    if delay: threading.Thread(target=play, args=(e, k, lambda: time.sleep(delay)), daemon=True).start()
    else: play(e, k, lambda: None)

def auto_staff(e, wait=5):
    """Stands in for centre staff when a simulated case asks for it."""
    for c in e.q("SELECT * FROM cases WHERE auto_centre=1 AND mode='sim' AND state!='closed'"):
        if e.live_calls(c["id"]): continue
        told = e.one("SELECT 1 FROM calls WHERE case_id=? AND role='followup_family' AND outcome IS NOT NULL", c["id"])
        for h in e.q("SELECT * FROM centre_replies WHERE case_id=? AND hold_state='held'", c["id"]):
            if told: e.issue_hold(c["id"], h["centre_id"], "simulated centre staff")
        step = {"confirmed": "arrived", "arrived": "accepted", "accepted": "donated", "donated": "unit_ready", "unit_ready": "issued"}
        for b in e.q("SELECT * FROM bookings WHERE case_id=?", c["id"]):
            if b["state"] in step and e.now() - b["updated"] >= wait and (b["state"] != "unit_ready" or told):
                e.centre_update(b["code"], step[b["state"]], "simulated centre staff")
