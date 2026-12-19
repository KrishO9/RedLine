"""Named real-life situations. Found a new one? Add a test here first, then fix the code."""
from datetime import datetime
from engine import IST
import threading
from helpers import *
from engine import CHANGED

def purposes(e): return [k["purpose"] for k in e.q("SELECT purpose FROM calls WHERE status!='cancelled' ORDER BY id")]
def family_call(e, status="completed"):
    """Reach the moment the family is on the phone hearing a centre is holding a unit."""
    case(e); run(e, 1); r = {"call_ref": ref(e, "intake")}; e.tool("save_request", {**r, **REQ, "needed_by": soon(e)}); e.tool("choose_hospital", {**r, "hospital_id": 1}); e.tool("confirm_request", {**r, "blood_group_word": "orange"}); e.end_call(1, status); run(e, 3)
    r = {"call_ref": ref(e, "centre")}; e.tool("record_stock", {"they_said": W, **r, "units_available": 1}); e.tool("record_hold", {"they_said": W, **r, "units": 1, "collect_from": "now", "hold_until": soon(e, 5)}); e.end_call(2, status); run(e, 2)
    return {"call_ref": ref(e, "followup_family")}

# --- the family
def test_wrong_number_on_first_call_is_never_redialled():
    e = silent(); case(e); run(e, 1); e.tool("do_not_call", {"call_ref": ref(e, "intake"), "reason": "wrong_number"}); e.end_call(1, "completed"); run(e, 20)
    assert len(e.q("SELECT * FROM calls")) == 1 and "number is wrong" in get(e)["attention"]
def test_family_stops_the_search_and_donor_is_told():
    e, b = booked(); run(e, 3); c = get(e); e.dialer = lambda e, k, x: e.set("calls", k["id"], status="active")
    e.queue_call(c, "followup_family", "nothing confirmed yet", 1); run(e, 1)
    e.tool("cancel_request", {"call_ref": ref(e, "followup_family"), "reason": "not given"}); run(e, 3)
    assert get(e)["outcome"] == "cancelled" and "no longer needed" in purposes(e) and "search ended" not in purposes(e)
def test_family_not_reachable_is_flagged():
    e = make(centres=["hold"]); case(e); run(e, 3); e.dialer = lambda e, k, x: e.end_call(k["id"], "no-answer"); run(e, 6)
    assert "Could not reach the family" in (get(e)["attention"] or "")
def test_deadline_in_the_past_is_refused():
    e = silent(); case(e); run(e, 1); assert not e.tool("save_request", {"call_ref": ref(e, "intake"), **REQ, "needed_by": soon(e, -3)})["ok"]
def test_no_doctor_request_cannot_be_confirmed():
    e = silent(); case(e); run(e, 1); r = {"call_ref": ref(e, "intake")}; e.tool("save_request", {**r, **REQ, "has_doctor_request": "no", "needed_by": soon(e)}); e.tool("choose_hospital", {**r, "hospital_id": 1}); assert not e.tool("confirm_request", {**r, "blood_group_word": "orange"})["ok"]
def test_patient_name_is_never_asked_for():
    import tools; assert not any("patient_name" in t[3] for t in tools.TOOLS.values())

# --- the centre
def test_centre_withdraws_hold_after_family_was_told():
    e = silent(); r = family_call(e); e.tool("acknowledge_update", r); e.end_call(3, "completed"); assert e.release_hold(1, 1, "staff")["ok"]; run(e, 2)
    assert CHANGED in purposes(e) and "no longer being held" in e.tool("get_case_status", {"call_ref": ref(e, "followup_family")})["say"]
def test_centre_cannot_hold_more_than_it_has():
    e = silent(); case(e); run(e, 1); r = {"call_ref": ref(e, "intake")}; e.tool("save_request", {**r, **REQ, "units": 3, "needed_by": soon(e)}); e.tool("choose_hospital", {**r, "hospital_id": 1}); e.tool("confirm_request", {**r, "blood_group_word": "orange"}); e.end_call(1, "completed"); run(e, 3)
    r = {"call_ref": ref(e, "centre")}; assert not e.tool("record_hold", {"they_said": W, **r, "units": 1, "hold_until": soon(e, 5)})["ok"]
    e.tool("record_stock", {"they_said": W, **r, "units_available": 1}); assert not e.tool("record_hold", {"they_said": W, **r, "units": 2, "hold_until": soon(e, 5)})["ok"]
