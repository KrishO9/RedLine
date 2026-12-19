from call_report import score
def test_score_finds_stray_sounds_repeats_and_slow_replies():
    L = lambda s, c, d: {"created_at": f"2026-12-19 10:00:{s:06.3f}000"[:26], "component": c, "type": "response", "data": d}
    r = score([L(1, "synthesizer", "What is the blood group please?"), L(3, "transcriber", "O."), L(5, "synthesizer", "What is the blood group please?"),
               L(7, "transcriber", "yes"), L(8, "synthesizer", "Got it."), L(9, "llm_language_switch", "switched hi → en (transcriber en)")])
    assert r["stray"] == ["O."] and len(r["repeats"]) == 1 and r["fillers"] == 1 and r["wait_worst"] == 2 and r["flips"] == ["switched hi → en"]
