"""Collection times, the donation PIN, family updates, two centres at once, distance, incoming calls and what we remember."""
import json, pytest
from helpers import *
from engine import CLOSED, REMIND
P = "+919999999999"
def calls(e, role): return [k for k in e.q("SELECT * FROM calls WHERE role=? AND status!='cancelled' ORDER BY id", role)]
def last(e, role): return {"call_ref": ref(e, role)}
def confirmed(e, units=1, mode="sim"):
    e.new_case("Asha", P if mode == "phone" else "sim-0", mode=mode); run(e, 1); r = last(e, "intake")
    e.tool("save_request", {**r, **REQ, "units": units, "needed_by": soon(e)}); e.tool("choose_hospital", {**r, "hospital_id": 1}); assert e.tool("confirm_request", {**r, "blood_group_word": "orange"})["ok"]; e.end_call(1, "completed"); run(e, 2)
def hold(e, r, frm="now", until=8, units=1): e.tool("record_stock", {**r, "they_said": W, "units_available": 2}); return e.tool("record_hold", {**r, "they_said": W, "units": units, "collect_from": frm, "hold_until": soon(e, until)})

# --- collection
def test_family_hears_where_and_when_to_collect():
    e = make(centres=["hold"]); case(e); run(e, 5); s = json.loads(calls(e, "followup_family")[0]["brief"])["goal"]
    assert "You can collect it from today" in s or "You can collect it from tomorrow" in s; assert "keep it only until" in s
def test_collection_time_is_checked():
    e = silent(); confirmed(e); r = last(e, "centre"); assert not hold(e, r, "unknown")["ok"] and not hold(e, r, soon(e, 9), 8)["ok"]
    late = hold(e, r, soon(e, 40), 50); assert not late["ok"] and "too late" in late["say"]; assert hold(e, r)["ok"]
def test_family_is_reminded_once_before_the_hold_ends():
    e = make(centres=["hold"]); case(e); run(e, 5); e.now.t += 7.4 * 3600; run(e, 10); assert len([k for k in calls(e, "followup_family") if k["purpose"] == REMIND]) == 1
def test_no_reminder_once_collected():
    e = make(centres=["hold"]); case(e); run(e, 5); e.issue_hold(1, 1, "s"); e.now.t += 7.4 * 3600; run(e, 5); assert get(e)["outcome"] == "fulfilled" and REMIND not in [k["purpose"] for k in calls(e, "followup_family")]

# --- the PIN finishes the donation
def test_donation_needs_the_right_pin():
    e, b = booked(); assert e.centre_report(b["id"], "arrived", "s")["ok"] and e.centre_report(b["id"], "accepted", "s")["ok"]
    for pin in (None, "", "0000"): assert not e.centre_report(b["id"], "donated", "s", pin)["ok"]
    assert e.centre_report(b["id"], "donated", "s", " ".join(b["code"]))["ok"]
def test_later_steps_cannot_skip_the_pin():
    for s in ("unit_ready", "issued"): e, b = booked(); assert e.centre_report(b["id"], s, "s")["needs_pin"]
def test_five_wrong_pins_lock_it_and_call_a_person():
    e, b = booked()
    for _ in range(5): e.centre_report(b["id"], "donated", "s", "0000")
    assert not e.centre_report(b["id"], "donated", "s", b["code"])["ok"] and "Five wrong PINs" in get(e)["attention"]
def status_call(e, b): e.dialer = lambda e, k, x: e.set("calls", k["id"], status="active"); e.queue_call(get(e), "centre", "status", 1, e.person(1), b["id"]); run(e, 1); return last(e, "centre")
def test_centre_agent_is_never_told_the_pin():
    e, b = booked(); run(e, 3); status_call(e, b); k = calls(e, "centre")[-1]; assert b["code"] not in k["brief"] and " ".join(b["code"]) not in k["brief"]
def test_donated_without_pin_on_a_call_is_kept_but_not_counted():
    e, b = booked(); run(e, 3); r = status_call(e, b); a = e.tool("update_donor_status", {**r, "they_said": W, "pin": "unknown", "status": "donated"}); assert not a["ok"] and b["code"] not in json.dumps(a)
    assert e.one("SELECT state FROM bookings")["state"] == "accepted" and "has not given the donor's PIN" in get(e)["attention"]
    assert e.tool("update_donor_status", {**r, "they_said": W, "pin": b["code"], "status": "donated"})["ok"] and e.one("SELECT state FROM bookings")["state"] == "donated"

