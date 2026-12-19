"""Who can reach what, and what the dashboard and centre page accept."""
import pytest, sys
sys.argv = ["x"]
import server
from fastapi.testclient import TestClient
local = TestClient(server.app, base_url="http://localhost:8787"); public = TestClient(server.app, base_url="https://x.ngrok.app"); K = server.SEC["centre"]

def test_public_side_only_sees_tools_and_centre_page():
    assert [public.get(p).status_code for p in ("/", "/api/state", f"/centre/{K}", "/centre/wrong", f"/api/centre/{K}")] == [404, 404, 200, 404, 200]
    assert public.post("/api/cases", json={"name": "x"}).status_code == 404
    assert local.get("/api/state", headers={"x-forwarded-for": "1.1.1.1"}).status_code == 404
def test_tools_need_the_secret():
    assert public.post("/hook/decline", json={}).status_code == 403
    assert public.post("/hook/decline", json={}, headers={"X-Ek-Secret": server.SEC["tools"]}).json()["ok"] is False
def test_other_websites_cannot_press_buttons(): assert local.post("/api/cases", json={"name": "x"}, headers={"origin": "https://evil.test"}).status_code == 403
def test_real_calls_need_the_switch(): assert local.post("/api/cases", json={"name": "x", "phone": "+919999999999", "mode": "phone"}).status_code == 400
def test_call_limit_stops_extra_dials(monkeypatch):
    made = []; monkeypatch.setattr(server.bolna, "dial", lambda *a: made.append(1)); monkeypatch.setattr(server.ARGS, "allow_calls", True); monkeypatch.setattr(server.ARGS, "call_limit", 1); monkeypatch.setattr(server, "PLACED", 0)
    server.dial(None, {"line": "phone"}, {})
    with pytest.raises(RuntimeError, match="limit"): server.dial(None, {"line": "phone"}, {})
    assert made == [1]
def test_same_family_phone_cannot_open_two_cases(monkeypatch):
    monkeypatch.setattr(server.ARGS, "allow_calls", True); b = {"name": "x", "phone": "+919999999999", "mode": "phone"}
    assert [local.post("/api/cases", json=b).status_code for _ in range(2)] == [200, 409]
def test_real_phone_needs_agreement(): assert local.post("/api/people/1", json={"name": "A", "line": "phone", "phone": "+919999999999"}).status_code == 400
def test_pages_load_and_state_is_complete():
    assert "<title>RedLine" in local.get("/").text and local.post("/api/cases", json={"name": "Sim"}).status_code == 200
    s = local.get("/api/state").json(); assert {"stock", "centres", "donors", "slots", "bookings", "jobs", "calls", "events"} <= set(s)
def test_family_that_opted_out_cannot_be_called_by_a_new_case(monkeypatch):
    monkeypatch.setattr(server.ARGS, "allow_calls", True); server.E.x("INSERT INTO cases(contact_phone,state,contact_dnc) VALUES('+918888888888','closed',1)")
    assert local.post("/api/cases", json={"name": "x", "phone": "+918888888888", "mode": "phone"}).status_code == 409

H = {"authorization": "Bearer " + server.SEC["tools"]}
def test_caller_lookup_needs_the_key_and_the_switch(monkeypatch):
    u = "/inbound/brief?contact_number=%2B917777777777&execution_id=z1"; assert public.get(u).status_code == 403 and public.get(u, headers=H).status_code == 503
    monkeypatch.setattr(server.ARGS, "allow_calls", True); r = public.get(u, headers=H).json(); assert r["call_ref"] and r["person_name"] == "Family"
def test_adding_people_is_checked():
    d = {"kind": "donor", "name": "N", "area": "Bellandur", "blood_group": "O+", "sex": "F", "age": 30, "weight": 60}; add = lambda **k: local.post("/api/people", json={**d, **k}).status_code
    assert [add(), add(age=12), add(blood_group="Z"), add(area="Qqqqzz"), add(phone="+917777777771"), add(phone="+917777777771", consent=True), add(phone="+917777777771", consent=True)] == [200, 400, 400, 400, 400, 200, 409]
    server.E.x("UPDATE people SET dnc=1 WHERE phone='+917777777771'"); assert add(kind="centre", phone="+917777777771", consent=True) == 409 and public.post("/api/people", json=d).status_code == 404
def test_centre_page_never_shows_the_pin():
    E = server.E; c = E.new_case("A", "sim-0"); E.x("INSERT INTO slots(id,case_id,centre_id,start) VALUES(900,?,1,9999999999)", c); E.x("INSERT INTO bookings(id,case_id,donor_id,slot_id,code,state) VALUES(900,?,3,900,'4321','accepted')", c)
    u = f"/api/centre/{K}"; assert "4321" not in public.get(u).text; go = lambda **k: public.post(u + "/donor", json={"booking_id": 900, "status": "donated", **k}).status_code; assert [go(), go(pin="1111"), go(pin="4321")] == [400, 400, 200]
