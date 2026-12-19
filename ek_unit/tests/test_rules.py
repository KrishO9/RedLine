"""Official donor rules, stock parsing and input cleaning."""
from helpers import *

def test_stock_parsing():
    t = "Available, AB+Ve:3, O-Ve:2, B+Ve:25, A +ve"
    assert [stock.units_for(t, g) for g in ("AB+", "B+", "O-", "O+", "A+")] == [3, 25, 2, 0, None]
@pytest.mark.parametrize("change,ok", [({}, True), ({"age": 61}, False), ({"weight_kg": 49}, False), ({"days_since_whole_blood": 27}, False), ({"days_since_whole_blood": 28}, True),
    ({"days_since_platelets": 1}, False), ({"months_since_tattoo_or_piercing": 11}, False), ({"months_since_surgery_or_tooth_removal": 7}, True), ({"recent_infection": "dengue", "months_since_infection": 4}, False)])
def test_eligibility(change, ok): assert eligibility.check({**simulate.FIT, **change}, "SDP", "M", time.time())[0] is ok
def test_inputs(): assert norm_group("o positive") == "O+" and norm_group("O") is None and parse_time("soon") is None


def test_shipped_hospital_list_works_without_a_download(monkeypatch):
    import hospitals; monkeypatch.setattr(hospitals, "PATH", "/nowhere"); assert "Sakra World" in hospitals.Directory().search("Sakra", "Bellandur")[0]["name"]
