# RedLine: system design

*As of 19 December 2026. The code lives in the `ek_unit` folder, after the first working name. Database details: [DATABASE.md](DATABASE.md).*

**RedLine takes one platelet request by phone and keeps working on it until the blood centre confirms the unit was issued.** Voice agents do the talking. Our own code decides every next step.

## 1. The problem

A family that needs platelets usually gets a list of phone numbers, not an answer.

- **Single donor platelets are hard to find.** On 19 December at about 2:30 AM, 15 of 101 Bengaluru centres on the government stock page listed any. Red cells were listed at 97 of 102.
- **A listing is not a reservation.** Someone still has to call the centre.
- **A donor's "yes" is not a donation.** The donor must qualify, travel, be accepted, donate, and the unit must pass testing, which usually takes 12 to 24 hours.

Sources and the official donor rules are in [RESEARCH.md](../RESEARCH.md).

**First version:** platelets only (SDP and RDP), Bengaluru only, English and Hindi.

## 2. How one case runs

```mermaid
flowchart TD
    A[Family call<br/>take the request and read it back] --> B[Check the government stock list]
    B --> C[Call blood centres]
    C -->|Has units| D[Centre holds the units]
    C -->|None, but can take a donor| E[Save donation times]
    E --> F[Rank donors, then call the best matches]
    F --> G[Health questions in three steps]
    G -->|Passes| H[Book a time and give a 4-digit code]
    G -->|Cannot donate now| F
    H --> I[Follow-up call: are you coming?]
    I -->|No| F
    I -->|Yes| J[Centre enters the code when the donor arrives]
    J --> K[Accepted, donated, tested]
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
    P([Family, centre, donor]) <-->|Phone call| B[Bolna<br/>speech, turn-taking, four agents]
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

## 4. The four voice agents

Each call starts with a short brief holding only what that person needs.

| Agent | Calls | Can do |
|---|---|---|
| **Intake** | Family | Save and confirm the request, find the hospital, cancel |
| **Centre** | Blood centre | Record stock, holds, donation times and donor status |
| **Donor** | Donor | Three health steps, see free times, book, decline |
| **Follow-up** | Donor or family | Confirm, move or cancel a booking; give the family an update |

All four can also hand over to a person (`ask_human`), end a call politely (`stop_for_now`) and stop future calls (`do_not_call`).

**Voice setup:** Bolna's Syl transcriber with voice detection, Sarvam's Ritu voice, gpt-5.6-terra. Measurements and open voice problems are in [VOICE_NOTES.md](../VOICE_NOTES.md).

## 5. Rules the code enforces

**Nothing counts until it is proven**
- A request starts only after it is read back and the caller says yes.
- A centre's answer is saved with the staff member's own words. After the call, anything the transcript does not support is undone or flagged.
- A donor is marked arrived only with their 4-digit code, or when the centre reports it on a call.
- Only the centre can say a unit is ready or issued.

**Health questions cannot be skipped**
- They come in three steps: body and last donation, health today, then the last year. The engine refuses a step that is out of order or arrives too fast to have been asked.
- The phone check is only a first filter. The blood centre makes the final decision.
- We never ask about HIV, hepatitis, pregnancy or sexual history. The centre does that in private.

**People are treated fairly**
- "Never call again" is permanent for that person.
- Donors are not called between 9 PM and 8 AM unless under 12 hours remain (real pace only; demo pace ignores this).
- Donors who are no longer needed are told not to travel.
- No one is ever asked for or offered money.

**Privacy and access**
- Donors are never told the family's name or number, and families are never told the donor's.
- Only the tool endpoints (with a secret) and the centre page (with a key) are reachable from the internet. The dashboard is local only.
- Real calls are off unless the server is started with `--allow-calls`, and each run has a call limit.

## 6. What is real and what is simulated

| Part | Status |
|---|---|
| Phone calls, agents, saves during a call | Real |
| Government stock list, hospital directory, donor rules | Real |
| Booking, codes, follow-ups, dashboard, centre page | Real |
| Blood centres and donors | Demo entries. No real centre or stranger has been called |

## 7. Testing

110 automated tests cover rules, case steps, real-life situations, access, agent setup and replays of real calls. A separate script runs thousands of random journeys where people hang up, change their minds or do not turn up.

We have made 14 real test calls, with one team member playing every role.

| What a real call showed | What we changed |
|---|---|
| Agent asked only age and weight, then made up every health answer | Three ordered steps that cannot be skipped |
| Centre said only "today"; agent saved 10 AM | A clock time in the person's own words is required |
| "Stop" was taken as "never call again" | Separate actions for the two |
| "Sakra" was heard as "Takara" | Search by sound and area, offering the closest two |
| Donor said they could not come | Worked: the time was freed and a backup called |

One case has run from donor booking to "unit issued" with real donor and family calls and a real code check. Its intake and centre calls were scripted.

## 8. Known limits

- **Hang-up:** after saying goodbye, the agent waits for the person to speak or for about 20 seconds.
- **Language:** one English phrase can switch a Hindi call to English.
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