# --- keeping the family posted
def test_family_hears_the_plan_once_then_again_only_if_it_changes():
    e = make(donors=("dropout", "ok")); case(e); run(e, 25); a = [k for k in calls(e, "followup_family") if k["purpose"].startswith("arranged:")]
    assert len(a) == 2 and "The plan has changed" not in a[0]["brief"] and "The plan has changed" in a[1]["brief"] and "earliest it could be ready" in a[1]["brief"]
def test_plan_call_waits_until_every_unit_is_arranged():
    e = silent(donors=("ok", "ok")); confirmed(e, units=2); r = last(e, "centre"); e.tool("record_stock", {**r, "they_said": W, "units_available": 0}); e.tool("offer_slots", {**r, "they_said": W, "times": f"{soon(e, 3)}, {soon(e, 4)}"}); e.end_call(2, "completed"); run(e, 2)
    d = calls(e, "donor"); assert len(d) == 2
    for i, k in enumerate(d):
        x = {"call_ref": k["ref"]}; assert screen(e, k["ref"])["eligible"]; assert e.tool("book_slot", {**x, "slot_id": e.tool("get_free_slots", x)["slots"][0]["slot_id"]})["ok"]; e.end_call(k["id"], "completed"); run(e, 1)
        assert bool(calls(e, "followup_family")) == (i == 1)

# --- two centres at the same time
def test_two_centres_are_called_at_once_and_only_one_hold_is_kept():
    e = silent(centres=("x", "x", "x")); confirmed(e); cs = calls(e, "centre"); assert len(cs) == 2
    a, b = ({"call_ref": k["ref"]} for k in cs); assert hold(e, a)["ok"]; assert "Another centre" in e.tool("record_stock", {**b, "they_said": W, "units_available": 1})["say"] and not hold(e, b)["ok"]
    e.end_call(cs[0]["id"], "completed"); e.end_call(cs[1]["id"], "completed"); run(e, 3); assert len(calls(e, "centre")) == 2 and e.facts(get(e))["held"] == 1
def test_two_centres_can_share_a_bigger_need():
    e = silent(centres=("x", "x")); confirmed(e, units=3); a, b = ({"call_ref": k["ref"]} for k in calls(e, "centre")); assert hold(e, a, units=2)["ok"] and hold(e, b, units=2)["ok"]; assert e.facts(get(e))["held"] == 3

# --- distance
def test_nearest_centre_to_the_hospital_is_called_first():
    for hosp, first in ((1, "C1"), (2, "C0")):
        e = silent(centres=("x", "x"), max_calls=1); e.x("UPDATE people SET area='KR Market' WHERE name='C0'"); e.x("UPDATE people SET area='Bellandur' WHERE name='C1'")
        case(e); run(e, 1); r = last(e, "intake"); e.tool("save_request", {**r, **REQ, "needed_by": soon(e)}); e.tool("choose_hospital", {**r, "hospital_id": hosp}); e.tool("confirm_request", {**r, "blood_group_word": "orange"}); e.end_call(1, "completed"); run(e, 2)
        assert calls(e, "centre")[0]["person_name"] == first
def test_donors_are_ranked_by_the_trip_to_the_centre():
    e = make(donors=("ok", "ok")); e.x("UPDATE people SET area='KR Market' WHERE name IN ('C0','D1')"); e.x("UPDATE people SET area='Bellandur' WHERE name='D0'"); case(e); run(e, 4)
    assert calls(e, "donor")[0]["person_name"] == "D1" and "from C0" in e.one("SELECT why FROM case_donors WHERE rank=1")["why"]

# --- people who ring us
def test_new_family_rings_and_gets_a_case():
    e = silent(); b = e.answer("09999999999", "x1"); assert get(e)["contact_phone"] == P and "They called us" in b["goal"]; assert e.answer(P, "x1") == b and len(e.q("SELECT * FROM cases")) == 1
    assert e.tool("save_request", {"call_ref": b["call_ref"], **REQ, "needed_by": soon(e)})["ok"]; run(e, 2); assert len(e.q("SELECT * FROM calls")) == 1
