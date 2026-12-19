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
    "contact_name": (S, "First name of the caller. Never the patient's name." + U),
    "has_doctor_request": (S, "yes if the doctor has signed a blood request form, no if not." + U)}),
 "find_hospital": (["intake"], "Look up the hospital in the Bengaluru directory as soon as the caller says a hospital name or area.", "Let me find that hospital.", {
    "name": (S, "Hospital name as heard, or 'unknown' if they only gave an area."),
    "area": (S, "Area or locality, such as Bellandur, or 'unknown'.")}),
 "choose_hospital": (["intake"], "Save the hospital after the caller agrees it is the right one.", "", {
    "hospital_id": (I, "The hospital_id returned by find_hospital.")}),
 "save_unlisted_hospital": (["intake"], "Use only if find_hospital did not find it and the caller has repeated the full name. A person will then check it.", "", {
    "name": (S, "Full hospital name."), "area": (S, "Area or locality.")}),
 "confirm_request": (["intake"], "Call only after you have read every detail back and the caller has said they are all correct.", "One moment, I am saving that.", {}),
 "record_stock": (["centre"], "Record whether the centre has the exact platelets needed. Only after you asked and they answered that question.", "", {
    "units_available": (I, "Units of this exact group and component available now. 0 only if they said they have none."),
    "they_said": (S, "The exact words the centre staff just said that tell you this, copied in their language. Never your own words or a guess.")}),
 "record_hold": (["centre"], "Record that the centre has clearly agreed to keep units aside.", "", {
    "units": (I, "Units they will hold."),
    "they_said": (S, "The exact words the centre staff just said that tell you this, copied in their language. Never your own words or a guess."),
    "hold_until": (S, "When the hold ends, as YYYY-MM-DD HH:MM in 24-hour Indian time.")}),
 "offer_slots": (["centre"], "Record the exact clock times at which the centre said it can take a platelet donor. If they only say a day, such as today, ask for the times first. Calling it again in the same call replaces the earlier times.", "", {
    "they_said": (S, "The exact words the centre staff just said with the times, copied in their language. Never your own words or a guess."),
    "times": (S, "Comma-separated start times, each as YYYY-MM-DD HH:MM in 24-hour Indian time.")}),
 "update_donor_status": (["centre"], "Record what the centre says happened to a donor. Only use what centre staff tell you.", "", {
    "code": (S, "The donor's four digit booking code."),
    "status": (S, "One of: arrived, accepted, turned_away, no_show, donated, unit_ready, unit_failed, issued."),
    "they_said": (S, "The exact words the centre staff just said that tell you this, copied in their language. Never your own words or a guess.")}),
 "save_donor_body": (["donor"], "Health step 1 of 3. Save age, weight and last donation, only after the donor answered all of them.", "", {
    "they_said": (S, "The exact words the donor just said in answer to these questions, copied in their language. Never your own words or a guess."),
    "age": (I, "Age in years."),
    "weight_kg": (I, "Weight in kilograms."),
    "days_since_whole_blood": (I, "Days since last whole blood donation. 9999 if never."),
    "days_since_platelets": (I, "Days since last platelet donation. 9999 if never.")}),
 "save_donor_today": (["donor"], "Health step 2 of 3. Save how they are today and recent medicines, only after the donor answered both.", "", {
    "they_said": (S, "The exact words the donor just said in answer to these questions, copied in their language. Never your own words or a guess."),
    "unwell_now": (B, "True if they have fever, cold, cough or feel unwell."),
    "days_since_painkiller": (I, "Days since last aspirin or painkiller. 9999 if none recently."),
    "days_since_antibiotic": (I, "Days since last antibiotic dose. 9999 if none recently.")}),
 "check_eligibility": (["donor"], "Health step 3 of 3. After the donor answered about the last year, check everything against the official rules. Never decide this yourself.", "Let me check that.", {
    "they_said": (S, "The exact words the donor just said in answer to these questions, copied in their language. Never your own words or a guess."),
    "months_since_tattoo_or_piercing": (I, "Months since a tattoo, piercing or acupuncture. 9999 if none."),
    "months_since_surgery_or_tooth_removal": (I, "Months since recovering from any surgery or tooth removal. 9999 if none."),
    "major_surgery": (B, "True only if that surgery was major, with a hospital stay."),
    "recent_infection": (S, "dengue, malaria, typhoid or none, in the last year."),
    "months_since_infection": (I, "Months since recovering from it. 9999 if none.")}),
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
 "get_case_status": (["followup_family"], "Get the latest confirmed status of the family's request.", "", {}),
 "acknowledge_update": (["followup_family", "followup_donor"], "The person has understood the update you gave them.", "", {}),
 "ask_human": (["intake", "centre", "donor", "followup_donor", "followup_family"],
    "Flag this call for a human coordinator: medical questions, distress, a dispute, a request for a person, or anything you cannot handle.", "", {
    "reason": (S, "One short sentence.")}),
}

def for_role(role):
    return {n: t for n, t in TOOLS.items() if role in t[0]}
