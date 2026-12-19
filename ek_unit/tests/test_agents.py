"""The Bolna agents must match the code they talk to. Catches mismatches before a real call does."""
import json, re, bolna, tools
from engine import DID, Engine
CFG = {a: bolna.agent_config(a, "https://x", "s") for a in bolna.ROLES}

def test_every_tool_has_code_and_a_dashboard_line(): assert all(hasattr(Engine, "t_" + n) and n in DID for n in tools.TOOLS)
def test_every_role_has_an_agent(): assert {r for t in tools.TOOLS.values() for r in t[0]} == set(bolna.AGENT_FOR)
def test_instructions_only_mention_tools_the_agent_has():
    for a, c in CFG.items():
        has = {t["name"] for t in c["agent_config"]["tasks"][0]["tools_config"]["api_tools"]["tools"]}; text = c["agent_prompts"]["task_1"]["system_prompt"]
        assert {n for n in tools.TOOLS if re.search(rf"\b{n}\b", text)} <= has, a
def test_no_default_filler_line():  # real call 1: Bolna said "Just give me a moment, I'll be back with you"
    for c in CFG.values():
        for t in c["agent_config"]["tasks"][0]["tools_config"]["api_tools"]["tools"]: assert t["pre_call_message"]["en"] and t["pre_call_message"]["hi"]
def test_briefing_fills_every_placeholder():
    from helpers import silent, to_donor
    e = silent(); to_donor(e); given = [set(json.loads(k["brief"])) for k in e.q("SELECT brief FROM calls WHERE brief IS NOT NULL")]
    need = set(re.findall(r"\{(\w+)\}", "".join(c["agent_prompts"]["task_1"]["system_prompt"] + c["agent_config"]["agent_welcome_message"] for c in CFG.values())))
    assert all(need <= g for g in given)
def test_safety_rules_present():
    for c in CFG.values(): assert all(x in c["agent_prompts"]["task_1"]["system_prompt"] for x in ("you are an AI", "Never ask for or accept money", "Never give medical advice"))
def test_donor_health_questions_are_not_ambiguous():  # real call 4: "Are you feeling well, with no fever?" "No."
    t = CFG["donor"]["agent_prompts"]["task_1"]["system_prompt"]; assert '"no" can only mean no problem' in t and "feeling well, painkillers" not in t
def test_one_listener_hears_every_language_without_switching():  # real calls: 2 to 3 s lost at each switch, and Hindi written down as Korean
    for c in CFG.values():
        t = c["agent_config"]["tasks"][0]["tools_config"]
        assert "multilingual_config" not in t and {"en", "hi", "kn", "ta", "te"} <= set(t["transcriber"]["language_hints"]) and len(t["transcriber"]["keywords"].split(",")) <= 50
def test_health_questions_do_not_contain_a_hidden_no():  # real call: "painkiller नहीं लिया है?" "नहीं"
    assert 'Never build "not" into the question' in CFG["donor"]["agent_prompts"]["task_1"]["system_prompt"]
def test_prompt_asks_for_replies_not_a_script():
    for c in CFG.values():
        t = c["agent_prompts"]["task_1"]["system_prompt"]; assert "answer it before anything else" in t and "Never say the same sentence twice" in t and "write no words in that same turn" not in t
def test_hindi_does_not_assume_gender():  # real call: "कर सकती हैं" to a donor whose gender nobody had stated
    for c in CFG.values(): assert "Never assume if someone is a man or a woman" in c["agent_prompts"]["task_1"]["system_prompt"]
def test_simulated_transcripts_never_show_internal_instructions():  # they are read on screen in the demo
    from helpers import make, case, run
    for who in (("ok",), ("tattoo", "ok"), ("dropout", "ok"), ("declines",)):
        e = make(donors=who, centres=("none", "slots")); case(e, auto_centre=True); run(e, 25)
        text = "\n".join(k["transcript"] or "" for k in e.q("SELECT transcript FROM calls")); assert text
        assert not any(n in text for n in tools.TOOLS) and "Read this back" not in text and "Say " not in text, text
