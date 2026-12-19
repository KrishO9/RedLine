"""Bengaluru hospital directory from OpenStreetMap, saved locally so a lookup during a call is instant. (c) OpenStreetMap contributors, ODbL."""
import difflib, json, math, os, re, ssl, sys, urllib.parse, urllib.request
import certifi
PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "hospitals.json")
SEED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "seed", "hospitals.json")  # copy shipped with the project
BOX = "12.75,77.35,13.25,77.90"
QUERY = f"""[out:json][timeout:90];(nwr["amenity"="hospital"]["name"]({BOX});nwr["healthcare"="hospital"]["name"]({BOX}););out center tags;
node["place"~"^(suburb|neighbourhood|quarter|town|village|locality)$"]["name"]({BOX});out tags center;"""
COMMON = {"hospital", "hospitals", "the", "and", "centre", "center", "clinic", "medical", "super", "speciality", "specialty", "multispeciality", "multi", "nursing", "home", "in", "at", "near", "pvt", "ltd", "of", "a", "layout", "road"}

NOT_HOSPITAL = re.compile(r"\b(shop|pharmacy|dental|diagnostics?|lab|laboratory|pharma|veterinary|pet|skin|hair|ayurved\w*|homeo\w*)\b", re.I)

def download():
    ctx = ssl.create_default_context(cafile=certifi.where())
    for host in ("https://overpass-api.de/api/interpreter", "https://maps.mail.ru/osm/tools/overpass/api/interpreter"):
        try:
            req = urllib.request.Request(host, data=urllib.parse.urlencode({"data": QUERY}).encode(), headers={"User-Agent": "hospital-directory/1.0"})
            with urllib.request.urlopen(req, timeout=120, context=ctx) as r: els = json.load(r)["elements"]
            break
        except Exception as e: err = e; print(host, e, file=sys.stderr)
    else: raise err
    hs, places, seen = [], [], set()
    for e in els:
        t, pos = e["tags"], e.get("center", e); name = (t.get("name:en") or t["name"]).strip()
        if "place" in t: places.append({"name": name, "lat": pos["lat"], "lon": pos["lon"]}); continue
        k = (re.sub(r"\W", "", name.lower()), round(pos["lat"], 2), round(pos["lon"], 2))
        if k not in seen: seen.add(k); hs.append({"name": name, "suburb": t.get("addr:suburb"), "phone": t.get("phone") or t.get("contact:phone"), "lat": pos["lat"], "lon": pos["lon"]})
    if len(hs) < 100: raise ValueError(f"only {len(hs)} hospitals returned")
    hs.sort(key=lambda h: (h["name"], h["lat"]))
    for i, h in enumerate(hs): h["id"] = i + 1; h["area"] = h["suburb"] or min(places, key=lambda p: km(p, h))["name"]
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    with open(PATH, "w") as f: json.dump({"hospitals": hs, "places": places}, f, ensure_ascii=False)
    return len(hs), len(places)

def km(a, b):
    x = math.radians(b["lon"] - a["lon"]) * math.cos(math.radians((a["lat"] + b["lat"]) / 2)); y = math.radians(b["lat"] - a["lat"])
    return 6371 * math.hypot(x, y)

words = lambda s: [w for w in re.findall(r"[a-z0-9]+", (s or "").lower())]
close = lambda a, b: 1.0 if a == b else difflib.SequenceMatcher(None, a, b).ratio()

class Directory:
    def __init__(self, data=None):
        if data is None:
            with open(PATH if os.path.exists(PATH) else SEED) as f: data = json.load(f)
        self.hospitals, self.places = data["hospitals"], data["places"]; self.known = {}
    def get(self, id): return next((h for h in self.hospitals if h["id"] == id), None)
    def area(self, text):
        t = " ".join(words(text))
        if not t: return None
        if t not in self.known: self.known[t] = self._area(t)
        return self.known[t]
    def _area(self, t):
        best = max(self.places, key=lambda p: close(t, " ".join(words(p["name"]))), default=None)
        return best if best and close(t, " ".join(words(best["name"]))) >= 0.8 else None
    def search(self, name, area, limit=3):
        """Best matches for a spoken name near a spoken area. With no usable name, the nearest hospitals in that area."""
        spot = self.area(area); skip = COMMON | set(words(area)); want = [w for w in words(name) if w not in skip]
        out = []
        for h in self.hospitals:
            if NOT_HOSPITAL.search(h["name"]): continue
            have = [w for w in words(h["name"]) if w not in COMMON]
            far = km(spot, h) if spot else None
            if want:
                s = sum(max((close(w, x) for x in have), default=0) for w in want) / len(want)
                if (far is not None and far > 12) or s < (0.68 if far is not None and far <= 6 else 0.78): continue  # phone audio garbles names; a known area makes a loose match safe
                s -= (far or 0) * 0.02
            else:
                if far is None or far > 4: continue
                s = -far
            out.append((s, {"hospital_id": h["id"], "name": h["name"], "area": h["area"], "exact": bool(want) and all(w in have for w in want), **({"km_from_area": round(far, 1)} if spot else {})}))
        best = []
        for _, h in sorted(out, key=lambda x: -x[0]):  # the map often holds one hospital twice
            me = self.get(h["hospital_id"])
            if not any(km(me, self.get(b["hospital_id"])) < 0.5 and close(" ".join(words(b["name"])), " ".join(words(h["name"]))) > 0.6 for b in best): best.append(h)
            if len(best) == limit: break
        return best

if __name__ == "__main__": print("hospitals, places:", download())
