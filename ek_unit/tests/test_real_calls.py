"""Replays what the voice agent actually did on real calls. Save new ones with: .venv/bin/python save_call.py CALL_ID name"""
import glob, json, os, pytest
from helpers import *
FILES = sorted(glob.glob(os.path.join(os.path.dirname(__file__), "real_calls", "*.json")))

@pytest.mark.parametrize("path", FILES, ids=[os.path.basename(f)[:-5] for f in FILES])
def test_replay(path):
    d = json.load(open(path)); e = silent(); e.now.t = d["at"]; case(e); e.tick(); r = ref(e, "intake")
    for t in d["tools"]: last = e.tool(t["tool"], {"call_ref": r, **t["sent"]}); assert "say" in last
    assert {k: get(e)[k] for k in d["expect"]} == d["expect"], d["why"]