def test_part_held_part_donated():
    e = make(["ok"], ["hold", "slots"]); case(e); run(e, 1); e.x("UPDATE cases SET units=2"); run(e, 12)
    f = e.facts(get(e)); assert (f["held"], f["active"]) == (1, 1)
def test_slot_too_late_for_testing_warns():
    e = silent(); case(e); run(e, 1); r = {"call_ref": ref(e, "intake")}; e.tool("save_request", {**r, **REQ, "needed_by": soon(e, 10)}); e.tool("choose_hospital", {**r, "hospital_id": 1}); e.tool("confirm_request", {**r, "blood_group_word": "orange"}); e.end_call(1, "completed"); run(e, 3)
    e.tool("record_stock", {"they_said": W, "call_ref": ref(e, "centre"), "units_available": 0}); e.tool("offer_slots", {"they_said": W, "call_ref": ref(e, "centre"), "times": soon(e, 4)}); assert get(e)["late_risk"] and "12 to 24 hours" in get(e)["attention"]
def test_code_for_another_centre_is_refused_by_phone():
    e = make(["ok"], ["slots", "none"]); case(e); run(e, 6); b = e.one("SELECT * FROM bookings"); e.dialer = lambda e, k, x: e.set("calls", k["id"], status="active")
    e.queue_call(get(e), "centre", "status", 1, e.person(2), b["id"]); run(e, 1); assert not e.tool("update_donor_status", {"they_said": W, "call_ref": ref(e, "centre"), "code": b["code"], "status": "donated"})["ok"]

# --- the donor
def test_donor_arrives_early_so_no_follow_up_call():
    e, b = booked(); e.centre_update(b["code"], "arrived", "staff"); run(e, 6); assert "are you coming" not in purposes(e)
def test_donor_hangs_up_after_booking_keeps_the_booking():
    e = silent(); to_donor(e); r = {"call_ref": ref(e, "donor")}; screen(e, r["call_ref"]); s = e.tool("get_free_slots", r)["slots"][0]["slot_id"]
    e.tool("book_slot", {**r, "slot_id": s}); e.end_call(3, "failed"); assert e.one("SELECT state FROM bookings")["state"] == "booked"
def test_two_donors_pick_the_same_slot_at_once():
    e = make(["x", "x"]); e.dialer = lambda e, k, b: simulate.dial(e, k, b, 0) if k["role"] in ("intake", "centre") else e.set("calls", k["id"], status="active")
    case(e); run(e, 1); e.x("UPDATE cases SET units=2"); run(e, 4); refs = [k["ref"] for k in e.q("SELECT ref FROM calls WHERE role='donor' AND status='active'")]; assert len(refs) == 2
    for r in refs: screen(e, r)
    slot = e.tool("get_free_slots", {"call_ref": refs[0]})["slots"][0]["slot_id"]; got = []
    ts = [threading.Thread(target=lambda r=r: got.append(e.tool("book_slot", {"call_ref": r, "slot_id": slot})["ok"])) for r in refs]; [t.start() for t in ts]; [t.join() for t in ts]
    assert sorted(got) == [False, True]
def test_agent_repeats_a_tool_call():
    e = silent(); to_donor(e); r = {"call_ref": ref(e, "donor")}; screen(e, r["call_ref"]); s = e.tool("get_free_slots", r)["slots"][0]["slot_id"]
    a, b = (e.tool("book_slot", {**r, "slot_id": s}) for _ in range(2)); assert a["code"] == b["code"] and len(e.q("SELECT * FROM bookings")) == 1
def test_donor_offers_money_question_goes_to_a_person():
    e = silent(); to_donor(e); assert e.tool("ask_human", {"call_ref": ref(e, "donor"), "reason": "asked for payment"})["ok"] and "payment" in get(e)["attention"]

