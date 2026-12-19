"""Shared pieces for the tests: a fake clock, scripted people, and shortcuts."""
import time, pytest
import eligibility, hospitals, simulate, stock
from engine import Engine, norm_group, parse_time

W = "we have none, come at 11"  # what scripted staff say

class Clock:
    t = time.time()
    def __call__(s): return s.t
DIR = hospitals.Directory({"hospitals": [{"id": 1, "name": "Sakra World Hospital", "area": "Devarabisanahalli", "lat": 12.932, "lon": 77.685}, {"id": 3, "name": "Sankara Eye Hospital", "area": "Kundalahalli", "lat": 12.960, "lon": 77.711}, {"id": 2, "name": "Victoria Hospital", "area": "KR Market", "lat": 12.963, "lon": 77.574}], "places": [{"name": "Bellandur", "lat": 12.930, "lon": 77.678}, {"name": "KR Market", "lat": 12.963, "lon": 77.577}]})
ROWS = [{"centre": "Real X", "address": "", "phone": "", "listing": "Available, O+Ve:4, AB+Ve:2", "component": "SDP", "updated": time.time()}]

def make(donors=("ok",), centres=("slots",), **kw):
    e = Engine(":memory:", "demo", clock=Clock(), dialer=lambda e, k, b: simulate.dial(e, k, b, 0), stock_search=kw.pop("search", lambda c, n: (ROWS, n, "live")), directory=DIR, **kw)
    for i, s in enumerate(centres): e.x("INSERT INTO people(kind,name,phone,script,area,rank) VALUES('centre',?,?,?,'X',?)", f"C{i}", f"c{i}", s, i)
    for i, s in enumerate(donors): e.x("INSERT INTO people(kind,name,phone,script,area,km,blood_group,sex,age,weight) VALUES('donor',?,?,?,'Y',?,'O+','M',30,70)", f"D{i}", f"d{i}", s, i)
    return e
def run(e, n=15, step=10):
    for _ in range(n): e.tick(); e.now.t += step
def case(e, **kw): return e.one("SELECT * FROM cases WHERE id=?", e.new_case("Asha", "sim-0", **kw))
def get(e): return e.one("SELECT * FROM cases")
def donors(e): return [d["state"] for d in e.q("SELECT state FROM case_donors ORDER BY donor_id")]

def booked():
    e = make(); case(e); run(e, 4); return e, e.one("SELECT * FROM bookings")
def screen(e, call_ref, **over): return simulate.screen(lambda n, **a: e.tool(n, {"call_ref": call_ref, **a}), **over)
def silent(**kw):
    e = make(**kw); e.dialer = lambda e, k, b: e.set("calls", k["id"], status="active"); return e
def ref(e, role): return e.one("SELECT * FROM calls WHERE role=? ORDER BY id DESC", role)["ref"]
REQ = dict(blood_group="O+", component="SDP", units=1, contact_name="A", has_doctor_request="yes")
def soon(e, h=30): return simulate.iso(e.now() + h * 3600)
def to_donor(e):
    case(e); run(e, 1); e.tool("save_request", {"call_ref": ref(e, "intake"), **REQ, "needed_by": soon(e)}); e.tool("choose_hospital", {"call_ref": ref(e, "intake"), "hospital_id": 1}); e.tool("confirm_request", {"call_ref": ref(e, "intake"), "blood_group_word": "orange"}); e.end_call(1, "completed"); run(e, 3)
    r = ref(e, "centre"); e.tool("record_stock", {"they_said": W, "call_ref": r, "units_available": 0}); e.tool("offer_slots", {"they_said": W, "call_ref": r, "times": soon(e, 3)}); e.end_call(2, "completed"); run(e, 2)
