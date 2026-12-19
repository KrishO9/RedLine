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
def test_speech_detection_settings_are_ones_the_engine_uses():  # we once tuned Sarvam settings that did nothing
    for c in CFG.values():
        t = c["agent_config"]["tasks"][0]["tools_config"]["transcriber"]; b = t["bolna_config"]
        assert (t["provider"], t["model"]) == ("bolna", "syl") and 0.3 <= b["vad_threshold"] <= 0.7 and 200 <= b["silence_duration_ms"] <= 700
def test_prompt_asks_for_replies_not_a_script():
    for c in CFG.values():
        t = c["agent_prompts"]["task_1"]["system_prompt"]; assert "answer it before anything else" in t and "Never say the same sentence twice" in t and "write no words in that same turn" not in t
def test_hindi_does_not_assume_gender():  # real call: "कर सकती हैं" to a donor whose gender nobody had stated
    for c in CFG.values(): assert "Never assume if someone is a man or a woman" in c["agent_prompts"]["task_1"]["system_prompt"]
