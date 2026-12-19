# RedLine: system design

*As of 19 December 2026. The code lives in the `ek_unit` folder, after the first working name. Database details: [DATABASE.md](DATABASE.md).*

**RedLine takes one platelet request by phone and keeps working on it until the blood centre confirms the unit was issued.** Voice agents do the talking. Our own code decides every next step.

## 1. The problem

A family that needs platelets usually gets a list of phone numbers, not an answer.

- **Single donor platelets are hard to find.** On 19 December at about 2:30 AM, 15 of 101 Bengaluru centres on the government stock page listed any. Red cells were listed at 97 of 102.
- **A listing is not a reservation.** Someone still has to call the centre.
- **A donor's "yes" is not a donation.** The donor must qualify, travel, be accepted, donate, and the unit must pass testing, which usually takes 12 to 24 hours.

Sources and the official donor rules are in [RESEARCH.md](../RESEARCH.md).

**First version:** platelets only (SDP and RDP), Bengaluru only. Calls can mix English with Hindi, Kannada, Tamil, Telugu, Malayalam, Marathi, Bengali, Gujarati or Punjabi. Only Hindi and English have been heard on real calls.

## 2. How one case runs

```mermaid
flowchart TD
    A[Family call<br/>take the request and read it back] --> B[Check the government stock list]
    B --> C[Call blood centres]
    C -->|Has units| D[Centre holds the units<br/>and says when to collect]
    C -->|None, but can take a donor| E[Save donation times]
    E --> F[Rank donors, then call the best matches]
    F --> G[Blood group and health questions]
    G -->|Passes| H[Book a time and give a 4-digit PIN]
    G -->|Cannot donate now| F
    H --> Q[Call the family with the plan]
    H --> I[Follow-up call: are you coming?]
    I -->|No| F
    I -->|Yes| J[Donor arrives and donates<br/>centre enters the PIN to finish]
    J --> K[Unit is tested]
    K -->|Donor turned away or unit failed| F
    K -->|Unit ready| L[Call the family]
    D --> L
    L --> M[Centre marks the unit issued]
    M --> N[Case closed: fulfilled]
```

A case closes in one of three ways:

| Outcome | When |
|---|---|
| `fulfilled` | The centre has issued every unit requested |
| `expired` | The needed-by time passed without enough confirmed units |
| `cancelled` | The family or a coordinator stopped it |

**When nothing works:** the case is flagged for a person, the family is told honestly that nothing is confirmed, and the whole search runs again by itself with growing gaps (at most 8 hours).

## 3. Architecture

```mermaid
flowchart LR
    P([Family, centre, donor]) <-->|Phone call| B[Bolna<br/>speech, turn-taking, five agents]
    B -->|Tool call with a secret| T[Public tunnel]
    T --> S[server.py<br/>access checks]
    S --> E[engine.py<br/>decides every step]
    E -->|Start call, read result| B
    E <--> D[(SQLite)]
    E --> R[eligibility.py<br/>official donor rules]
    E --> K[stock.py<br/>e-RaktKosh]
    E --> H[hospitals.py<br/>1,150 hospitals]
    U([Coordinator]) <-->|Dashboard, local only| S
    C([Centre staff]) <-->|Centre page with a key| S
```

| Part | Responsible for |
|---|---|
| **Bolna** | Phone calls, speech to text, voice, the conversation itself |
| **`engine.py`** | Every decision: who to call, when, what counts as confirmed |
| **`tools.py`** | The one list of actions agents may take, and which agent may take each |
| **`bolna.py`** | Agent instructions, voice settings, starting calls, reading results |
| **`eligibility.py`** | The 2017 NBTC donor rules, as plain code |
| **`stock.py`** | Live stock from e-RaktKosh, with a saved copy if the site is down |
| **`hospitals.py`** | Finding hospitals by name and area (OpenStreetMap) |
| **`server.py`** | Dashboard, centre page, tool endpoints, access control |
| **`simulate.py`** | Scripted people, for free testing |

**Why our own code decides, not the AI:** a language model can be persuaded, can forget, and can make things up. One of our real calls proved it (section 7). The agent can only *ask* for something to be saved, and the engine can refuse.

**The loop:** about once a second the engine looks at the facts of each open case and takes the next step. Running it twice does no harm, so the server can restart in the middle of a case.

## 4. The five voice agents

Each call starts with a short brief holding only what that person needs.

| Agent | Calls | Can do |
|---|---|---|
| **Intake** | Family | Save and confirm the request, find the hospital, cancel |
| **Centre** | Blood centre | Record stock, holds, donation times and donor status |
| **Donor** | Donor | Own blood group, one health check, see free times, book, decline |
| **Follow-up** | Donor or family | Confirm, move or cancel a booking; give the family an update |
| **Reception** | Anyone who calls us | Recognises the caller by number, then does that person's job above |

