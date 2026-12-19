"""Phone pre-check from the NBTC 2017 donor guidelines (see RESEARCH.md). The blood centre makes the final decision."""
DAY, MONTH = 86400, 30.44 * 86400
INFECTION_MONTHS = {"dengue": 6, "malaria": 3, "typhoid": 12}

def check(a, component, sex, now):
    """a: the check_eligibility arguments. Returns (ok, reasons, earliest_date or None if never/unknown)."""
    reasons, until = [], now
    sdp = component == "SDP"
    def wait(text, seconds_left):
        nonlocal until
        if seconds_left > 0:
            reasons.append(text); until = max(until, now + seconds_left)
    hard = []
    low, high = 18, 60 if sdp else 65
    if not low <= a["age"] <= high: hard.append(f"age must be {low} to {high}")
    min_kg = 50 if sdp else 45
    if a["weight_kg"] < min_kg: hard.append(f"weight must be at least {min_kg} kg")
    gap = 28 if sdp else (90 if sex == "M" else 120)
    wait(f"needs {gap} days after whole blood donation", (gap - a["days_since_whole_blood"]) * DAY)
    gap = 2 if sdp else 28
    wait(f"needs {gap} days after platelet donation", (gap - a["days_since_platelets"]) * DAY)
    if a["unwell_now"]: wait("must be fully well first", 3 * DAY)
    wait("painkiller in the last 3 days affects platelets", (3 - a["days_since_painkiller"]) * DAY)
    wait("needs 14 days after antibiotics", (14 - a["days_since_antibiotic"]) * DAY)
    wait("needs 12 months after a tattoo or piercing", (12 - a["months_since_tattoo_or_piercing"]) * MONTH)
    months = 12 if a["major_surgery"] else 6
    wait(f"needs {months} months after that surgery or tooth removal", (months - a["months_since_surgery_or_tooth_removal"]) * MONTH)
    m = INFECTION_MONTHS.get(a["recent_infection"].lower())
    if m: wait(f"needs {m} months after {a['recent_infection'].lower()}", (m - a["months_since_infection"]) * MONTH)
    return not (hard or reasons), hard + reasons, (None if hard else until if reasons else now)