# --- the system itself
def test_restart_in_the_middle_keeps_everything(tmp_path):
    p = str(tmp_path / "a.db"); d = lambda e, k, b: simulate.dial(e, k, b, 0); kw = dict(clock=Clock(), dialer=d, stock_search=lambda c, n: (ROWS, n, "live"), directory=DIR)
    e = Engine(p, **kw); e.x("INSERT INTO people(kind,name,phone,script,area,rank) VALUES('centre','C','c','slots','X',1)"); e.x("INSERT INTO people(kind,name,phone,script,area,km,blood_group,sex,age,weight) VALUES('donor','D','d','ok','Y',1,'O+','M',30,70)")
    case(e); run(e, 2); e.db.close(); e = Engine(p, **kw); run(e, 10); assert e.one("SELECT state FROM bookings")["state"] == "confirmed"
def test_old_saved_database_gets_new_columns(tmp_path):
    import sqlite3; p = str(tmp_path / "old.db"); d = sqlite3.connect(p); d.execute("CREATE TABLE cases(id INTEGER PRIMARY KEY, code TEXT, state TEXT DEFAULT 'new')"); d.execute("INSERT INTO cases(code) VALUES('EK-1')"); d.commit(); d.close()
    c = Engine(p).one("SELECT * FROM cases"); assert c["code"] == "EK-1" and c["round"] == 1
def test_phone_service_down_retries_then_asks_a_person():
    def broken(e, k, b): raise RuntimeError("Bolna answered 500")
    e = make(); e.dialer = broken; case(e); run(e, 6); assert len(e.q("SELECT * FROM calls")) == 2 and get(e)["blocked"]
def test_garbage_from_the_agent_never_crashes():
    import tools
    for role in ("intake", "centre", "donor"):
        e = silent(); to_donor(e) if role == "donor" else (case(e), run(e, 1)); r = ref(e, "donor" if role == "donor" else "intake")
        for n, t in tools.TOOLS.items():
            for v in (None, "", "%(x)s", "अनजान", "'; DROP TABLE cases;--", "9" * 30, -5, {"a": 1}, [1]): assert "say" in e.tool(n, {"call_ref": r, **{p: v for p in t[3]}})
def test_donor_cannot_keep_moving_the_booking():
    e, _ = booked(); moved = []
    e.dialer = lambda e, k, x: (moved.append(e.tool("reschedule", {"call_ref": k["ref"], "slot_id": e.tool("get_free_slots", {"call_ref": k["ref"]})["slots"][0]["slot_id"]})["ok"]), e.tool("confirm_coming", {"call_ref": k["ref"]}) if not moved[-1] else 0, e.end_call(k["id"], "completed"))
    run(e, 15); assert moved == [True, True, False]

# --- real call 2: the hospital was misheard twice and "Stop" was taken as "never call again"
def test_misheard_hospital_is_still_offered():
    for heard in ("Takara Hospital", "Saakara Hospital", "Sakra"):
        e = silent(); case(e); run(e, 1); assert "Sakra World Hospital" in e.tool("find_hospital", {"call_ref": ref(e, "intake"), "name": heard, "area": "Bellandur"})["say"], heard
def test_unclear_hospital_without_area_asks_for_the_area():
    e = silent(); case(e); run(e, 1); assert "which area" in e.tool("find_hospital", {"call_ref": ref(e, "intake"), "name": "Saakara Hospital", "area": "unknown"})["say"]
def test_hospital_question_is_not_repeated_forever():
    e = silent(); case(e); run(e, 1); r = {"call_ref": ref(e, "intake"), "name": "Zorblax", "area": "Bellandur"}; e.tool("find_hospital", r); assert "Do not ask for the name again" in e.tool("find_hospital", r)["say"]
def test_stop_ends_the_call_without_redial_or_permanent_block():
    e = silent(); case(e); run(e, 1); e.tool("stop_for_now", {"call_ref": ref(e, "intake")}); e.end_call(1, "completed"); run(e, 10); assert len(e.q("SELECT * FROM calls")) == 1 and not get(e)["contact_dnc"]
    with e.tx(): e.new_round(get(e), "coordinator")
    run(e, 1); assert len(e.q("SELECT * FROM calls")) == 2