def test_dropped_request_call_is_rung_back_with_what_we_know():
    e = silent(); b = e.answer(P, "x1"); e.tool("save_request", {"call_ref": b["call_ref"], **REQ, "needed_by": soon(e)}); e.end_call(1, "completed", "user: hello"); run(e, 2); k = calls(e, "intake")[-1]; assert k["direction"] == "out" and "O+" in json.loads(k["brief"])["already_known"]
def test_silent_or_wrong_call_is_not_rung_back():
    e = silent(); e.answer(P, "x1"); e.end_call(1, "completed", ""); run(e, 5); assert get(e)["outcome"] == "cancelled" and len(e.q("SELECT * FROM calls")) == 1
def test_hidden_number_must_give_one():
    e = silent(); b = e.answer("anonymous", "x1"); r = {"call_ref": b["call_ref"]}; e.tool("save_request", {**r, **REQ, "needed_by": soon(e)}); e.tool("choose_hospital", {**r, "hospital_id": 1}); assert "mobile number" in e.tool("confirm_request", {**r, "blood_group_word": "orange"})["still_needed"][0]
    assert not e.tool("remember", {**r, "topic": "callback_number", "detail": "12345"})["ok"]; e.tool("remember", {**r, "topic": "callback_number", "detail": "99999 99999"}); assert e.tool("confirm_request", {**r, "blood_group_word": "orange"})["ok"] and get(e)["contact_phone"] == P
def test_family_rings_back_for_news_and_is_not_rung_with_the_same_news():
    e = silent(); confirmed(e, mode="phone"); r = last(e, "centre"); hold(e, r); b = e.answer(P, "x2"); x = {"call_ref": b["call_ref"]}; assert len(e.q("SELECT * FROM cases")) == 1
    assert "is holding 1" in e.tool("get_case_status", x)["say"]; e.tool("acknowledge_update", x); e.end_call(e.one("SELECT id FROM calls WHERE execution_id='x2'")["id"], "completed"); e.end_call(2, "completed"); run(e, 5); assert len(calls(e, "followup_family")) == 1
def test_family_rings_to_change_the_request():
    e = silent(); confirmed(e, mode="phone"); x = {"call_ref": e.answer(P, "x2")["call_ref"]}; assert not e.tool("change_request", {**x, "units": 0, "needed_by": "unknown"})["ok"]; assert e.tool("change_request", {**x, "units": 2, "needed_by": "unknown"})["ok"] and get(e)["units"] == 2
    hold(e, last(e, "centre"), units=2); assert not e.tool("change_request", {**x, "units": 1, "needed_by": "unknown"})["ok"] and "already arranged" in get(e)["attention"]
def test_donor_rings_to_cancel_and_is_not_rung_back():
    e, b = booked(); e.x("UPDATE people SET line='phone', phone=? WHERE id=?", P, b["donor_id"]); e.x("UPDATE cases SET mode='phone', contact_phone='+918888888888'"); e.dialer = lambda e, k, x: e.set("calls", k["id"], status="active")
    x = {"call_ref": e.answer(P, "x3")["call_ref"]}; assert not e.tool("cancel_request", {**x, "reason": "x"})["ok"]; n = len(calls(e, "followup_donor")); e.end_call(e.one("SELECT id FROM calls WHERE execution_id='x3'")["id"], "completed"); run(e, 1)
    assert len([k for k in calls(e, "followup_donor") if k["purpose"] == "they called us"]) == 1; x = {"call_ref": e.answer(P, "x4")["call_ref"]}; assert e.tool("cancel_booking", {**x, "reason": "ill"})["ok"]

# --- what we remember
def test_family_is_not_asked_twice_and_donors_never_hear_family_details():
    e = silent(); case(e); run(e, 1); r = last(e, "intake"); e.tool("remember", {**r, "topic": "ward", "detail": "ICU 2, bed 7"}); e.tool("remember", {**r, "topic": "ward", "detail": "ICU 3"}); to = e.q("SELECT * FROM notes"); assert [n["text"] for n in to] == ["ICU 3"]
    e.tool("save_request", {**r, **REQ, "needed_by": soon(e)}); e.tool("choose_hospital", {**r, "hospital_id": 1}); e.tool("confirm_request", {**r, "blood_group_word": "orange"}); e.end_call(1, "completed"); run(e, 2); r = last(e, "centre"); e.tool("remember", {**r, "topic": "visit_instructions", "detail": "use gate 2"}); hold(e, r); e.end_call(2, "completed"); run(e, 2)
    f = calls(e, "followup_family")[0]["brief"]; assert "ICU 3" in f and "gate 2" in f and not any("ICU" in (k["brief"] or "") for k in calls(e, "centre"))
