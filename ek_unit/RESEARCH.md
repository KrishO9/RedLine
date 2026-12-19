# Ek Unit: how people get blood in India (researched 19 Dec 2026)

## What changes our design
1. **Stock first, donors second.** A new donation takes 12-24 h to test [1]. A donor called now often cannot help tonight.
2. **Three different jobs:** find a tested unit; find a matching donor (rare group / platelets); find a replacement donor (usually any group [2][3]).
3. **"Yes" is not a donation.** Track: agreed -> left -> arrived -> accepted by the centre -> donated.

## Process today
1. Doctor decides component, group, units. Hospital SOP requisition carries patient ID, ward/bed, diagnosis, component, urgency, and is signed by a medical officer [4, search summary].
2. Centre checks stock, cross-matches, issues. NABH standards allow urgent issue before full cross-match [5, search summary].
3. No stock: family searches e-RaktKosh, phones centres, then helplines / WhatsApp / Telegram / relatives.
4. Donor: form + private questions, weight, BP, Hb, donation, testing.
5. Donation slip goes to the centre if it was a replacement [2][3].

Sankalp (Bengaluru) used this order: nearest bank with stock -> emergency volunteers -> registered donor, only in critical cases [6]. Page is old; phone numbers unverified.

## Problems
- e-RaktKosh stock is not always updated [7]; a listing is not a reservation, the centre must still be called [8].
- Families are not always told the exact component, e.g. single donor platelets [1].
- Many centres in Bengaluru hospitals worked only 10am-5pm (2019 report) [1].
- Old pleas circulate with no expiry, hurting trust [1]. Public posts expose patient names and phone numbers [9].
- Scams: fake donors asking for "travel" money upfront [10]. Paid donation is banned.
- Hospitals still ask for replacement donors [11]; a Bengaluru transfusion consultant says they cannot force it [1].
- Only 29 of 205 registered emergency platelet donors (14%) responded in one dengue outbreak [12, search summary].
- 10.6% of 99,680 screened donors in Manipal were turned away, over half of them on haemoglobin [13].
- Negative groups are scarce in Bengaluru [14].
- Supply: govt says 14.6M units needed and collected in 2024-25; experts dispute that this means sufficiency [7].

## Evidence for calling
Dehradun blood bank: in 8 months of phone/SMS recruitment, 2,091 donors = 63% of in-house donations [15]. Not a controlled trial.

## Official donor rules (NBTC 2017, read from pages 168-174 of [16])
| Check | Rule |
|---|---|
| Age | 18-65; first-time max 60; platelets (apheresis) 18-60 |
| Weight | 45 kg for 350 ml; >55 kg for 450 ml; 50 kg for apheresis |
| Gap, whole blood | 90 days men, 120 days women |
| Gap, platelets | 48 h between apheresis (max 2/week, 24/year); 28 days after whole blood |
| Haemoglobin | >= 12.5 g/dL (centre measures) |
| BP | 100-140 / 60-90 (centre measures) |
| Cold, fever, cough | wait until symptoms gone |
| Antibiotics | 2 weeks after last dose |
| Aspirin / NSAIDs | 3 days, if blood is for platelets |
| Tattoo, piercing, acupuncture (self or partner) | 12 months |
| Tooth extraction, minor surgery | 6 months |
| Major surgery, received transfusion | 12 months |
| Malaria / dengue / typhoid | 3 / 6 / 12 months after recovery |
| Pregnancy | 12 months after delivery; not while breastfeeding |
| Vaccines | 14 days non-live, 28 days live |

Conflict: the e-RaktKosh FAQ asks about tattoos in the last 6 months [17]; the guideline says 12. Use 12 and let the centre decide.
Some guideline exclusions are by identity and sexual history and are under Supreme Court challenge [16]. **Never ask these on a call**; the centre handles them privately.
Test results must not be given by telephone [16, p175].

## Cost
Processing charge only: Rs 1,100 (govt) / Rs 1,550 (non-govt) per unit of whole blood or packed red cells [18, search summary]. Donor must never be paid.

## Calling rules
TRAI, 18 Sep 2026: software-initiated calls are "A2P"; entities must pre-declare use and caller IDs to the telecom provider; undeclared A2P calls are treated as spam [19]. How this applies to a non-commercial donor call needs legal advice. Demo: consenting, verified phones only.

## Existing players
Veeru (Blood Warriors): WhatsApp + voice agent, registers donors, routes requests, follows up [8]. Giving Is Living: human call centre [20]. HelpALife: donors accept requests, consent-based contact [21]. Do not claim to be first.

## Live stock: tested 19 Dec 2026, ~2:30 am
The public stock page's own search returns JSON, no login. Undocumented, so cache it and keep a saved copy.
`GET https://eraktkosh.mohfw.gov.in/BLDAHIMS/bloodbank/nearbyBB.cnt?hmode=GETNEARBYSTOCKDETAILS&stateCode=29&districtCode=-1&bloodGroup=all&bloodComponent=12&lang=0`
(cookie from stockAvailability.cnt + that page as referer were sent). Components: 11 whole blood, 12 packed red cells, 14 single donor platelets, 20 platelet concentrate, 23 random donor platelets.
Groups: 11 A+, 12 A-, 13 B+, 14 B-, 15 O+, 16 O-, 17 AB+, 18 AB-.
Bengaluru (matched on address text), centres listing any group: red cells 97/102, platelet concentrate 24/102, random donor platelets 24/101, single donor platelets 15/101.
77 of ~102 were updated 18-19 Dec; some rows date from May/June. Filter by last-updated.

## Not verified
Permission/terms for automated use of e-RaktKosh, current Bengaluru helpline numbers, timing for platelet testing, any hospital's exact current process. Ask one blood centre.

## Sources
1 https://www.deccanherald.com/india/karnataka/bengaluru/desperate-dash-for-donors-761276.html
2 https://www.cioncancerclinics.com/surgeries/blood-and-transfusion/finding-replacement-donors/
3 https://www.cioncancerclinics.com/haematology/transfusion-donation/replacement-donor-blood-bank-india/
4 https://connect.mmchospital.in/assets/scope_of_service/8._MMCH_COP_-_8_Use_of_Blood_and_Blood_Product.pdf
5 https://www.isbtigujarat.org/data/download/77535f891a55d79ef64b36467142c91a.9.%20NABH_Standards%203rd%20Ed.pdf
6 https://www.sankalpindia.net/press/dial-94800-44444-blood
7 https://www.newslaundry.com/2026/03/02/govt-claims-it-is-blood-sufficient-but-is-it
8 https://www.bloodwarriors.in/technology
9 https://t.me/s/Bloodonorsgroup
10 https://m.hyderabadmail.com/article/growing-blood-donation-scam/27405
11 https://vidhilegalpolicy.in/research/blood-safety-in-india-regulatory-mapping-and-analysis/
12 https://indianjournals.com/article/ijcm1-2-2-034
13 https://pmc.ncbi.nlm.nih.gov/articles/PMC7532066/
14 https://www.deccanherald.com/india/karnataka/bengaluru/blood-centres-see-slump-in-donations-3583637
15 https://pmc.ncbi.nlm.nih.gov/articles/PMC3921330/
16 https://www.indiaspend.com/h-library/document-2.pdf
17 https://eraktkosh.mohfw.gov.in/BLDAHIMS/bloodbank/eraktkoshfaq.cnt
18 https://dca.telangana.gov.in/openfile.php?f=138
19 https://www.trai.gov.in/sites/default/files/2026-09/PR_No119of2026.pdf
20 https://givingisliving.in/need-blood-2/
21 https://www.helpalife.in/