# --- real call 3: the centre said only "today", and the agent skipped the stock question and invented 10 AM
def centre_call(units=1):
    e = silent(); case(e); run(e, 1); r = {"call_ref": ref(e, "intake")}; e.tool("save_request", {**r, **REQ, "units": units, "needed_by": soon(e)}); e.tool("choose_hospital", {**r, "hospital_id": 1}); e.tool("confirm_request", {**r, "blood_group_word": "orange"}); e.end_call(1, "completed"); run(e, 3)
    return e, {"call_ref": ref(e, "centre")}
def test_times_refused_before_the_stock_question():
    e, r = centre_call(); assert "ask if they have it" in e.tool("offer_slots", {**r, "they_said": "at 11", "times": soon(e, 8)})["say"]
def test_today_is_not_a_time():
    e, r = centre_call(); e.tool("record_stock", {**r, "they_said": "no", "units_available": 0})
    for words in ("today", "आज", "unknown", ""): assert not e.tool("offer_slots", {**r, "they_said": words, "times": soon(e, 8)})["ok"]
    for words in ("today at 11", "आज ग्यारह बजे"): assert e.tool("offer_slots", {**r, "they_said": words, "times": soon(e, 8)})["ok"]
def test_corrected_times_replace_the_wrong_ones():
    e, r = centre_call(); e.tool("record_stock", {**r, "they_said": "no", "units_available": 0}); e.tool("offer_slots", {**r, "they_said": "at 10", "times": soon(e, 7)}); e.tool("offer_slots", {**r, "they_said": "no, 11 and 12", "times": soon(e, 8) + ", " + soon(e, 9)}); assert len(e.q("SELECT * FROM slots")) == 2
def test_invented_answers_are_undone_after_the_call():
    e, r = centre_call(); e.tool("record_stock", {**r, "they_said": "we have none", "units_available": 0}); e.tool("offer_slots", {**r, "they_said": "come at ten", "times": soon(e, 7)})
    e.end_call(2, "completed", "assistant: which times?\nuser: we have none\nuser: today"); assert not e.q("SELECT * FROM slots") and "does not show staff saying it" in get(e)["attention"]
def test_invented_hold_is_undone():
    e, r = centre_call(); e.tool("record_stock", {**r, "they_said": "yes two", "units_available": 2}); e.tool("record_hold", {**r, "they_said": "we will keep it till evening", "units": 1, "hold_until": soon(e, 5)})
    e.end_call(2, "completed", "user: yes two\nuser: call later"); assert e.facts(get(e))["held"] == 0
def test_one_free_time_means_one_donor_call():
    e, r = centre_call(units=2); e.x("INSERT INTO people(kind,name,phone,script,area,km,blood_group,sex,age,weight) VALUES('donor','E','e','x','Y',1,'O+','M',30,70)")
    e.tool("record_stock", {**r, "they_said": W, "units_available": 0}); e.tool("offer_slots", {**r, "they_said": W, "times": soon(e, 8)}); e.end_call(2, "completed", "user: " + W); run(e, 3); assert len(e.live_calls(1, "donor")) == 1
def test_willing_donor_without_a_time_is_kept_as_backup():
    e = silent(); to_donor(e); r = {"call_ref": ref(e, "donor")}; screen(e, r["call_ref"]); e.x("DELETE FROM slots"); e.tool("get_free_slots", r); e.end_call(3, "completed"); assert donors(e) == ["standby"]
def test_family_update_says_how_many_and_when():  # real call 4
    e, b = booked(); e.x("UPDATE cases SET units=2"); s = e.family_status(get(e)); assert "1 of the 2" in s and "donation planned for" in s and "1 more" in s and "12 to 24 hours" in s
def test_placeholder_name_is_replaced_by_the_real_one():
    e = silent(); cid = e.new_case("Family", "sim-0"); run(e, 1); e.tool("save_request", {"call_ref": ref(e, "intake"), **REQ, "contact_name": "unknown", "needed_by": soon(e)}); assert any("first name" in m for m in e.missing(get(e)))