def test_private_matters_are_never_kept():
    e = silent(); case(e); run(e, 1); assert not e.tool("remember", {**last(e, "intake"), "topic": "other", "detail": "she is HIV positive"})["ok"] and not e.q("SELECT * FROM notes")
def test_language_is_learned_from_the_call():
    e = silent(); confirmed(e, mode="phone"); e.x("UPDATE calls SET line='phone' WHERE id=2"); e.end_call(2, "completed", "user: हमारे पास अभी कुछ नहीं है, कल सुबह ग्यारह बजे डोनर आ सकता है"); assert "Hindi" in e.one("SELECT text FROM notes WHERE topic='language' AND person_id IS NOT NULL")["text"]
def test_new_donor_rescues_a_case_that_ran_out():
    e = make(donors=()); case(e); run(e, 8); assert get(e)["blocked"] and "No more matching" in get(e)["attention"]
    pid = e.x("INSERT INTO people(kind,name,phone,script,area,blood_group,sex,age,weight) VALUES('donor','New','n','ok','Y','O+','M',30,70)"); e.person_added(pid); run(e, 8); assert e.one("SELECT * FROM bookings")["donor_id"] == pid

# --- the blood group letter (real call, 19 Dec 12:27: "no, ... positive I said" was saved as A positive)
def test_blood_group_letter_must_be_checked_with_a_word():
    e = silent(); case(e); run(e, 1); r = last(e, "intake"); e.tool("save_request", {**r, **REQ, "blood_group": "A positive", "needed_by": soon(e)}); e.tool("choose_hospital", {**r, "hospital_id": 1})
    for w in ("", "yes", "orange"): x = e.tool("confirm_request", {**r, "blood_group_word": w}); assert not x["ok"] and "O as in orange" in x["say"]
    e.tool("save_request", {**r, **REQ, "blood_group": "O positive", "needed_by": soon(e)}); assert e.tool("confirm_request", {**r, "blood_group_word": "ऑरेंज"})["ok"]
def test_ab_is_not_confused_with_a_or_b():
    from engine import spelled
    assert spelled("AB-", "apple and ball") and not spelled("A+", "apple and ball") and not spelled("B+", "apple, ball") and spelled("B-", "ball")
def test_invented_letter_check_is_caught_after_the_call():
    for said, flagged in (("assistant: O positive, right?\nuser: yes", True), ("assistant: O as in orange?\nuser: yes orange", False)):
        e = silent(); e.new_case("Asha", P, mode="phone"); run(e, 1); r = last(e, "intake"); e.tool("save_request", {**r, **REQ, "needed_by": soon(e)}); e.tool("choose_hospital", {**r, "hospital_id": 1}); e.tool("confirm_request", {**r, "blood_group_word": "orange"}); e.end_call(1, "completed", said)
        assert ("was not checked" in (get(e)["attention"] or "")) == flagged

def test_opening_hours_become_several_start_times():  # real call, 19 Dec: "between eleven to five" saved only 5 PM, the closing time
    from datetime import datetime, timedelta
    from engine import IST
    e = silent(); e.now.t = datetime(2027, 1, 5, 12, 31, tzinfo=IST).timestamp(); confirmed(e); r = last(e, "centre"); e.tool("record_stock", {**r, "they_said": W, "units_available": 0})
    ask = lambda t: e.tool("offer_slots", {**r, "they_said": "between eleven to five", "times": t}); hours = lambda: [datetime.fromtimestamp(s["start"], IST).strftime("%H:%M") for s in e.q("SELECT start FROM slots ORDER BY start")]
    assert ask("2027-01-05 11:00 to 2027-01-05 17:00")["ok"] and hours() == ["14:00", "15:00"]; assert ask("2027-01-06 10:00 to 2027-01-06 13:00, 2027-01-06 16:00")["ok"] and hours() == ["10:00", "11:00", "16:00"]
    assert not ask("2027-01-05 11:00 to 2027-01-05 13:00")["ok"]
