"""Event-injection test. Usage: spike.py create | call +91XXXXXXXXXX"""
import json, os, ssl, sys, time, urllib.request, urllib.error
HERE = os.path.dirname(os.path.abspath(__file__))
CTX = ssl.create_default_context(cafile="/etc/ssl/cert.pem")  # python.org builds ship no CA bundle
STATE = os.path.join(HERE, "state.json")
ENV = dict(l.strip().split("=", 1) for l in open(os.path.join(HERE, "../.env")) if "=" in l)
KEY = ENV["BOLNA_API_KEY"].strip("\"' ")
DONE = {"completed", "no-answer", "busy", "failed", "canceled", "stopped", "error", "balance-low"}

def api(method, path, body=None):
    req = urllib.request.Request("https://api.bolna.ai" + path, method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json", "User-Agent": "spike/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=30, context=CTX) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:1500]

PERSONA = """तुम "भैया" हो, caller के बड़े भाई। वह रात को cab में घर आ रही है और तुम phone पर casually बात कर रहे हो।
नियम: हमेशा natural Hinglish में, एक बार में सिर्फ एक छोटा वाक्य। पुरुष क्रिया रूप इस्तेमाल करो। खाना, घर, Bruno (dog) की normal बातें करो।
Driver सुन सकता है: danger, safety, police, alert या secret code का ज़िक्र कभी मत करो।
यह मत कहो कि कोई आ रहा है, जब तक node का instruction साफ न कहे।"""

def relay(node, other):
    return {"id": node,
        "prompt": "अभी एक नई खबर मिली है: {{update}}. इसे casual family बात की तरह एक छोटे वाक्य में तुरंत बताओ, फिर normal बातें जारी रखो। खबर बार-बार मत दोहराओ।",
        "edges": [{"to_node_id": other, "condition_type": "event", "event_name": "family_update"}]}

def config():
    chat = {"id": "chat", "prompt": "Normal बातचीत करो: कहाँ पहुँची, खाना खाया या नहीं।",
            "edges": [{"to_node_id": "relay_a", "condition_type": "event", "event_name": "family_update"}]}
    llm = {"provider": "openai", "model": "gpt-5.4-mini", "max_tokens": 150, "temperature": 1,
           "routing_model": "gpt-5.4-mini", "agent_information": PERSONA, "current_node_id": "chat",
           "nodes": [chat, relay("relay_a", "relay_b"), relay("relay_b", "relay_a")]}
    return {"agent_config": {"agent_name": "Spike - Bhaiya event test", "agent_type": "other",
        "agent_welcome_message": "हाँ हैलो, कहाँ पहुँची तू?",
        "tasks": [{"task_type": "conversation",
            "toolchain": {"execution": "parallel", "pipelines": [["transcriber", "llm", "synthesizer"]]},
            "task_config": {"call_terminate": 120, "hangup_after_silence": 40},
            "tools_config": {
                "input": {"provider": "plivo", "format": "wav"}, "output": {"provider": "plivo", "format": "wav"},
                "llm_agent": {"agent_type": "graph_agent", "agent_flow_type": "streaming", "llm_config": llm},
                "transcriber": {"provider": "sarvam", "model": "saaras:v4", "language": "hi", "stream": True, "endpointing": 500, "keywords": "Bruno, Papa, Silk Board"},
                "synthesizer": {"provider": "sarvam", "stream": True, "buffer_size": 150,
                    "provider_config": {"voice": "Sumit", "voice_id": "sumit", "model": "bulbul:v3", "language": "hi"}}}}]},
        "agent_prompts": {"task_1": {"system_prompt": PERSONA}}}

def create():
    if os.path.exists(STATE): sys.exit("Agent already created: " + open(STATE).read())
    s, r = api("POST", "/v2/agent", config()); print(s, r)
    if s not in (200, 201): sys.exit(1)
    json.dump({"agent_id": r["agent_id"]}, open(STATE, "w"))

def fire(run_id, text):
    t = time.strftime("%H:%M:%S")
    print(t, "EVENT", text, api("POST", f"/v1/call/{run_id}/events", {"event": "family_update", "properties": {"update": text}}), flush=True)

def call(number):
    agent = json.load(open(STATE))["agent_id"]
    s, r = api("POST", "/call", {"agent_id": agent, "recipient_phone_number": number}); print(s, r, flush=True)
    if s not in (200, 201) or "execution_id" not in r: sys.exit(1)
    run, live, sent, last, ex = r["execution_id"], None, 0, None, {}
    updates = [(20, "पापा gate पर पहुँच गए हैं"), (40, "मम्मी ने राजमा चावल बनाया है")]
    deadline = time.time() + 300
    while time.time() < deadline:
        s, got = api("GET", f"/executions/{run}")
        if s == 200:
            ex = got
            if ex.get("status") != last: last = ex.get("status"); print(time.strftime("%H:%M:%S"), last, flush=True)
            if last == "in-progress" and live is None: live = time.time()
            if last in DONE: break
        if live and sent < 2 and time.time() - live > updates[sent][0]: fire(run, updates[sent][1]); sent += 1
        time.sleep(1)
    print("TRANSCRIPT\n", ex.get("transcript")); print("cost", ex.get("total_cost"), "error", ex.get("error_message"))

if __name__ == "__main__":
    {"create": create, "call": lambda: call(sys.argv[2])}[sys.argv[1]]()