# --- real calls 11 and 12: a returning donor, then a donor who drops out
def test_returning_donor_is_asked_if_anything_changed():
    e = silent(); to_donor(e); r = {"call_ref": ref(e, "donor")}; screen(e, r["call_ref"]); k = e.one("SELECT * FROM calls WHERE role='donor'"); assert "Ask the other health questions again" in e.brief(k)["already_known"]
def test_donor_who_is_now_unwell_cannot_book_on_the_old_check():
    e = silent(); to_donor(e); r = {"call_ref": ref(e, "donor")}; screen(e, r["call_ref"]); s = e.tool("get_free_slots", r)["slots"][0]["slot_id"]
    assert not screen(e, r["call_ref"], unwell_now=True)["eligible"]; assert not e.tool("book_slot", {**r, "slot_id": s})["ok"]
def test_single_free_time_is_not_offered_as_a_choice():
    e = silent(); to_donor(e); assert "do not ask which" in e.tool("get_free_slots", {"call_ref": ref(e, "donor")})["say"]
def test_dropout_frees_the_time_and_calls_a_backup():
    e, b = booked(); e.x("INSERT INTO people(kind,name,phone,script,area,km,blood_group,sex,age,weight) VALUES('donor','E','e','ok','Y',9,'O+','M',30,70)")
    e.dialer = lambda e, k, b: e.set("calls", k["id"], status="active"); e.x("UPDATE calls SET status='completed' WHERE status IN ('queued','dialing','active')"); e.x("INSERT INTO calls(case_id,person_id,role,purpose,booking_id,ref,phone,line,person_name,status,attempt,created,not_before) VALUES(1,?,'followup_donor','are you coming',?,'zz','d0','sim','D0','active',1,?,?)", b["donor_id"], b["id"], e.now(), e.now())
    assert e.tool("cancel_booking", {"call_ref": "zz", "reason": "not given"})["ok"]; assert e.one("SELECT state FROM bookings WHERE id=?", b["id"])["state"] == "cancelled" and len(e.free_slots(1)) >= 1
def test_code_is_needed_for_arrival_and_dies_with_the_booking():
    e, b = booked(); assert not e.centre_update("0000", "arrived", "t")["ok"]; assert e.centre_update(b["code"], "arrived", "t")["ok"]
    e, b = booked(); e.x("UPDATE bookings SET state='cancelled'"); assert not e.centre_update(b["code"], "arrived", "t")["ok"]
def test_simulated_case_with_the_default_name_reaches_a_booking():  # broke once, when "Family" stopped counting as a name
    e = make(); e.new_case("Family", "sim-0"); run(e, 6); assert get(e)["confirmed"] and get(e)["contact_name"] == "Ravi" and e.q("SELECT * FROM bookings")

# --- real call 13: the agent asked only age and weight, then invented every health answer
def phone_donor():
    e = silent(); to_donor(e); e.x("UPDATE calls SET line='phone' WHERE role='donor'"); return e, ref(e, "donor")
def test_missing_health_answers_are_asked_for_and_the_rest_is_kept():
    e = silent(); to_donor(e); r = ref(e, "donor"); x = screen(e, r, weight_kg="unknown", recent_infection="unknown")
    assert not x["ok"] and x["still_needed"] == ["their weight", "dengue, malaria or typhoid in the last year"] and not e.tool("book_slot", {"call_ref": r, "slot_id": 1})["ok"]
    x = e.tool("check_eligibility", {"call_ref": r, "they_said": "68, no", "weight_kg": "68", "recent_infection": "none"}); assert x["eligible"] and x["slots"]
def test_donor_is_asked_their_own_blood_group():  # two real calls never asked it
    e = silent(); to_donor(e); x = screen(e, ref(e, "donor"), blood_group="unknown"); assert x["still_needed"] == ["their own blood group"]
    import bolna; assert "Ask their blood group first" in bolna.ROLES["donor"][1]
def test_donor_with_another_blood_group_is_checked_twice_then_not_booked():
    e = silent(); to_donor(e); r = ref(e, "donor"); x = screen(e, r, blood_group="A+"); assert not x["ok"] and "Our record" in x["say"]
    x = screen(e, r, blood_group="A positive"); assert x["eligible"] is False and donors(e) == ["ineligible"] and e.one("SELECT blood_group g FROM people WHERE kind='donor'")["g"] == "A+"