All five can also hand over to a person (`ask_human`), end a call politely (`stop_for_now`) stop future calls (`do_not_call`), and keep a useful detail for later (`remember`).

**When someone calls us:** before the agent speaks, Bolna asks our server who is calling. A family with an open request hears their own news. A booked donor can move or cancel. A new number starts a new request. This needs a phone number on the Bolna account, which we do not have yet.

**Working from context:** each call starts with what that person told us before, their notes and language, and what we last told them. The engine also acts by itself. It calls two centres at once and keeps only the holds it needs. It ranks centres by distance from the hospital, and donors by how reliable they are, then by the trip to the centre. It tells the family if the plan changes, and reminds them before a hold ends.

**Voice setup:** Soniox listens to every language at once, gpt-5.6-terra writes the reply, ElevenLabs v4 Turbo speaks. Measurements and open voice problems are in [VOICE_NOTES.md](../VOICE_NOTES.md).

## 5. Rules the code enforces

**Nothing counts until it is proven**
- A request starts only after it is read back and the caller says yes.
- A centre's answer is saved with the staff member's own words. After the call, anything the transcript does not support is undone or flagged.
- A donation counts only with the donor's 4-digit PIN, on the centre page or on a call. The centre's agent does not know the PIN. Five wrong tries lock it until a person checks.
- Only the centre can say a unit is ready or issued.

**Health questions cannot be skipped**
- The agent asks in any order that suits the conversation, then checks everything once. The engine keeps what it has and names whatever is still missing.
- The donor says their own blood group. If it differs from our record, the engine asks for it to be checked again, and does not book a mismatch.
- After the call the transcript is checked for each health topic. A topic that was never raised undoes the check and flags the case. In languages other than English and Hindi, a person is asked to read the call instead.
- The phone check is only a first filter. The blood centre makes the final decision.
- We never ask about HIV, hepatitis, pregnancy or sexual history. The centre does that in private.

**People are treated fairly**
- "Never call again" is permanent for that person.
- Donors are not called between 9 PM and 8 AM unless under 12 hours remain (real pace only; demo pace ignores this).
- Donors who are no longer needed are told not to travel.
- No one is ever asked for or offered money.

**Privacy and access**
- The family's notes, such as the ward, are never passed to donors or centres. Donors are never told the family's name or number, and families are never told the donor's.
- Only the tool endpoints (with a secret) and the centre page (with a key) are reachable from the internet. The dashboard is local only.
- Real calls are off unless the server is started with `--allow-calls`, and each run has a call limit.

## 6. What is real and what is simulated

| Part | Status |
|---|---|
| Phone calls, agents, saves during a call | Real |
| Government stock list, hospital directory, donor rules | Real |
| Booking, PINs, follow-ups, dashboard, centre page | Real |
| Calls from families to us | Built and tested in code. Waiting for a phone number |
| Hospital and collection steps | Simulated: staff steps are pressed on the centre page |
| Blood centres and donors | Demo entries. No real centre or stranger has been called |

## 7. Testing

141 automated tests cover rules, case steps, real-life situations, access, agent setup and replays of real calls. A separate script runs thousands of random journeys where people hang up, change their minds or do not turn up.

We have made 14 real test calls, with one team member playing every role.

| What a real call showed | What we changed |
|---|---|
| Agent asked only age and weight, then made up every health answer | Three ordered steps that cannot be skipped |
| Centre said only "today"; agent saved 10 AM | A clock time in the person's own words is required |
| "Stop" was taken as "never call again" | Separate actions for the two |
| "Sakra" was heard as "Takara" | Search by sound and area, offering the closest two |
| Donor said they could not come | Worked: the time was freed and a backup called |

One case has run from donor booking to "unit issued" with real donor and family calls and a real PIN check. Its intake and centre calls were scripted.

## 8. Known limits

- **Hang-up:** after saying goodbye, the agent waits for the person to speak or for about 20 seconds.
- **Language:** Kannada, Tamil, Telugu and the others are set up but not yet tested on a real call.
- **Stock source:** the e-RaktKosh search is undocumented. We have not confirmed permission for automated use.
- **Calling rules:** real use needs legal advice on India's automated-call rules.
- **Scale:** one server, one SQLite file, two calls at a time on the trial account.
- **Single key:** every blood centre shares one centre-page key. Real use needs a login per centre.

## 9. Before real use

- [ ] Agree the process with one blood centre
- [ ] Get legal advice on automated calls and health data
- [ ] Confirm permission to use the stock data
- [ ] Give each centre its own login
- [ ] Decide how long transcripts and health answers are kept
