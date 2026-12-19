"""Single definition of every tool the voice agents can use. The server and the Bolna agents both read this."""
S, I, B = "string", "integer", "boolean"
U = " Use 'unknown' if not said yet."

# name: (roles, description, spoken while waiting, {param: (type, description)})
TOOLS = {
 "save_request": (["intake"], "Save what the caller has told you about the need. Call it each time you learn or correct something, always sending everything known so far.", "", {
    "blood_group": (S, "Patient's blood group such as O+ or AB-." + U),
    "component": (S, "SDP for single donor platelets, RDP for random donor platelets, or unknown if the caller only says 'platelets' or 'blood'."),
    "units": (I, "Units needed. Use 0 if not said yet."),
    "needed_by": (S, "Deadline as YYYY-MM-DD HH:MM in 24-hour Indian time." + U),
    "contact_name": (S, "First name of the caller, in English letters even if they speak Hindi. Never the patient's name." + U),
    "has_doctor_request": (S, "yes if the doctor has signed a blood request form, no if not." + U)}),
 "find_hospital": (["intake"], "Look up the hospital in the Bengaluru directory as soon as the caller says a hospital name or area.", "Let me find that hospital.", {
    "name": (S, "Hospital name as heard, or 'unknown' if they only gave an area."),
    "area": (S, "Area or locality, such as Bellandur, or 'unknown'.")}),
 "choose_hospital": (["intake"], "Save the hospital after the caller agrees it is the right one.", "", {
    "hospital_id": (I, "The hospital_id returned by find_hospital.")}),
 "save_unlisted_hospital": (["intake"], "Use only if find_hospital did not find it and the caller has repeated the full name. A person will then check it.", "", {
    "name": (S, "Full hospital name."), "area": (S, "Area or locality.")}),
 "confirm_request": (["intake"], "Call only after you have read every detail back and the caller has said they are all correct.", "One moment, I am saving that.", {
    "blood_group_word": (S, "The word the caller chose when you checked the letter: apple for A, orange for O, ball for B, apple and ball for AB. If you asked 'O as in orange?' and they agreed, that counts: send orange and do not ask again. Never fill it in without asking.")}),
 "record_stock": (["centre"], "Record whether the centre has the exact platelets needed. Only after you asked and they answered that question.", "", {
    "units_available": (I, "Units of this exact group and component available now. 0 only if they said they have none."),
    "they_said": (S, "The exact words the centre staff just said that tell you this, copied in their language. Never your own words or a guess.")}),
 "record_hold": (["centre"], "Record that the centre has clearly agreed to keep units aside.", "", {
    "units": (I, "Units they will hold."),
    "they_said": (S, "The exact words the centre staff just said that tell you this, copied in their language. Never your own words or a guess."),
    "collect_from": (S, "From when the family can collect it, as YYYY-MM-DD HH:MM in 24-hour Indian time, or now. Ask; never assume."),
    "hold_until": (S, "When the hold ends, as YYYY-MM-DD HH:MM in 24-hour Indian time.")}),
 "offer_slots": (["centre"], "Record the exact clock times at which the centre said it can take a platelet donor. If they only say a day, such as today, ask for the times first. Calling it again in the same call replaces the earlier times.", "", {
    "they_said": (S, "The exact words the centre staff just said with the times, copied in their language. Never your own words or a guess."),
    "times": (S, "Comma-separated start times, each as YYYY-MM-DD HH:MM in 24-hour Indian time. If they give a range such as between 11 and 5, write it as one range: 2026-01-31 11:00 to 2026-01-31 17:00. Never save only the two ends.")}),
 "update_donor_status": (["centre"], "Record what the centre says happened to a donor. Only use what centre staff tell you.", "", {
    "pin": (S, "The donor's four digit PIN, exactly as the centre staff read it out. Needed for donated. Use unknown if they have not said it. Never guess."),
    "status": (S, "One of: arrived, accepted, turned_away, no_show, donated, unit_ready, unit_failed, issued."),
    "they_said": (S, "The exact words the centre staff just said that tell you this, copied in their language. Never your own words or a guess.")}),
 "check_eligibility": (["donor"], "Save the donor's health answers and check them against the official rules. Call it once, after you have asked about everything here. It also returns the free times. Never decide eligibility yourself, and never fill in an answer they did not give: send 'unknown' for anything not asked yet.", "Let me check that.", {
    "they_said": (S, "The donor's own words from their answers, copied in their language. Never your own words or a guess."),
    "blood_group": (S, "The donor's own blood group as they told you, such as O+. 'not sure' if you asked and they do not know." + U),
    "age": (S, "Age in years, as a number." + U),
    "weight_kg": (S, "Weight in kilograms, as a number." + U),
    "days_since_whole_blood": (S, "Days since they last gave whole blood, as a number. 9999 if never." + U),
    "days_since_platelets": (S, "Days since they last gave platelets, as a number. 9999 if never." + U),
    "unwell_now": (S, "yes if they have fever, cold, cough or feel unwell, no if not." + U),
    "days_since_painkiller": (S, "Days since the last aspirin or painkiller, as a number. 9999 if none recently." + U),
    "days_since_antibiotic": (S, "Days since the last antibiotic, as a number. 9999 if none recently." + U),
    "months_since_tattoo_or_piercing": (S, "Months since a tattoo or piercing, as a number. 9999 if none in the last year." + U),
    "months_since_surgery_or_tooth_removal": (S, "Months since recovering from surgery or tooth removal, as a number. 9999 if none in the last year." + U),
    "major_surgery": (S, "yes only if that surgery was major, with a hospital stay. no otherwise."),
    "recent_infection": (S, "dengue, malaria, typhoid or none, in the last year." + U),
    "months_since_infection": (S, "Months since recovering from it, as a number. 9999 if none.")}),
 "get_free_slots": (["donor", "followup_donor"], "Get the donation times that are still free.", "Let me see the free times.", {}),
 "book_slot": (["donor"], "Book a time after the donor clearly picks it.", "I am booking that now.", {
    "slot_id": (I, "The slot_id returned by get_free_slots.")}),
 "decline": (["donor"], "The donor cannot or does not want to donate this time.", "", {
    "reason": (S, "Short reason, or 'not given'.")}),
 "cancel_request": (["intake", "followup_family"], "The family clearly says the platelets are no longer needed, and has confirmed they want the search stopped.", "", {
    "reason": (S, "Short reason, or 'not given'. Do not ask why.")}),
 "stop_for_now": (["intake", "centre", "donor", "followup_donor", "followup_family"], "The person wants to end this call now, for example they say stop, later or I am busy, without saying never to call again. Not when they say no or wait because you got something wrong: then ask what to correct.", "", {}),
 "do_not_call": (["intake", "centre", "donor", "followup_donor", "followup_family"], "Only when the person clearly says never to call them again, or that it is a wrong number. The word stop alone is not enough: use stop_for_now.", "", {
    "reason": (S, "asked or wrong_number.")}),
 "confirm_coming": (["followup_donor"], "The donor clearly says they are still coming.", "", {}),
 "reschedule": (["followup_donor"], "Move the booking to another free time the donor picked.", "I am changing that now.", {
    "slot_id": (I, "The slot_id returned by get_free_slots.")}),
 "cancel_booking": (["followup_donor"], "The donor says they cannot come.", "", {
    "reason": (S, "Short reason, or 'not given'.")}),
 "get_case_status": (["followup_family"], "Get the latest confirmed status of the family's request.", "Let me check the latest.", {}),
 "acknowledge_update": (["followup_family", "followup_donor"], "The person has understood the update you gave them.", "", {}),
 "ask_human": (["intake", "centre", "donor", "followup_donor", "followup_family"],
    "Flag this call for a human coordinator: medical questions, distress, a dispute, a request for a person, or anything you cannot handle.", "", {
    "reason": (S, "One short sentence.")}),
 "change_request": (["followup_family"], "The family says the number of units or the deadline has changed. Read the change back first and get a yes.", "", {
    "units": (I, "New number of units, or 0 if unchanged."),
    "needed_by": (S, "New deadline as YYYY-MM-DD HH:MM in 24-hour Indian time, or unknown if unchanged.")}),
 "remember": (["intake", "centre", "donor", "followup_donor", "followup_family"],
    "Keep one useful detail they mentioned that no other tool saves, so nobody asks again on a later call. Use it only for things they bring up themselves.", "", {
    "topic": (S, "One of: relation, patient_name, patient_age, ward, doctor, language, best_time, callback_number, visit_instructions, travel, worry, other."),
    "detail": (S, "The detail in a few words.")}),
}

def for_role(role):
    return {n: t for n, t in TOOLS.items() if role in t[0]}