def test_misheard_donor_blood_group_can_be_corrected():
    e = silent(); to_donor(e); r = ref(e, "donor"); screen(e, r, blood_group="A+"); assert screen(e, r, blood_group="O+")["eligible"]
def test_unasked_health_topics_are_flagged_after_the_call():
    e, r = phone_donor()
    def use(n, **a): e.now.t += 8; return e.tool(n, {"call_ref": r, **a})
    simulate.screen(use); e.end_call(3, "completed", "assistant: your age and your weight?\nuser: 31 and 60"); assert "was not asked about: blood group, fever" in get(e)["attention"] and not e.one("SELECT checked FROM case_donors")["checked"]
def test_fully_asked_call_is_not_flagged():
    e, r = phone_donor()
    def use(n, **a): e.now.t += 8; return e.tool(n, {"call_ref": r, **a})
    simulate.screen(use); e.end_call(3, "completed", "assistant: your blood group? fever or cough? any painkiller?\nuser: no\nassistant: tattoo, surgery, dengue?\nuser: no"); assert "not asked" not in (get(e)["attention"] or "")
def test_kannada_call_is_passed_to_a_person_not_marked_as_skipped():
    e, r = phone_donor(); screen(e, r); e.end_call(3, "completed", "assistant: ಇವತ್ತು ಜ್ವರ ಅಥವಾ ಕೆಮ್ಮು ಇದೆಯಾ?\nuser: ಇಲ್ಲ, ನಾನು ಚೆನ್ನಾಗಿದ್ದೇನೆ, ನಾಳೆ ಬರ್ತೀನಿ, ಬೆಳಿಗ್ಗೆ ಹತ್ತು ಗಂಟೆಗೆ, ಎಲ್ಲಿಗೆ ಬರಬೇಕು ಅಂತ ಹೇಳಿ, ನನ್ನ ಮನೆ ವೈಟ್‌ಫೀಲ್ಡ್ ಹತ್ತಿರ ಇದೆ")
    assert "in Kannada" in get(e)["attention"] and e.one("SELECT checked c FROM case_donors")["c"] and "mostly Kannada" in e.one("SELECT text d FROM notes WHERE topic='language'")["d"]
def test_spoken_times_say_today_and_tomorrow():
    e = make(); t = datetime(2026, 12, 19, 3, 50, tzinfo=IST).timestamp(); e.now.t = t; assert e.say_when(t + 7 * 3600).startswith("today") and e.say_when(t + 31 * 3600).startswith("tomorrow") and e.say_when(t + 72 * 3600).startswith("Tue")

def test_one_phone_can_play_every_role_one_call_at_a_time():
    """The order of calls in `real_test.sh full`: nothing rings while another call to the same phone is live."""
    rang = []
    def dialer(e, k, b):
        if k["line"] == "phone": assert not e.one("SELECT 1 FROM calls WHERE line='phone' AND status='active'"); rang.append(k["role"])
        e.set("calls", k["id"], status="active"); simulate.play(e, k, lambda: setattr(e.now, "t", e.now.t + 5))  # people take time to answer
    e = make(donors=("ok", "ok"), centres=("slots", "none"), max_calls=1); e.dialer = dialer
    e.x("UPDATE people SET line='phone', phone='+919999999999' WHERE name IN ('C0','D0')"); e.x("UPDATE people SET came=9, asked=9 WHERE name='D0'")
    e.new_case("Family", "+919999999999", mode="phone"); run(e, 20)
    assert rang[:3] == ["intake", "centre", "donor"] and sorted(rang[3:]) == ["followup_donor", "followup_family"]
    b = e.one("SELECT * FROM bookings"); assert b["state"] == "confirmed" and b["donor_id"] == e.one("SELECT id FROM people WHERE name='D0'")["id"]
    for s in ("arrived", "accepted", "donated", "unit_ready"): assert e.centre_update(b["code"], s, "centre staff")["ok"]
    run(e, 4); assert rang[-1] == "followup_family" and len(rang) == 6