def test_scripted_donors_wait_while_a_real_person_is_on_the_phone():  # live test: a scripted donor took the place mid-call
    from helpers import silent, to_donor, run
    e = silent(donors=("ok", "ok", "ok")); real = e.q("SELECT id FROM people WHERE kind='donor' ORDER BY id")[1]["id"]
    e.x("UPDATE people SET line='phone', phone='+919999999999' WHERE id=?", real)
    to_donor(e); run(e, 5, 1)
    assert [k["person_id"] for k in e.q("SELECT person_id FROM calls WHERE role='donor'")] == [real]
    e.end_call(e.one("SELECT id FROM calls WHERE role='donor'")["id"], "no-answer"); e.x("UPDATE people SET dnc=1 WHERE id=?", real); run(e, 5, 1)
    assert {k["line"] for k in e.q("SELECT line FROM calls WHERE role='donor' AND person_id!=?", real)} == {"sim"}
def test_backup_donor_answers_health_questions_again_before_booking():  # live test: "has anything changed?" got no answer, and it booked anyway
    from helpers import silent, to_donor, ref, screen
    e = silent(donors=("ok",)); to_donor(e); r = ref(e, "donor"); assert screen(e, r)["eligible"]
    old = e.one("SELECT * FROM calls WHERE ref=?", r); e.x("UPDATE calls SET status='completed', outcome='willing, kept as backup' WHERE id=?", old["id"])
    c = e.one("SELECT * FROM cases"); e.queue_call(c, "donor", "ask to donate", 1, e.person(old["person_id"])); new = ref(e, "donor"); assert new != r
    e.x("UPDATE calls SET status='active' WHERE ref=?", new)
    use = lambda n, **a: e.tool(n, {"call_ref": new, **a}); slot = e.free_slots(c["id"])[0]["id"]
    assert not use("get_free_slots")["ok"] and not use("book_slot", slot_id=slot)["ok"] and not e.one("SELECT 1 FROM bookings")
    unknown = dict.fromkeys(("blood_group", "age", "weight_kg", "days_since_whole_blood", "days_since_platelets"), "unknown")
    half = screen(e, new, **unknown, unwell_now="unknown"); assert half["still_needed"] == ["any fever, cold or cough today"]
    assert not use("book_slot", slot_id=slot)["ok"]
    assert screen(e, new, **unknown)["eligible"] and use("book_slot", slot_id=slot)["ok"]

def test_donors_are_offered_times_that_can_meet_the_deadline_first():  # live test: 11 AM was booked for an 8 PM deadline, with 12 hours of testing to come
    from helpers import silent, to_donor
    e = silent(donors=("ok",)); to_donor(e); c = e.one("SELECT * FROM cases"); e.x("DELETE FROM slots"); H = 3600
    for h in (3, 20, 22): e.x("INSERT INTO slots(case_id,centre_id,start) VALUES(?,(SELECT id FROM people WHERE kind='centre'),?)", c["id"], e.now() + h * H)
    assert len(e.free_slots(c["id"])) == 1
    e.x("DELETE FROM slots WHERE start<?", e.now() + 4 * H); late = e.free_slots(c["id"]); assert len(late) == 2  # better late than nothing, but say so
    e.warn_late(c, late[0]["start"]); assert "may not be tested" in e.one("SELECT attention a FROM cases")["a"]
def test_family_can_be_called_again_after_the_ready_call_failed():  # live test: both tries were refused before dialling, with no way to retry
    from helpers import booked, run
    e, b = booked(); e.centre_report(b["id"], "unit_ready", "centre staff", b["code"])
    def refuse(e, k, brief): raise RuntimeError("limit is used up")
    e.dialer = refuse; run(e, 6); ready = lambda s: len(e.q("SELECT 1 FROM calls WHERE purpose LIKE 'ready:%' AND status=?", s))
    assert ready("failed") == 2 and "Could not reach the family" in e.one("SELECT attention a FROM cases")["a"]
    e.dialer = lambda e, k, brief: e.set("calls", k["id"], status="active"); run(e, 3); assert ready("active") == 0
    e.handled(1); run(e, 3); assert ready("active") == 1
