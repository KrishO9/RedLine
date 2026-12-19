"""Live platelet stock from the public e-RaktKosh search, with a saved copy as fallback."""
import html, json, os, re, ssl, time, urllib.request
import certifi
from datetime import datetime
from zoneinfo import ZoneInfo

BASE = "https://eraktkosh.mohfw.gov.in/BLDAHIMS/bloodbank"
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
CODES = {"SDP": [("14", "Single donor platelets")],
         "RDP": [("23", "Random donor platelets"), ("20", "Platelet concentrate")]}
IST = ZoneInfo("Asia/Kolkata")

def _get(url, cookie=""):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Cookie": cookie,
                                               "Referer": BASE + "/stockAvailability.cnt"})
    ctx = ssl.create_default_context(cafile=certifi.where())
    with urllib.request.urlopen(req, timeout=25, context=ctx) as r:
        cookies = "; ".join(c.split(";")[0] for c in r.headers.get_all("Set-Cookie") or [])
        return r.read().decode("utf8", "replace"), cookies

def units_for(text, group):
    """Units listed for a group; 0 if not listed; None if listed without a count."""
    m = re.search(rf"(?<![A-Z]){group[:-1]}\s*\{group[-1]}\s*Ve(?:\s*:\s*(\d+))?", text, re.I)
    return 0 if not m else (int(m[1]) if m[1] else None)

def parse(rows, label, now):
    out = []
    for r in rows:
        if not re.search("bangalore|bengaluru", r[1], re.I):
            continue
        parts = [html.unescape(re.sub("<[^>]+>", "", p)).strip() for p in re.split(r"<br\s*/?>", r[1])]
        live = "live_stock" in r[4]
        try:
            updated = now if live else datetime.strptime(r[4][:19], "%Y-%m-%d %H:%M:%S").replace(tzinfo=IST).timestamp()
        except ValueError:
            updated = None
        phone = re.search(r"Phone:\s*([\d, +-]*)", parts[2]) if len(parts) > 2 else None
        out.append({"centre": parts[0] if parts[0].strip(" -") else "Name not given in the listing", "address": parts[1] if len(parts) > 1 else "", "phone": phone[1].strip(" ,") if phone else "",
                    "listing": re.sub("<[^>]+>", "", r[3]) if "text-success" in r[3] else "", "component": label, "updated": updated})
    return out

def search(component, now=None):
    """Returns (rows, fetched_at, source) where source is 'live' or 'saved'."""
    now = now or time.time()
    path = os.path.join(DATA, f"stock_{component}.json")
    try:
        _, cookie = _get(BASE + "/stockAvailability.cnt")
        rows = []
        for code, label in CODES[component]:
            body, _ = _get(f"{BASE}/nearbyBB.cnt?hmode=GETNEARBYSTOCKDETAILS&stateCode=29&districtCode=-1"
                           f"&bloodGroup=all&bloodComponent={code}&lang=0", cookie)
            rows += parse(json.loads(body, strict=False)["data"], label, now)
        if not rows:
            raise ValueError("no Bengaluru rows")
        os.makedirs(DATA, exist_ok=True)
        with open(path, "w") as f:
            json.dump({"fetched": now, "rows": rows}, f)
        return rows, now, "live"
    except Exception:
        if not os.path.exists(path):
            raise
        with open(path) as f:
            saved = json.load(f)
        return saved["rows"], saved["fetched"], "saved"

def rank(rows, group, now, fresh_hours=48):
    """Centres listing this group, updated recently, most units first."""
    hits = []
    for r in rows:
        n = units_for(r["listing"], group)
        if n == 0 or not r["updated"] or now - r["updated"] > fresh_hours * 3600:
            continue
        hits.append({**r, "units": n})
    return sorted(hits, key=lambda r: (-(r["units"] or 0), -r["updated"]))
